"""Pick a dish on the Season 6 "Select 1 Dish Card to upgrade." page.

Events open it over the dishes the team holds. Upstream only knows the pages for removing, copying and Epiphanies, so it waited on a grey
Select for good. The lowest-grade dish on show is picked, as it has the most to gain, and the page is skipped when none can be picked.
"""

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.recipes import RECIPES, closest, grade_at, is_orange
from src.en.screen import centre_of, frame_of, in_region, text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

TITLE, TITLE_REGION = "dish card to upgrade", (0.08, 0.02, 0.50, 0.08)
# Where the dishes' names sit, right of the combatants, and how far under a name its card is tapped.
NAMES_REGION, CARD_DROP = (0.29, 0.12, 0.96, 0.75), 0.10
# The Select button, a plain part of it, and Skip.
BUTTON, BUTTON_SPOT, SKIP = (0.900, 0.931), (0.835, 0.905), (0.717, 0.931)
# How many taps may leave Select grey before the page is skipped.
TRIES = 4
# Seconds without the page after which it counts as a new one.
FORGET = 10
PROGRESS = "_en_upgrade_dish_progress"

_patched = False


class Progress:
    """What has been tried on one showing of the page."""

    def __init__(self):
        """Start with nothing tapped."""
        self.taps = 0


def handle_upgrade_dish(task):
    """Pick the lowest-grade dish on show, then press Select.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, TITLE, TITLE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    if is_orange(task, *BUTTON_SPOT):
        task.click_relative(*BUTTON)
        task.sleep(1)
        return True
    if progress.taps >= TRIES:
        logger.info("no dish could be picked to upgrade, so the page is skipped")
        task.click_relative(*SKIP)
        task.sleep(1)
        return True
    frame, dishes = frame_of(task), []
    for box in task.all_texts:
        name = closest(box.name, RECIPES) if in_region(box, NAMES_REGION, task.width, task.height) else None
        if name is not None:
            x, y = centre_of(box, task.width, task.height)
            grade = grade_at(frame, x, y)
            if grade is not None:
                dishes.append((grade, round(y, 1), x, y, name))
    progress.taps += 1
    if dishes:
        grade, _, x, y, name = min(dishes)
        logger.info(f"upgrading {name}, grade {grade}, out of {[(dish[-1], dish[0]) for dish in sorted(dishes)]}")
        task.click_relative(x, y + CARD_DROP)
    task.sleep(1)
    return True


def apply():
    """Pick a dish to upgrade instead of waiting on the grey Select."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before("handle_archive_target_member", handle_upgrade_dish, only=("utils_chaos",)))
    _patched = True
