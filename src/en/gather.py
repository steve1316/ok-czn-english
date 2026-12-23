"""Pick what to gather on Season 6's Gather page.

The page offers Harvest and Search the Area, sometimes with a third option whose finds are random, and lists what the selected one can give.
Upstream predates it and waits on a Confirm that stays grey. Each known option is looked at in turn, and the one with more bookmarked
ingredients the run carries none of is confirmed.
"""

import numpy as np
from ok import Logger

from src.en.handlers import insert_before, register
from src.en.recipes import CONFIRM_BUTTON, CONFIRM_SPOT, SKIP_BUTTON, is_orange, is_short
from src.en.screen import colour_share, frame_of, patch_of, shifted, text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

# The page's title, and the strip its option names run along. Two options sit elsewhere than three, so they are found by name.
TITLE, TITLE_REGION = "gather", (0.44, 0.10, 0.56, 0.155)
NAMES_REGION = (0.20, 0.66, 0.80, 0.71)
# The options worth taking, the one that wins a tie first.
OPTIONS = ("Search the Area", "Harvest")
# The first item tile's bookmark tag and carried count, how far apart the tiles are, and how many can show.
TAG = (0.074, 0.805, 0.088, 0.835)
COUNT = (0.065, 0.930, 0.086, 0.962)
PITCH = 0.0733
TILES = 8
# The tag's light green, as HSV bounds. It fills 0.72 or more of its box, against 0.
TAG_LOW, TAG_HIGH = np.array((50, 60, 200), dtype=np.uint8), np.array((75, 200, 255), dtype=np.uint8)
TAG_SHARE = 0.4
# How many looks the page gets with no known option on it before it is skipped, and how many taps before a pick is given up on.
LOOKS, TAPS = 5, 8
# Seconds without seeing the page after which it counts as a new one.
FORGET = 15
PROGRESS = "_en_gather_progress"

_patched = False


class Progress:
    """What has been read on one showing of the Gather page."""

    def __init__(self):
        """Start with nothing read."""
        # Bookmarked ingredients the run is missing, by option name.
        self.missing = {}
        # The option tapped last, whose items the page is showing.
        self.selected = None
        # How many times the page was seen without a known option, and how many times an option was tapped.
        self.looks = self.taps = 0


def missing_items(task):
    """Count the bookmarked ingredients on show that the run carries none of.

    Args:
        task: The running task, whose frame shows the page.

    Returns:
        How many tiles carry both a bookmark tag and a red count.
    """
    frame = frame_of(task)
    return sum(colour_share(patch_of(frame, shifted(TAG, tile * PITCH)), TAG_LOW, TAG_HIGH) >= TAG_SHARE and is_short(frame, shifted(COUNT, tile * PITCH))
               for tile in range(TILES))


def handle_gather(task):
    """Look at each known option, then confirm the one with more missing ingredients.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, TITLE, TITLE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    shown = {name: box for name in OPTIONS if (box := text_in_region(task, name, NAMES_REGION))}
    lit = is_orange(task, *CONFIRM_SPOT)
    if not shown or progress.taps >= TAPS:
        progress.looks += 1
        if progress.looks >= LOOKS:
            logger.info("no known Gather option can be picked, so the page is left")
            task.click_relative(*(CONFIRM_BUTTON if lit else SKIP_BUTTON))
        task.sleep(1)
        return True
    if lit and progress.selected in shown and progress.selected not in progress.missing:
        progress.missing[progress.selected] = missing_items(task)
        logger.info(f"{progress.selected} can give {progress.missing[progress.selected]} bookmarked ingredients the run has none of")
    unread = next((name for name in shown if name not in progress.missing), None)
    choice = unread or max(shown, key=progress.missing.get)
    if unread is None and lit and progress.selected == choice:
        logger.info(f"gathering with {choice}")
        task.click_relative(*CONFIRM_BUTTON)
        setattr(task, PROGRESS, None)
    else:
        progress.selected = choice
        progress.taps += 1
        task.click_box(shown[choice])
    task.sleep(1)
    return True


def apply():
    """Choose on the Gather page instead of waiting on its grey Confirm."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before("handle_archive_target_member", handle_gather, only=("utils_chaos",)))
    _patched = True
