"""Dismiss the card shown when Chaos exploration levels up and unlocks an Exploration Record.

It follows a won run and has no "Tap to close the window." caption, only a down arrow under the card. Upstream has no handler for it, so the
bot waited on it for good. The arrow is tapped here.
"""

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.screen import text_in_region

logger = Logger.get_logger(__name__)

# The line above the card, "Unlocked Exploration Records appear as rewards in Chaos.", and where it sits as (x1, y1, x2, y2).
CAPTION, CAPTION_REGION = "Unlocked Exploration Record", (0.30, 0.12, 0.70, 0.19)
# The down arrow under the card.
ARROW = (0.500, 0.941)

_patched = False


def handle_unlocked_record(task):
    """Tap the arrow under an unlocked Exploration Record.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, CAPTION, CAPTION_REGION) is None:
        return False
    logger.info("an Exploration Record was unlocked, so its card is dismissed")
    task.click_relative(*ARROW)
    task.sleep(1)
    return True


def install():
    """Put the handler ahead of the centre Confirm in Chaos."""
    insert_before("handle_center_confirm", handle_unlocked_record, only=("utils_chaos",))


def apply():
    """Dismiss unlocked Exploration Records."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
