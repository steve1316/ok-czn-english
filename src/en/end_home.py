"""Take Chaos and Sortie back to the home screen when they stop themselves.

Upstream stops a mode wherever its last handler left it, such as a Chaos result screen at the round limit or Sortie with no Aether left.
Every way a mode ends itself goes through `disable`, so the trip home is made there. Story stays wherever it ends. Chaos's round limit
also waits for the run to get back to its map, so the screens after the result, Save Data among them, are played out by upstream first.
"""

from ok import Logger

from src.en.chaos_entry import ENTER
from src.en.chaos_entry import ENTER_CORNER
from src.en.daily_screens import go_home
from src.en.handlers import loaded
from src.en.handlers import register
from src.en.handlers import wrap
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The modes that end on the home screen, by class name.
MODES = ("ChaosMode", "SortieMode")
TAG = "end_home.at_rest"

_patched = False


def ending_itself(task) -> bool:
    """Say whether a mode is stopping itself, from its own run, rather than being stopped from outside.

    The Stop button and the MCP bridge disable a mode from their own threads, and Chaos switches Sortie off as it starts. None of those
    should walk the game anywhere.

    Args:
        task: The task `disable` was called on.

    Returns:
        True when the task is one of `MODES`, still on, and the executor's current task on the executor's own thread.
    """
    executor = getattr(task, "executor", None)
    return (type(task).__name__ in MODES and task.enabled and executor is not None and executor.is_executor_thread()
            and executor.current_task is task)


def homeward(original):
    """Wrap `disable` so a mode that stops itself goes home first.

    Args:
        original: `TriggerTask.disable` as ok-script defines it.

    Returns:
        The wrapped method.
    """

    def disable(self):
        if ending_itself(self):
            try:
                go_home(self)
            except Exception as error:
                # The run is over whatever happens here, and a capture error or a Stop press must not keep the mode from stopping.
                logger.info(f"{type(self).__name__} ended away from home: {error}")
        original(self)

    return disable


def stopping_at_rest(original):
    """Wrap upstream's round-limit stop so Chaos only stops on the map screen its next run would be entered from.

    Args:
        original: `handle_auto_stop` as currently installed.

    Returns:
        The wrapped handler.
    """

    def handle_auto_stop(task):
        if type(task).__name__ == "ChaosMode" and not any(text_in_region(task, caption, ENTER_CORNER) for caption in ENTER):
            return False
        return original(task)

    return handle_auto_stop


def install(utils) -> None:
    """Hold Chaos's round-limit stop wherever the run reaches it.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is not None:
        wrap(utils, "handle_auto_stop", stopping_at_rest, TAG)


def apply():
    """Send Chaos and Sortie home whenever they stop themselves, Chaos once its last run has played out."""
    global _patched
    if _patched:
        return
    from ok.task.task import TriggerTask

    TriggerTask.disable = homeward(TriggerTask.disable)
    register(lambda: install(loaded("utils")))
    _patched = True
