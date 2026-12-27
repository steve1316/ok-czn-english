"""Keep ingredients after a Season 6 Chaos is cleared.

Beating the final boss offers "Preserve Ingredients" before the settlement, and whatever is not picked is lost. Upstream predates the page.
The game's own Auto-Select fills the slots, tiles are tapped by hand where it did not, and Confirm goes only on a full pick.
"""

import re

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.recipes import CONFIRM_BUTTON, CONFIRM_SPOT, SKIP_BUTTON, is_orange
from src.en.screen import text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

# The button that opens the page. Its place is not measured yet, so it is matched by its whole text anywhere.
BUTTON = "preserveingredients"
# The page's title, "Select Ingredients to Preserve (0/1)", with how many slots are filled.
TITLE, TITLE_REGION = "ingredients to preserve", (0.30, 0.095, 0.70, 0.16)
FILLED = re.compile(r"(\d+)\s*/\s*(\d+)")
AUTO_SELECT = (0.530, 0.930)
# The first tile, how far apart the tiles are, and how many of the first row are tried.
TILE, TILE_PITCH, TILES = (0.090, 0.270), 0.091, 8
# How many times Auto-Select is pressed before the tiles are tapped, and how many times the opening button is.
AUTO_TRIES, OPENS = 2, 3
# Seconds without seeing the page or its button after which it counts as a new one.
FORGET = 60
PROGRESS = "_en_preserve_progress"

_patched = False


class Progress:
    """What has been tried on one showing of the page."""

    def __init__(self):
        """Start with nothing tried."""
        # How many times the opening button was pressed, and how many tries were made at filling the slots.
        self.opened = self.tries = 0


def handle_preserve(task):
    """Open the Preserve Ingredients page, fill its slots, and confirm.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    title = text_in_region(task, TITLE, TITLE_REGION)
    if title is None:
        button = next((box for box in task.all_texts if box.name.casefold().replace(" ", "") == BUTTON), None)
        if button is None:
            return False
        progress = progress_on(task, PROGRESS, Progress, FORGET)
        if progress.opened >= OPENS:
            return False
        progress.opened += 1
        logger.info("the run is won, so its ingredients are preserved")
        task.click_box(button)
        task.sleep(1)
        return True
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    count = FILLED.search(title.name)
    full = count is not None and int(count.group(1)) >= int(count.group(2))
    lit = is_orange(task, *CONFIRM_SPOT)
    if lit and (full or progress.tries >= AUTO_TRIES + TILES):
        logger.info(f"preserving the picked ingredients: {title.name}")
        task.click_relative(*CONFIRM_BUTTON)
    elif progress.tries < AUTO_TRIES:
        task.click_relative(*AUTO_SELECT)
    elif progress.tries < AUTO_TRIES + TILES:
        task.click_relative(TILE[0] + (progress.tries - AUTO_TRIES) * TILE_PITCH, TILE[1])
    else:
        logger.info("no ingredient can be picked to preserve, so the page is skipped")
        task.click_relative(*SKIP_BUTTON)
    progress.tries += 1
    task.sleep(1)
    return True


def apply():
    """Keep what a cleared run may keep of its ingredients."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before("handle_archive_target_member", handle_preserve, only=("utils_chaos",)))
    _patched = True
