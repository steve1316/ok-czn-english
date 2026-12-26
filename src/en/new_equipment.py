"""Take equipment marked with the orange "N", which the collection does not hold yet.

Upstream picks between two pieces by its priority lists, then by an empty slot, then at random, so it can pass over a piece the player
has never had. The tap is moved to the new piece, unless a Mythic is on offer. On the install screen a new piece is also let past
`EXTRACT_SPARE`, so it is equipped wherever it fills a slot or is an upgrade.
"""

from ok import Logger

from src.en.equipment import MYTHIC_GRADE, game_grade, recording_offers
from src.en.handlers import loaded, register, standing_in, wrap
from src.en.overrides import EXTRACT_SPARE
from src.en.rewards import has_badge
from src.en.shop import TAKE_NEW_EQUIPMENT
from src.en.state import say_once

logger = Logger.get_logger(__name__)

TAG = "new equipment"
# Where the badge is drawn on each piece of the choice screen, top piece first. It is the top right corner of the piece's picture, which
# keeps the orange tick on the picture's left corner out.
CHOICE_BADGES = ((0.340, 0.200, 0.370, 0.245), (0.340, 0.533, 0.370, 0.580))
# The same corner on the install screen, which shows one piece.
INSTALL_BADGE = (0.140, 0.350, 0.185, 0.420)
# The disc's size as shares of the frame's height. It measures 26 to 28 pixels at 1080, smaller than on a card.
BADGE_SIZE = (0.020, 0.031)

_patched = False


def taking_new(handler, utils):
    """Wrap `handle_equipment` so a new piece is picked first, and is not extracted while it would be of use.

    Args:
        handler: The handler to wrap, upstream's or another patch's.
        utils: The module holding `_equipment_info`, `_move_and_click` and the config reader, the seams this reads through.

    Returns:
        The wrapped handler.
    """
    def wrapped(task):
        tap, read = utils._move_and_click, utils._get_config_value
        offered, noted = recording_offers(utils._equipment_info)

        def new_first(task_, x, y):
            # Upstream sets `click_position` only on the choice screen's pieces, and reads them top first.
            pieces = [piece for piece in offered if piece.get("click_position")]
            if len(pieces) != len(CHOICE_BADGES) or not read(task_, TAKE_NEW_EQUIPMENT, True) or any(game_grade(piece) == MYTHIC_GRADE for piece in pieces):
                return tap(task_, x, y)
            new = [piece for piece, badge in zip(pieces, CHOICE_BADGES) if has_badge(task_, badge, BADGE_SIZE)]
            if new and (x, y) not in [piece["click_position"] for piece in new]:
                logger.info(f"taking {new[0]['name']}, which is new to the collection")
                x, y = new[0]["click_position"]
            return tap(task_, x, y)

        def kept(task_, key, default):
            value = read(task_, key, default)
            if key == EXTRACT_SPARE and value != default and read(task_, TAKE_NEW_EQUIPMENT, True) and has_badge(task_, INSTALL_BADGE, BADGE_SIZE):
                say_once(task_, TAG, f"this piece is new to the collection, so {EXTRACT_SPARE} leaves it to whoever it upgrades")
                return default
            return value

        with standing_in(utils, _equipment_info=noted, _move_and_click=new_first, _get_config_value=kept):
            return handler(task)

    return wrapped


def install(utils):
    """Wrap the equipment handler.

    Args:
        utils: The loaded `utils` module, or None when it is not importable yet.
    """
    if utils is not None:
        wrap(utils, "handle_equipment", lambda handler: taking_new(handler, utils), TAG)


def apply():
    """Take new equipment first."""
    global _patched
    if _patched:
        return
    register(lambda: install(loaded("utils")))
    _patched = True
