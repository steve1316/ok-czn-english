"""Walk a Chaos run started on the home screen to the Chaos picked in the settings.

Upstream only plays a Chaos from that Chaos's own map screen, so a run started on the home screen finds nothing it knows and waits there.
Screens on the way are read in the English the client draws, not through `ocr.po`.
"""

import re

from ok import Logger

from src.en.daily_screens import HOME_MENU
from src.en.daily_screens import JobFailed
from src.en.daily_screens import WAKE
from src.en.daily_screens import at_home
from src.en.daily_screens import looks
from src.en.daily_screens import tap_box
from src.en.daily_screens import wait_text
from src.en.dashboard import give_up
from src.en.handlers import insert_before
from src.en.handlers import register
from src.en.overrides import CHAOS_MAP
from src.en.overrides import CHAOS_MAPS
from src.en.overrides import CHAOS_TYPE
from src.en.overrides import EVENT_CHAOS
from src.en.overrides import REGULAR_CHAOS
from src.en.screen import centre_of
from src.en.screen import in_region
from src.en.screen import text_in_region
from src.en.story import tap

logger = Logger.get_logger(__name__)

# What marks the home screen in Chaos's own pass, so spotting it costs no extra read. 故事 is the Story button upstream stops a mode on,
# and OCR reads the other caption as "perational Command" on some frames while the menu animates in. Plain "Command" would also take the
# equipment "The Final Command" and the card "Tactical Command".
HOME_MARKS = ("rational Command", "故事")
# Seconds of raw looks for the home screen to read whole.
HOME_WAIT = 3
# How long a frame stays textless before it is taken for the home screensaver. A loading screen fills in well inside this.
BLANK_WAIT = 5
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
# The calendar icon with the star on the home screen, which opens the Event list.
STAR = (0.777, 0.05)
TITLE_BAR = (0.0, 0.0, 0.3, 0.1)
# The Event list's banner column, below its "Recommended Events" header, and the headers that are not banners.
EVENT_COLUMN = (0.0, 0.17, 0.25, 1.0)
EVENT_HEADERS = ("Recommended Events", "Regular Events")
# A banner caption's second line sits this close under its first. Banners are ~0.125 apart.
SAME_BANNER = 0.06
# What an open banner's right half shows only for the Event Chaos.
EVENT_MARKERS = ("Weekly Progress", "Supply Store")
RIGHT_HALF = (0.5, 0.0, 1.0, 1.0)
MOVE_TO = "Move to"
MOVE_CORNER = (0.6, 0.8, 1.0, 1.0)
SWIPE_UP = (0.12, 0.8, 0.12, 0.2)
SWIPE_DOWN = (0.12, 0.2, 0.12, 0.8)
# Swipes each way along the Event list. The PC client's list ran to three screens.
MAX_PAGES = 5
# How long a swiped list gets to hold still. On PC it springs back from past either end, by 0.035 of the screen, after the first read.
SETTLE_WAIT = 2
# How far a banner may drift between two reads and still count as holding still, for OCR's own jitter.
STILL = 0.01
# How far under the hub's "Chaos" node its "Weekly Progress" line sits, down and across. Measured at 0.040 and 0.021.
UNDER_CHAOS = (0.06, 0.05)
# Seconds for an opened banner and for the event hub to draw.
BANNER_WAIT = 2
HUB_WAIT = 10
NO_EVENT_CHAOS = "No Event Chaos is running right now"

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


def seek(task, find, seconds: float):
    """Keep looking until a finder answers or time runs out.

    Args:
        task: The running task.
        find: Called with the task after each look. Returns what it found, or None.
        seconds: How long to keep looking.

    Returns:
        What `find` last answered, None when it never found anything.
    """
    for _ in looks(task, seconds):
        found = find(task)
        if found is not None:
            return found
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
        box = seek(task, lambda task: map_box(task, name), SWIPE_WAIT)
        if box is not None:
            logger.info(f"opening {name} from the Regular Chaos list")
            tap_box(task, box)
            wait_text(task, ENTER, ENTER_CORNER)
            return
    raise JobFailed(f"{name} is not in the Regular Chaos list")


def banners(task) -> list:
    """Read the Event list's banners down its left column, one caption box each.

    Args:
        task: The running task, on the Event list.

    Returns:
        The first caption line of each banner, top to bottom.
    """
    headers = {folded(header) for header in EVENT_HEADERS}
    found = []
    for box in sorted(task.all_texts or [], key=lambda box: box.y):
        if folded(box.name) in headers or not in_region(box, EVENT_COLUMN, task.width, task.height):
            continue
        if found and centre_of(box, task.width, task.height)[1] - centre_of(found[-1], task.width, task.height)[1] < SAME_BANNER:
            continue
        found.append(box)
    return found


