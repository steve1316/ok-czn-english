"""Tap a random spot near the middle of a button instead of its exact centre.

Upstream aims every box click at the centre of the box. The "variance" it adds is under a pixel and rounds away, so the same button is
tapped on the same pixel every time. Only clicks on a box are spread. A click aimed at a fixed point still lands exactly there.
"""

import random

from ok import Logger, og

logger = Logger.get_logger(__name__)

# Spread of a tap, as a share of the box: a standard deviation of 15%, kept inside the box's middle 70%.
BOX_SIGMA = 0.15
BOX_INNER = (0.15, 0.85)

_patched = False


def spot(relative):
    """Draw a spread position along one side of a box around the one asked for.

    Args:
        relative: The position asked for, as a share of the box side. A spot outside the middle 70% is kept reachable.

    Returns:
        The drawn share.
    """
    low, high = min(relative, BOX_INNER[0]), max(relative, BOX_INNER[1])
    return min(high, max(low, random.gauss(relative, BOX_SIGMA)))


def spreading_in_box(original):
    """Wrap `Box.relative_with_variance`, the point `click_box` aims at, so it spreads across the box.

    Args:
        original: The framework's `relative_with_variance`, which is used as it is outside a live run.

    Returns:
        The wrapped method.
    """
    def relative_with_variance(self, relative_x=0.5, relative_y=0.5):
        if og.executor is None:
            return original(self, relative_x, relative_y)
        return int(round(self.x + self.width * spot(relative_x))), int(round(self.y + self.height * spot(relative_y)))

    return relative_with_variance


def apply():
    """Spread taps on a box around the point they aim at."""
    global _patched
    if _patched:
        return
    from ok.feature.Box import Box

    Box.relative_with_variance = spreading_in_box(Box.relative_with_variance)
    _patched = True
    logger.info("taps on a button land on a random spot near its middle")
