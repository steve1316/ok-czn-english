"""Choose the card an Epiphany goes on in Sortie, and the variant it takes in either mode.

Upstream sparks only the cards on the user's Epiphany list and presses Skip when none is offered, which Sortie's empty default does at every
Epiphany. Its variant pick knows nothing of Divine Epiphanies, the build preset's pins or Meditation's reroll, and picks at random off the list.
It also reads the variants while they deal in, so it picks from a partial offer or, finding none yet, leaves the screen to Skip.
"""

import re
import time
from dataclasses import dataclass

from ok import Logger

from src.en import cards, memory_limit, piles
from src.en.game_text import DESCRIPTIONS, DIVINE_EPIPHANIES
from src.en.handlers import StandIn, loaded, register, standing_in, wrap
from src.en.screen import frame_of, patch_of, text_in_region
from src.en.shop import current_credit

logger = Logger.get_logger(__name__)

# The mode this chooses in. Chaos leaves the choice to the build preset's pins and the user's list.
SORTIE_MODE = "SortieMode"
# The prompts that spark an Epiphany, as upstream's `select_card` names them.
ACTIONS = ("闪光", "灵光")
# The variant lines that give or save AP: "Gain # AP", "# AP next turn" and "Reduce Cost of this card by #". Most are Divine Epiphany lines
# too, so they also split two Divine variants. Unlike `cards.AP_GAIN` these are unanchored, since the reader runs words together.
AP_LINES = (re.compile(r"Gain\s*(\d+)\s*AP", re.I), re.compile(r"(\d+)\s*AP\s*(?:on\s*the\s*)?next\s*turn", re.I),
            re.compile(r"Reduce\s*Cost\s*of\s*this\s*card\s*by\s*(\d+)", re.I))
# Where a Divine Epiphany screen names its god, as "Epiphany: Diallos". An ordinary Epiphany screen has no caption there.
GOD_REGION = (0.3, 0.82, 0.7, 0.95)
# The title of every variant screen, "Choose Epiphany Effect." as `ocr.po` rewrites it, and where it stands. A combatant pick has the same
# words at the bottom.
TITLE, TITLE_REGION = "请选择获得", (0.40, 0.02, 0.60, 0.17)
# How long after a variant tap the screen is left to answer. The result or the Faint Memory notice took 0.9-2.5s to draw, and a
# second tap in that gap lands above the notice and dismisses it.
TAP_SETTLE_SECONDS = 3.0
# The task attribute holding when the last variant tap went out.
TAPPED_AT = "_epiphany_variant_tapped_at"
# The longest one screen's variants are waited on to finish dealing in, after which they go as read. Read as none, that leaves the screen
# to upstream's Skip, which keeps the card's old Epiphany.
MAX_DEAL_SECONDS = 8.0
# How long a screen that never drew its variants is left before the middle one's place is tapped. The variants are there and take the tap.
# Past `MAX_DEAL_SECONDS`, so upstream's Skip has had its turn on a screen that carries one.
BLANK_SECONDS = 15.0
MIDDLE_VARIANT = (0.500, 0.500)
# A gap between two reads longer than this makes the second a new screen. Reads come about a second apart while one is waited on, and up to
# 4.4 apart on a blank one, where every other handler gets a look too.
NEW_SCREEN_SECONDS = 7.0
# The task attribute holding the `Offer` being waited on.
DEALING = "_epiphany_offer_dealing"
# The switch, added fork-side under Meditation's own. Off, the first offer is final.
REROLL = "Reroll Meditation Epiphanies"
# Meditation's reroll button left of Skip, and the part of it its price is written in. It reads Free, or 100 Credits once per Meditation.
REROLL_REGION, PRICE_REGION = (0.83, 0.90, 0.935, 0.96), (0.878, 0.915, 0.912, 0.945)
FREE, REROLL_PRICE = "免费", "100"
# A lit price is near white over 0.15 of that part. A used or unaffordable one is dimmed and has none.
LIT_VALUE, LIT_SHARE = 200, 0.05
# How long a paid reroll counts as this Meditation's one, and how long the new offers get to replace the old.
PAID_SECONDS, REROLL_SETTLE_SECONDS = 60.0, 2.0
# The task attribute holding when the last paid reroll went out.
PAID_AT = "_epiphany_reroll_paid_at"
# Names each change in the shared record of what a function already carries.
TAG = "own Epiphany choice"
VARIANT_TAG = "Epiphany variant choice"
# How long after a Faint Memory warning was cancelled the Divine variant under it stays passed over.
REFUSED_SECONDS = 60.0

