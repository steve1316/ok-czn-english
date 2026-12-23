"""Say what the run decided, once, instead of once a frame.

The handlers that judge a screen run on every tick that screen is up, so a decision they take is a decision
they take three or four times a second. Upstream's answer was mostly to say nothing at all, which is why a log
could run to 33 MB a day and still not tell you why a piece of equipment was passed over.

What a handler has done on one showing of a page is kept here too, for the pages that take several steps.
"""

import time

from ok import Logger

logger = Logger.get_logger(__name__)

# Where the last line said under each tag is kept, per task.
SAID = "_en_said"

# The categories a line can belong to. One per thing the run decides, so `grep -F "[gear]"` pulls a day's
# equipment and shop decisions out of a file that also holds every card played.
RUN = "run"
CARD = "card"
BATTLE = "battle"
GEAR = "gear"


def say_once(task, tag, message):
    """Log a decision unless this task's last line under the same tag said exactly it.

    A tag groups the lines a category writes so one of them can be pulled out of a day's file with `grep -F`.
    What is remembered lives on the task and is dropped when `task.info` is empty - the framework's own
    start-of-run signal, `_mark_task_enabled` calling `info_clear()` - so a second run says everything afresh.

    Args:
        task: The running task, which is where the memo lives.
        tag: The category this line belongs to, such as `gear` or `battle`.
        message: The line to log, without its tag.

    Returns:
        True when the line was logged, False when it repeated the last one.
    """
    said = getattr(task, SAID, None)
    if said is None:
        said = {}
        setattr(task, SAID, said)
    # An empty Info dict means the framework has just cleared it for a new run.
    if not getattr(task, "info", None):
        said.clear()
    if said.get(tag) == message:
        return False
    said[tag] = message
    logger.info(f"[{tag}] {message}")
    return True


def progress_on(task, attribute, build, forget):
    """Get what has been done on one showing of a page, started afresh when the page was not seen for a while.

    Args:
        task: The running task.
        attribute: The task attribute the progress is kept under.
        build: Makes a fresh progress object, which gains a `seen` stamp.
        forget: Seconds without the page after which it counts as a new showing.

    Returns:
        The progress object.
    """
    progress, now = getattr(task, attribute, None), time.monotonic()
    if progress is None or now - progress.seen > forget:
        progress = build()
        setattr(task, attribute, progress)
    progress.seen = now
    return progress
