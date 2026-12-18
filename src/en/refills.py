"""Price the Aether refills Daily may buy with Crystals, and word the warning shown under their setting.

The game sells 8 refills a day at a rising price, and nothing upstream ever buys one. The settings card warns what the chosen count
costs before a run spends anything.
"""

# The Crystal price of each of the day's refills, in the order the game sells them. Each one restores `AETHER_PER_REFILL`.
PRICES = (50, 50, 70, 70, 100, 100, 150, 150)
AETHER_PER_REFILL = 60


def price_of(refill: int) -> int:
    """Give the Crystal price of one of the day's refills.

    Args:
        refill: Which refill of the day, counted from 1, up to `len(PRICES)`.

    Returns:
        Its price in Crystals.
    """
    return PRICES[refill - 1]


def cost_of(refills: int) -> int:
    """Give what the day's first refills cost together.

    Args:
        refills: How many refills a day, the `Aether Refills` setting.

    Returns:
        Their total price in Crystals.
    """
    return sum(price_of(refill) for refill in range(1, refills + 1))


def refill_warning(refills: int) -> str:
    """Word the line shown under the `Aether Refills` setting.

    Args:
        refills: The setting's value.

    Returns:
        What the count costs each day, or "" for none.
    """
    if not refills:
        return ""
    noun, verb = ("refill", "costs") if refills == 1 else ("refills", "cost")
    return f"{refills} {noun} {verb} {cost_of(refills)} Crystals a day."