_patched = False


@dataclass
class Offer:
    """An Epiphany screen whose variants are being waited on to finish dealing in."""

    # How many variants the latest read found, or None before the first read.
    count: int | None
    # `time.monotonic()` at the screen's first read, which `MAX_DEAL_SECONDS` counts from.
    first: float
    # `time.monotonic()` at the latest read, which `NEW_SCREEN_SECONDS` counts from.
    seen: float


def sparked(name):
    """Say whether the last deck read found a card already carrying an Epiphany.

    The prompt's own card text runs its lines together too badly to match, so this goes by the All Piles read.

    Args:
        name: A card name as the prompt read it.

    Returns:
        True when the deck holds a version other than the base. False for a card the deck read missed.
    """
    name = cards.canonical(name)
    return name in cards.DECK and cards.DECK[name] != DESCRIPTIONS.get(name)


def ranked(offered):
    """Order the cards on one page by which an Epiphany should go on first.

    Args:
        offered: The cards `recognize_cards_in_deck` found, which `pins` has already narrowed to the pinned ones when there are any.

    Returns:
        Their names as read, best first, in the order offered where nothing tells them apart.
    """
    return [card["name"] for card in sorted(offered, key=lambda card: (sparked(card["name"]), -cards.strength(cards.features(card["name"]))))]


def choosing(select_card, utils):
    """Wrap `select_card` so a Sortie Epiphany is always spent, on the user's listed card when one is offered.

    Args:
        select_card: The function to wrap, upstream's or another patch's.
        utils: The module holding `recognize_cards_in_deck`.

    Returns:
        The wrapped function.
    """
    def wrapped(task, card_names, count=1, action=""):
        if action not in ACTIONS or type(task).__name__ != SORTIE_MODE:
            return select_card(task, card_names, count=count, action=action)
        names = list(card_names or [])
        configured = len(names)
        original = utils.recognize_cards_in_deck

        def listing(*args, **kwargs):
            offered = original(*args, **kwargs)
            names[configured:] = ranked(offered)
            logger.info(f"Epiphany goes on the first of {names[configured:]} unless a listed card is offered")
            return offered

        with standing_in(utils, recognize_cards_in_deck=listing):
            return select_card(task, names, count=count, action=action)

    return wrapped


def ap_gain(card):
    """Read how much AP a variant gives or saves.

    Args:
        card: A card dict from `recognize_cards`.

    Returns:
        The largest number on one of its `AP_LINES`, or 0 when it has none.
    """
    text = card.get("description") or ""
    return max((int(number) for line in AP_LINES for number in line.findall(text)), default=0)


def dealt(task, count):
    """Say whether an Epiphany screen's variants have finished dealing in, so one can be chosen.

    They draw in after the screen does. A Latent Epiphany's first read has held 2 of its 3, and a Divine or re-rolled one's none at all.

    Args:
        task: The running task, which carries the `Offer` being waited on.
        count: How many variants this frame's read found.

    Returns:
        True once two reads in a row find the same number of variants, or once the screen has waited `MAX_DEAL_SECONDS`.
    """
    now = time.monotonic()
    offer = getattr(task, DEALING, None)
    if offer is None or now - offer.seen > NEW_SCREEN_SECONDS:
        offer = Offer(None, now, now)
        setattr(task, DEALING, offer)
    settled = count > 0 and count == offer.count
    changed = count != offer.count
    offer.count, offer.seen = count, now
    if settled:
        return True
    if now - offer.first >= MAX_DEAL_SECONDS:
        logger.info(f"Epiphany screen still reads {count} variant(s) after {MAX_DEAL_SECONDS:g}s, so it goes as read")
        return True
    if changed:
        logger.debug(f"Epiphany screen reads {count} variant(s), so the next read has to agree before one is chosen")
    return False


