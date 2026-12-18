"""List the Combat Training stages Daily can spend Aether on.

Simulation's Combat Training has five areas, each a scrolling list of stages named by the material they drop. Upstream never opens
it. Each stage is offered in the settings by a label that names its area, and found on screen by the name the game shows.
"""

from typing import NamedTuple


class Stage(NamedTuple):
    """One Combat Training stage."""

    # What the settings drop-down shows, such as "Combatants: Striker".
    label: str
    # The area tab it sits under, as the game names it.
    area: str
    # The stage's name in the area's list, as the game shows it.
    name: str
    # Aether one run costs.
    cost: int


# Area -> (Aether a run costs, the prefix every stage name there shares, the short names after it).
AREAS = {
    "Growth": (20, "", ("Unit", "Combatant Level Up Materials", "Partner Level Up Materials")),
    "Combatants": (20, "Combatant Promotion Materials - ", ("Striker", "Vanguard", "Ranger", "Hunter", "Psionic", "Controller")),
    "Partners": (20, "Partner Promotion Materials - ", ("Striker", "Vanguard", "Ranger", "Hunter", "Psionic", "Controller")),
    "Potential": (20, "Potential Materials - ", ("Passion", "Order", "Instinct", "Void", "Justice")),
    "Memory Fragments": (60, "", ("Radiance and Snowflake", "Evolution and Thorns", "Prelude and Dreams", "Yearning and Reign", "Flames and the Orb",
                                  "Phase and Trace", "Glory and Authority", "Cycle and Civilization", "Greed and Tenacity", "Scarab and Promise",
                                  "Corpses and Tools")),
}
# Stage names the game spells unlike the rest of their area.
SPELLED = {"Partner Promotion Materials - Vanguard": "Partner Promotion Material - Vanguard"}
# Every stage, keyed by its settings label, in the order the drop-downs list them.
STAGES: dict[str, Stage] = {f"{area}: {short}": Stage(f"{area}: {short}", area, SPELLED.get(prefix + short, prefix + short), cost)
                            for area, (cost, prefix, shorts) in AREAS.items() for short in shorts}
