"""Ethea: draw, attack with Ripe for Harvest, then cash the Rascal Modes in for Extraction Cartridges ahead of the team's attacks.

Rascal Mode gets cheaper while kept, and Survival Protocol and most versions of Today's Duty spend it better than paying for it. The generic
picker knows none of that, and it draws with Charging Time into a hand with no room left for the Rascal Mode it makes.
"""

import re

from src.en.kits.kit import PHASE_PRIME, PHASE_SETUP, Kit, base_name, count, owned, text

CHARGING_TIME = "Charging Time"
RIPE = "Ripe for Harvest"
SURVIVAL = "Survival Protocol"
DUTY = "Today's Duty Falls to..."
REPAIR = "Makeshift Repair"
RASCAL = "Rascal Mode"
CARTRIDGE = "Extraction Cartridge"
# The line an Epiphany adds to Makeshift Repair.
REPAIR_PROCS = "Proc 1 Rascal Mode in hand"
# A Charging Time that puts its Rascal Mode straight into hand. Some Epiphanies send it to the Draw Pile or make none.
RASCAL_TO_HAND = re.compile(r"Create 1 Rascal Mode(?! in Draw Pile)")
# Draw 2 with this many in hand fills all 10 places, so the Rascal Mode has nowhere to go.
FULL_FOR_CHARGING = 9
# Survival Protocol procs at most this many, and Ripe for Harvest sends about this many to the Draw Pile.
SURVIVAL_PROCS = 6
RIPE_RASCALS = 2
# Today's Duty versions that turn Status Ailments in hand into Cartridges, and how many at most.
DUTY_CONVERTS = "cards in hand into extraction cartridge"
DUTY_CONVERT_LIMIT = 2
# The plain version heals once for each point of the dearest card in hand, so a Rascal Mode there is worth about this much more.
DUTY_HEAL_SCALE = 2


class Ethea(Kit):
    """Spends Rascal Modes through her own cards, with the attack before them and the Cartridges after."""

    name = "Ethea"
    # Rascal Mode creates the Cartridge, a step further than `owned` follows.
    cards = owned("Ethea") | {CARTRIDGE}
    places = {
        CHARGING_TIME: PHASE_SETUP,
        RIPE: PHASE_SETUP + 0.2,
        DUTY: PHASE_SETUP + 0.4,
        REPAIR: PHASE_SETUP + 0.5,
        SURVIVAL: PHASE_SETUP + 0.6,
        CARTRIDGE: PHASE_PRIME,
    }

    def held(self, name, board):
        """Keep a Charging Time that would fill the hand before its Rascal Mode lands.

        Args:
            name: The card in question.
            board: The `cards.Board` it would be played into.

        Returns:
            True to keep it.
        """
        if base_name(name) != CHARGING_TIME or not RASCAL_TO_HAND.search(text(name, board)):
            return False
        return (board.hand_size or len(board.hand)) >= FULL_FOR_CHARGING

    def worth(self, name, board, base, rate):
        """Add what Survival Protocol, Makeshift Repair and Today's Duty get out of the Rascal Modes around.

        Args:
            name: The card being valued.
            board: The `cards.Board` it would be played into.
            base: What the generic picker made of it.
            rate: Gives the generic value of any card by name, used to price a Cartridge.

        Returns:
            The value to plan with.
        """
        card = base_name(name)
        rascals = count(board.hand, {RASCAL})
        if card == SURVIVAL:
            # The Draw Pile is not on screen, so a Ripe for Harvest this battle stands for the ones waiting there.
            if count(board.battle, {RIPE}):
                rascals += RIPE_RASCALS
            return base + min(rascals, SURVIVAL_PROCS) * rate(CARTRIDGE)
        if card == REPAIR and REPAIR_PROCS in text(name, board):
            return base + min(rascals, 1) * rate(CARTRIDGE)
        if card != DUTY:
            return base
        version = " ".join(text(name, board).split()).lower()
        if DUTY_CONVERTS in version.replace("card(s)", "cards"):
            return base + min(rascals, DUTY_CONVERT_LIMIT) * rate(CARTRIDGE)
        if rascals and "highest-cost card" in version:
            return base * DUTY_HEAL_SCALE
        return base


KIT = Ethea()