def god_of(task):
    """Read which god a Divine Epiphany screen belongs to.

    Args:
        task: The running task, whose `all_texts` is the current screen.

    Returns:
        The god's name as `DIVINE_EPIPHANIES` keys it, or None on an ordinary Epiphany screen.
    """
    return next((god for god in DIVINE_EPIPHANIES if text_in_region(task, f"Epiphany: {god}", GOD_REGION)), None)


def divine(card, god):
    """Say whether a variant on offer carries a Divine Epiphany.

    Only the god's own lines count. Ordinary variants share wording with `DIVINE_SHARED`, such as "Morale 1" and "1 Tenacity Damage".

    Args:
        card: A card dict from `recognize_cards`.
        god: The screen's god, from `god_of`, or None on an ordinary Epiphany screen.

    Returns:
        True when its text holds one of that god's lines under the card's own wording.
    """
    if god is None:
        return False
    name, text = cards.canonical(card["name"]), card.get("description") or ""
    return any(line in DIVINE_EPIPHANIES[god] for line in piles.divine_lines(text, piles.closest_version(name, text)))


def listed(task, utils, offered):
    """Say whether the user's Epiphany list names a variant on offer, matched the way upstream does.

    Args:
        task: The running task, whose config holds the list.
        utils: Upstream's `utils` module, for its list reader and matcher.
        offered: The card dicts from `recognize_cards`.

    Returns:
        True when one is on the list.
    """
    wanted = [re.sub(r"\s+", "", keyword) for keyword in utils._get_card_list(task, "闪光优先级") if isinstance(keyword, str)]
    return any(utils.is_subsequence(keyword, f"{card['name']}：:{card.get('description') or ''}") for keyword in wanted if keyword for card in offered)


def reroll(task, utils):
    """Swap the offers of a Meditation nobody asked for, for free where the game allows it and otherwise once for Credits.

    Args:
        task: The running task, on an Epiphany screen with none of its variants wanted.
        utils: Upstream's `utils` module, for its settings reader.

    Returns:
        True when the reroll was pressed. False on an Epiphany outside Meditation, which has no such button.
    """
    if not utils._get_config_value(task, REROLL, True):
        return False
    button = text_in_region(task, FREE, REROLL_REGION)
    if button is None:
        button, price = text_in_region(task, REROLL_PRICE, REROLL_REGION), patch_of(frame_of(task), PRICE_REGION)
        if button is None or price is None or (price.min(axis=2) >= LIT_VALUE).mean() < LIT_SHARE:
            return False
        # Credits that were not read come back as 0, so they are never spent blind.
        if time.monotonic() - (getattr(task, PAID_AT, None) or float("-inf")) < PAID_SECONDS or current_credit(task) < int(REROLL_PRICE):
            return False
        setattr(task, PAID_AT, time.monotonic())
    logger.info(f"no Epiphany variant on offer is wanted, so they are rerolled for {'free' if FREE in button.name else REROLL_PRICE + ' Credits'}")
    task.click_box(button)
    task.sleep(REROLL_SETTLE_SECONDS)
    setattr(task, DEALING, None)
    return True


