"""Walk a Chaos run started on the home screen to the Chaos picked in the settings.

Upstream only plays a Chaos from that Chaos's own map screen, so a run started on the home screen finds nothing it knows and waits there.
Screens on the way are read in the English the client draws, not through `ocr.po`.
"""

import re

from ok import Logger

from src.en.daily_screens import HOME_MENU
from src.en.daily_screens import JobFailed
from src.en.daily_screens import at_home
from src.en.daily_screens import look
from src.en.daily_screens import looks
from src.en.daily_screens import tap_box
from src.en.daily_screens import wait_text
from src.en.dashboard import give_up
from src.en.handlers import insert_before
from src.en.handlers import register
from src.en.overrides import CHAOS_MAP
from src.en.overrides import CHAOS_MAPS
from src.en.overrides import CHAOS_TYPE
from src.en.overrides import REGULAR_CHAOS
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The one home caption Chaos's own pass leaves in English, so spotting home costs no extra read.
HOME_CAPTION = "Operational Command"
MANIFESTATION = "Chaos Manifestation"
# The map screen's Enter button, which Chaos's own pass reads as 进入.
ENTER = ("Enter", "进入")
ENTER_CORNER = (0.8, 0.8, 1.0, 1.0)
# A swipe across the map list. Left shows the maps further right.
SWIPE_LEFT = (0.8, 0.55, 0.2, 0.55)
SWIPE_RIGHT = (0.2, 0.55, 0.8, 0.55)
# Swipes each way before the list counts as not having the map. Five maps span about two screens.
MAX_SWIPES = 3
# Seconds to wait for the list to settle after a swipe.
SWIPE_WAIT = 2
NOT_LETTERS = re.compile(r"[^a-z0-9]")

_patched = False


def folded(text: str) -> str:
    """Fold text to its lowercase letters and digits, so an apostrophe OCR drops or bends still matches.

    Args:
        text: A map name, from the settings or off the screen.

    Returns:
        The folded text.
    """
    return NOT_LETTERS.sub("", text.casefold())


def map_box(task, name: str):
    """Find a map's name in the current look.

    Args:
        task: The running task, whose `all_texts` holds the look.
        name: The map's name as the settings give it.

    Returns:
        The OCR box of the name, or None when it is not on screen.
    """
    wanted = folded(name)
    return next((box for box in task.all_texts or [] if wanted in folded(box.name)), None)


def seek_map(task, name: str):
    """Look for a map's name until it shows or the list has had time to settle.

    Args:
        task: The running task, on the map list.
        name: The map's name as the settings give it.

    Returns:
        The OCR box of the name, or None when it never shows.
    """
    for _ in looks(task, SWIPE_WAIT):
        box = map_box(task, name)
        if box is not None:
            return box
    return None


def walk_regular(task, name: str) -> None:
    """Go from the home screen to a Regular Chaos map's screen.

    Args:
        task: The running task, on the home screen.
        name: The map to open, one of `CHAOS_MAPS`.

    Raises:
        JobFailed: If a screen on the way never shows or the list has no such map.
    """
    tap_box(task, wait_text(task, ("Chaos",), HOME_MENU))
    tap_box(task, wait_text(task, (MANIFESTATION,)))
    wait_text(task, CHAOS_MAPS)
    for swipe in (None, *[SWIPE_LEFT] * MAX_SWIPES, *[SWIPE_RIGHT] * MAX_SWIPES * 2):
        if swipe is not None:
            task.swipe_relative(*swipe, duration=0.5, settle_time=0.3)
        box = seek_map(task, name)
        if box is not None:
            logger.info(f"opening {name} from the Regular Chaos list")
            tap_box(task, box)
            wait_text(task, ENTER, ENTER_CORNER)
            return
    raise JobFailed(f"{name} is not in the Regular Chaos list")


def handle_chaos_entry(task) -> bool:
    """Walk a run that is on the home screen to the Chaos the settings pick.

    Args:
        task: The running Chaos task, whose `all_texts` holds Chaos's own read of this tick.

    Returns:
        True when the run was on the home screen, whether or not the walk got there. False anywhere else.
    """
    if text_in_region(task, HOME_CAPTION, HOME_MENU) is None:
        return False
    look(task)
    if not at_home(task):
        return False
    kind = task.config.get(CHAOS_TYPE, REGULAR_CHAOS)
    try:
        walk_regular(task, task.config.get(CHAOS_MAP, CHAOS_MAPS[0]))
    except JobFailed as reason:
        give_up(task, f"Could not reach {kind} Chaos: {reason}")
    return True


def install() -> None:
    """Put the walk from home ahead of everything Chaos does but its stop check."""
    insert_before("handle_save_target_member", handle_chaos_entry, only=("utils_chaos",))


def apply() -> None:
    """Let a Chaos run start on the home screen."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
