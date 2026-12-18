"""Buy Aether refills with Crystals for Combat Training, up to the daily number in Daily's settings.

The game sells 8 refills a day at a rising price, and nothing upstream ever buys one. This is the only code that spends Crystals, so the
offer is read and checked before Confirm, Confirm is pressed once, and the dialog is reopened to see that the count fell.
"""

import re
from typing import NamedTuple

from ok import Logger

from src.en.daily_screens import count_of
from src.en.daily_screens import go_home
from src.en.daily_screens import JobFailed
from src.en.daily_screens import looks
from src.en.daily_screens import READ_LIMIT
from src.en.daily_screens import wait_text
from src.en.screen import in_region
from src.en.story import tap

logger = Logger.get_logger(__name__)

# The Crystal price of each of the day's refills, in the order the game sells them. Each one restores `AETHER_PER_REFILL`.
PRICES = (50, 50, 70, 70, 100, 100, 150, 150)
AETHER_PER_REFILL = 60
# The + beside Aether on the home screen, and the Aether counter at the top right of every other screen, the dialog's included.
AETHER_PLUS = (0.731, 0.050)
AETHER = (0.88, 0.02, 0.99, 0.08)
# The Recharge Aether dialog's buttons.
CONFIRM, CANCEL = (0.666, 0.802), (0.344, 0.806)
# The Crystals tile, the last of the dialog's recharge methods. The dialog opens on a held item instead whenever the account has one.
CRYSTAL_TILE = (0.644, 0.338)
# Where the dialog's title, its "Consume 50 Crystals to recharge 60 Aether" line and its "Remaining 8/8" count read.
DIALOG_TITLE = (0.30, 0.10, 0.70, 0.17)
OFFER_LINE = (0.20, 0.50, 0.80, 0.55)
REMAINING = (0.55, 0.60, 0.70, 0.65)
OFFER = re.compile(r"Consume\s*([\d,]+)\s*Crystals\s*to\s*recharge\s*([\d,]+)\s*Aether", re.IGNORECASE)


class Offer(NamedTuple):
    """What the Recharge Aether dialog offers."""

    # Crystals the selected refills cost.
    price: int
    # Aether they restore.
    aether: int
    # Refills the game still sells today.
    left: int
    # Refills it sells in a day.
    cap: int
    # Aether held, off the counter above the dialog.
    held: int


def price_of(refill: int) -> int:
    """Give the Crystal price of one of the day's refills.

    Args:
        refill: Which refill of the day, counted from 1, up to `len(PRICES)`.

    Returns:
        Its price in Crystals.
    """
    return PRICES[refill - 1]


def cost_of(refills: int) -> int:
    """Give what the day's first refills cost together.

    Args:
        refills: How many refills a day, the `Aether Refills` setting.

    Returns:
        Their total price in Crystals.
    """
    return sum(price_of(refill) for refill in range(1, refills + 1))


def refill_warning(refills: int) -> str:
    """Word the line shown under the `Aether Refills` setting.

    Args:
        refills: The setting's value.

    Returns:
        What the count costs each day, or "" for none.
    """
    if not refills:
        return ""
    noun, verb = ("refill", "costs") if refills == 1 else ("refills", "cost")
    return f"{refills} {noun} {verb} {cost_of(refills)} Crystals a day."


def read_offer(boxes, width: int, height: int) -> Offer | None:
    """Read the Recharge Aether dialog.

    Args:
        boxes: The current look's OCR boxes.
        width: Screen width in pixels.
        height: Screen height in pixels.

    Returns:
        The offer, or None when its line or its count does not read in full.
    """
    def text_in(region):
        return " ".join(box.name for box in sorted(boxes, key=lambda box: box.x) if in_region(box, region, width, height))

    found, count, held = OFFER.search(text_in(OFFER_LINE)), count_of(text_in(REMAINING)), count_of(text_in(AETHER))
    if found is None or count is None or held is None:
        return None
    return Offer(int(found[1].replace(",", "")), int(found[2].replace(",", "")), count.left, count.cap, held.left)


def open_offer(task) -> Offer:
    """Open the Recharge Aether dialog from the home screen, pick Crystals as the method and read it the same twice in a row.

    Args:
        task: The running task.

    Returns:
        The offer, with the dialog left open.

    Raises:
        JobFailed: If the dialog never shows or does not read, in which case it has been cancelled.
    """
    go_home(task)
    tap(task, AETHER_PLUS)
    wait_text(task, ("Recharge Aether",), DIALOG_TITLE)
    tap(task, CRYSTAL_TILE)
    last = None
    for _ in looks(task, READ_LIMIT):
        offer = read_offer(task.all_texts, task.width, task.height)
        if offer is not None and offer == last:
            return offer
        last = offer
    tap(task, CANCEL)
    raise JobFailed("the refill offer did not read")


def buy_one(task, wanted: int, need: int) -> bool:
    """Buy the day's next refill, if the setting still allows one.

    Args:
        task: The running task.
        wanted: The Aether Refills setting, the most to hold bought today. Refills bought by hand count toward it.
        need: The Aether one run of the stage costs, which the dialog's counter has to be under.

    Returns:
        True when a refill was bought, False when there is nothing more to buy.

    Raises:
        JobFailed: If the offer is not the one expected, the Aether already pays for a run, or the count did not fall after Confirm.
            Confirm is never pressed again.
    """
    if wanted <= 0:
        return False
    offer = open_offer(task)
    bought = offer.cap - offer.left
    if bought >= wanted or not offer.left:
        tap(task, CANCEL)
        return False
    if offer.held >= need:
        tap(task, CANCEL)
        raise JobFailed(f"the refill dialog shows {offer.held} Aether, enough for a run")
    price = price_of(bought + 1)
    if (offer.price, offer.aether) != (price, AETHER_PER_REFILL):
        tap(task, CANCEL)
        raise JobFailed(f"the refill offer was {offer.price} Crystals for {offer.aether} Aether, not {price} for {AETHER_PER_REFILL}")
    logger.info(f"buying Aether refill {bought + 1} of {wanted} for {price} Crystals")
    tap(task, CONFIRM)
    after = open_offer(task)
    tap(task, CANCEL)
    if after.left != offer.left - 1:
        raise JobFailed(f"the refill count stayed at {after.left} after Confirm")
    return True