class FirstBest(StandIn):
    """Stands in for `random` so upstream's random variant pick takes the one giving the most AP, the first offered on a tie."""

    def choice(self, offered):
        """Take the variant with the most AP from the cards upstream would pick among.

        Args:
            offered: The sequence upstream passes to `random.choice`.

        Returns:
            The first card with the most AP, or the real random choice for anything that is not a list of cards.
        """
        if not offered or not all(isinstance(card, dict) for card in offered):
            return self.original.choice(offered)
        best = max(offered, key=ap_gain)
        # One card is a pick `choosing_variant` already made and logged.
        if len(offered) > 1:
            logger.info(f"no listed Epiphany variant offered, so the one giving {ap_gain(best)} AP goes: {best.get('description')}")
        return best


def choosing_variant(handler, utils):
    """Wrap `handle_view_original` so a Divine Epiphany is taken first, then a pinned variant, then the user's list, then a reroll or the most AP.

    A Divine or pinned winner is the only card upstream is shown, which puts it ahead of the user's list. Otherwise every card is, and
    upstream's own list match stands, with `FirstBest` in place of its random fallback. The frame is claimed without a tap until `dealt`
    says the variants are all in, and while a tap within `TAP_SETTLE_SECONDS` of the last is held back.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `recognize_cards` and `random`.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        original, tap = utils.recognize_cards, utils._move_and_click
        god = god_of(task)
        dealing = False

        def ranked_offer(*args, **kwargs):
            nonlocal dealing
            offered = original(*args, **kwargs) or []
            if not dealt(task, len(offered)):
                # Upstream gives up on an empty offer, and the claim below keeps Skip from pressing in the meantime.
                dealing = True
                return []
            offer = getattr(task, DEALING, None)
            if not offered and offer is not None and time.monotonic() - offer.first >= BLANK_SECONDS:
                logger.info("the Epiphany screen never drew its variants, so the middle one is tapped unseen")
                handle_view_original(task, *MIDDLE_VARIANT)
                dealing = True
                return []
            refused = time.monotonic() - getattr(task, memory_limit.REFUSED, float("-inf")) < REFUSED_SECONDS
            if refused and god is not None:
                offered = [card for card in offered if not divine(card, god)] or offered
                # Picking another card is the way out, so no Skip or Cancel on a later screen is owed.
                setattr(task, memory_limit.STATE, None)
            for reason, outranks in ((f"{god}'s Divine Epiphany", lambda card: divine(card, god)), ("pinned", lambda card: card.get("pinned"))):
                ahead = [card for card in offered if outranks(card)]
                if ahead:
                    card = max(ahead, key=ap_gain)
                    logger.info(f"Epiphany variant is {reason}, so it goes: {card.get('description')}")
                    return [card]
            if offered and not listed(task, utils, offered) and reroll(task, utils):
                dealing = True
                return []
            return offered

        # Named after the handler, since upstream logs its caller's name with every tap.
        def handle_view_original(task_, x, y):
            if time.monotonic() - (getattr(task_, TAPPED_AT, None) or float("-inf")) < TAP_SETTLE_SECONDS:
                logger.debug("Epiphany variant was tapped moments ago, so the screen is left to answer")
                return
            setattr(task_, TAPPED_AT, time.monotonic())
            # The next screen waits for its own variants, whatever this one read.
            setattr(task_, DEALING, None)
            tap(task_, x, y)

        with standing_in(utils, recognize_cards=ranked_offer, random=FirstBest(utils.random), _move_and_click=handle_view_original):
            if handler(task) or dealing:
                return True
        # Upstream knows the screen by its corner button, which the dealing cards' flash can garble. Unclaimed, Skip would throw the offer away.
        return text_in_region(task, TITLE, TITLE_REGION) is not None and not dealt(task, 0)

    return wrapped


def install(utils):
    """Choose a card for every Sortie Epiphany, and the variant for every Epiphany.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is not None:
        wrap(utils, "select_card", lambda select_card: choosing(select_card, utils), TAG)
        wrap(utils, "handle_view_original", lambda handler: choosing_variant(handler, utils), VARIANT_TAG)


def apply():
    """Spend every Sortie Epiphany rather than skip it, and take the best variant on offer."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    _patched = True
