"""Choose the hunt at a Season 6 Dispatch Support Station, and leave the station by it.

Upstream predates the station, whose way out reads "Dispatch Support" instead of Skip and leads to a choice of three hunts. A hunt is chosen
for the ingredients the learned recipes still need. While none helps, Search Again swaps one hunt at a time until its button runs out.
"""

from ok import Logger

from src.en.craft_dish import VISIT
from src.en.handlers import insert_before, register
from src.en.recipes import BASICS, CONFIRM_BUTTON, CONFIRM_SPOT, HUNTS, hunt_in, is_orange, is_short, kitchen_of
from src.en.screen import frame_of, lines_in, shifted, text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

# The station's way out, bottom right, and the same words as the hunt page's title, bottom middle.
DISPATCH = "dispatch support"
LEAVE_REGION = (0.80, 0.90, 0.98, 0.96)
TITLE_REGION = (0.42, 0.90, 0.58, 0.96)
# Each hunt card's left edge. The regions below are measured from it.
CARDS = (0.076, 0.371, 0.670)
NAME = (0.005, 0.135, 0.255, 0.180)
MONSTERS, MONSTERS_REGION = "monsters that appear", (0.0, 0.40, 0.255, 0.45)
# The first carried count on a card, and how far apart the counts are.
CARRIED, CARRIED_PITCH = (0.043, 0.710, 0.087, 0.745), 0.0635
# The Search Again button's middle and the counter at its right end, which reads "2/2", or "212" when the slash is misread.
SEARCH, COUNTER = (0.079, 0.808), (0.205, 0.785, 0.258, 0.830)
# Where a card is tapped, first on its title and then on its text, as an offset from its left edge and a height.
TAP_SPOTS = ((0.129, 0.156), (0.129, 0.330))
# How many times one card may be swapped. The game allows 2, and an upgrade adds 1.
SWAPS = 5
# How many looks unread titles get before the page is judged as it reads.
LOOKS = 3
# Seconds without seeing the page after which it counts as a new one.
FORGET = 30
PROGRESS = "_en_dispatch_progress"

_patched = False


class Progress:
    """What has been done on one showing of the hunt page."""

    def __init__(self):
        """Start with nothing tried."""
        # How many times each card was swapped, and what each read just before its last swap.
        self.swaps, self.before = [0] * len(CARDS), [None] * len(CARDS)
        # The card tapped last, how many taps went out, and how many looks found a title unread.
        self.tapped, self.taps, self.looks = None, 0, 0


def on_card(card, region):
    """Place a region measured from a card's left edge.

    Args:
        card: Which card, 0 to 2 from the left.
        region: The `(left, top, right, bottom)` region, with its sides measured from the card's left edge.

    Returns:
        The region in screen fractions.
    """
    return shifted(region, CARDS[card])


def worth(task, card, hunt):
    """Judge how much a hunt helps the learned recipes.

    Args:
        task: The running task, whose frame shows the carried counts.
        card: Which card the hunt is on.
        hunt: The hunt's name in `HUNTS`, or None when it was not read.

    Returns:
        A `(legendary, basics)` pair to compare by: how much a needed Legendary the run has none of is worth, and how many needed basics it has none of.
    """
    if hunt is None:
        return 0, 0
    frame, kitchen = frame_of(task), kitchen_of(task)
    needed = kitchen.needed()
    missing = [name for place, name in enumerate(HUNTS[hunt])
               if name in needed and is_short(frame, shifted(on_card(card, CARRIED), place * CARRIED_PITCH))]
    return max((kitchen.value_of(name) for name in missing if name not in BASICS), default=0), sum(name in BASICS for name in missing)


def handle_hunt_choice(task):
    """Choose a hunt, swapping cards first while none of them helps.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, DISPATCH, TITLE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    hunts = [hunt_in(task, on_card(card, NAME)) for card in range(len(CARDS))]
    if None in hunts and progress.looks < LOOKS:
        progress.looks += 1
        task.sleep(0.5)
        return True
    values = [worth(task, card, hunt) for card, hunt in enumerate(hunts)]
    if max(values) == (0, 0):
        card = next((card for card in range(len(CARDS)) if can_swap(task, progress, card)), None)
        if card is not None:
            logger.info(f"none of {hunts} gives a missing ingredient, so {hunts[card]} is searched again")
            progress.swaps[card] += 1
            progress.before[card] = reading_of(task, card)
            progress.tapped, progress.looks = None, 0
            task.click_relative(CARDS[card] + SEARCH[0], SEARCH[1])
            task.sleep(1.5)
            return True
    # With nothing to choose by, a hunt without a monster costs the least.
    quiet = [text_in_region(task, MONSTERS, on_card(card, MONSTERS_REGION)) is None for card in range(len(CARDS))]
    choice = max(range(len(CARDS)), key=lambda card: (values[card], quiet[card]))
    if progress.tapped == choice and is_orange(task, *CONFIRM_SPOT):
        logger.info(f"dispatching to {hunts[choice]} out of {hunts}")
        task.click_relative(*CONFIRM_BUTTON)
        progress.tapped = None
        setattr(task, VISIT, None)
    else:
        x, y = TAP_SPOTS[progress.taps % len(TAP_SPOTS)]
        progress.tapped = choice
        progress.taps += 1
        task.click_relative(CARDS[choice] + x, y)
    task.sleep(1)
    return True


def reading_of(task, card):
    """Read what tells whether a swap changed a card.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        card: Which card to read.

    Returns:
        The card's title and its counter, as read.
    """
    return lines_in(task, on_card(card, NAME)), lines_in(task, on_card(card, COUNTER))


def can_swap(task, progress, card):
    """Say whether a card's Search Again has uses left.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        progress: The page's `Progress`.
        card: Which card to judge.

    Returns:
        False once its counter starts at 0, a swap changed nothing, or `SWAPS` were made.
    """
    now = reading_of(task, card)
    return progress.swaps[card] < SWAPS and not now[1].strip().upper().startswith(("0", "O")) and now != progress.before[card]


def handle_leave_station(task):
    """Leave the station once nothing else on it was wanted.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it pressed Dispatch Support.
    """
    button = text_in_region(task, DISPATCH, LEAVE_REGION)
    if button is None:
        return False
    logger.info("done at the Dispatch Support Station, so on to the hunts")
    task.click_box(button)
    task.sleep(1)
    return True


def install():
    """Put the hunt page ahead of the plain Confirm, and the way out where Skip is pressed."""
    insert_before("handle_archive_target_member", handle_hunt_choice, only=("utils_chaos",))
    insert_before("handle_skip", handle_leave_station, only=("utils_chaos",))


def apply():
    """Choose hunts by what the kitchen needs."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