def swipe_list(task, path: tuple) -> None:
    """Swipe the Event list and look until its banners hold still, so a tap lands where a banner rests and not where it sprang from.

    Args:
        task: The running task, on the Event list.
        path: The swipe, as `SWIPE_UP` or `SWIPE_DOWN`.
    """
    task.swipe_relative(*path, duration=0.5, settle_time=0.3)
    before = None
    for _ in looks(task, SETTLE_WAIT):
        now = [centre_of(box, task.width, task.height)[1] for box in banners(task)]
        if before is not None and len(now) == len(before) and all(abs(a - b) <= STILL for a, b in zip(now, before)):
            return
        before = now


def to_top(task) -> None:
    """Swipe the Event list down until its banners stop changing, since it opens on the last event looked at.

    Args:
        task: The running task, on the Event list.
    """
    before = [folded(box.name) for box in banners(task)]
    for _ in range(MAX_PAGES):
        swipe_list(task, SWIPE_DOWN)
        after = [folded(box.name) for box in banners(task)]
        if after == before:
            return
        before = after


def event_chaos_shows(task):
    """Say whether the open banner is the Event Chaos.

    Args:
        task: The running task, on the Event list.

    Returns:
        True when both markers are on the right half, otherwise None so `seek` keeps looking.
    """
    return all(text_in_region(task, marker, RIGHT_HALF) for marker in EVENT_MARKERS) or None


def hub_chaos(task):
    """Find the event hub's Chaos node, the "Chaos" caption with "Weekly Progress" just under it.

    Args:
        task: The running task, on the event hub.

    Returns:
        The node's "Chaos" box, or None when it is not on screen.
    """
    boxes = task.all_texts or []
    lines = [centre_of(box, task.width, task.height) for box in boxes if "weeklyprogress" in folded(box.name)]
    for box in boxes:
        if folded(box.name) != "chaos":
            continue
        x, y = centre_of(box, task.width, task.height)
        if any(0 < below - y <= UNDER_CHAOS[0] and abs(across - x) <= UNDER_CHAOS[1] for across, below in lines):
            return box
    return None


def walk_event(task) -> None:
    """Go from the home screen to this week's Event Chaos map screen, through the Event list.

    Args:
        task: The running task, on the home screen.

    Raises:
        JobFailed: If a screen on the way never shows or no banner is the Event Chaos.
    """
    tap(task, STAR)
    wait_text(task, ("Event",), TITLE_BAR)
    to_top(task)
    tried = set()
    for page in range(MAX_PAGES):
        if page:
            swipe_list(task, SWIPE_UP)
        # The column stays put while the right half changes, so the boxes from this one look hold their places.
        fresh = [banner for banner in banners(task) if folded(banner.name) not in tried]
        if page and not fresh:
            break
        for banner in fresh:
            tried.add(folded(banner.name))
            tap_box(task, banner)
            if seek(task, event_chaos_shows, BANNER_WAIT):
                logger.info(f"the Event Chaos is under {banner.name}")
                tap_box(task, wait_text(task, (MOVE_TO,), MOVE_CORNER))
                node = seek(task, hub_chaos, HUB_WAIT)
                if node is None:
                    raise JobFailed("the event hub's Chaos node never showed")
                tap_box(task, node)
                wait_text(task, ENTER, ENTER_CORNER)
                return
    raise JobFailed(NO_EVENT_CHAOS)


def wake(task) -> bool:
    """Tap the home screensaver awake when a textless frame stays that way, as it does when a run is started after the game sat idle.

    Args:
        task: The running Chaos task, whose `all_texts` came back empty this tick.

    Returns:
        True when it tapped, False when text showed up in time.
    """
    if seek(task, lambda task: task.all_texts or None, BLANK_WAIT) is not None:
        # Leave the empty read in place rather than the raw English one, so the next tick reads the screen through `ocr.po` again.
        task.all_texts = []
        return False
    tap(task, WAKE)
    return True


def handle_chaos_entry(task) -> bool:
    """Walk a run that is on the home screen to the Chaos the settings pick.

    Args:
        task: The running Chaos task, whose `all_texts` holds Chaos's own read of this tick.

    Returns:
        True when the run was on the home screen or its screensaver, whether or not the walk got there. False anywhere else.
    """
    if not task.all_texts:
        return wake(task)
    if not any(text_in_region(task, mark, HOME_MENU) for mark in HOME_MARKS):
        return False
    chaos_read = task.all_texts
    if not seek(task, lambda task: at_home(task) or None, HOME_WAIT):
        # The looks left the raw English read in place, which the handlers below would compare their Chinese against.
        task.all_texts = chaos_read
        return False
    kind = task.config.get(CHAOS_TYPE, REGULAR_CHAOS)
    try:
        if kind == EVENT_CHAOS:
            walk_event(task)
        else:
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
