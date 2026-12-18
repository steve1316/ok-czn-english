"""Spend Aether on the Combat Training stages picked in Daily's settings.

Upstream never opens Simulation's Combat Training. Each of its five areas is a scrolling list of stages, and a stage is a real fight with
the team saved on it, whose Combat Efficiency packs up to six runs into one fight. The stage keeps the last difficulty and efficiency it
was entered at, so both are set and the price on Enter is read before every fight.
"""

import re
from collections import Counter
from typing import NamedTuple

from ok import Logger

from src.en.daily_screens import count_of
from src.en.daily_screens import go_home
from src.en.daily_screens import JobFailed
from src.en.daily_screens import look
from src.en.daily_screens import looks
from src.en.daily_screens import READ_LIMIT
from src.en.daily_screens import tap_box
from src.en.daily_screens import wait_text
from src.en.overrides import DIFFICULTY
from src.en.overrides import HIGHEST
from src.en.overrides import OFF
from src.en.overrides import REFILLS
from src.en.overrides import SLOTS
from src.en.refills import AETHER
from src.en.refills import buy_one
from src.en.screen import frame_of
from src.en.screen import in_region
from src.en.screen import lines_in
from src.en.screen import text_in_region
from src.en.story import AUTO_REGION
from src.en.story import auto_off
from src.en.story import BATTLE_AUTO_IMAGE
from src.en.story import BATTLE_AUTO_SLOT
from src.en.story import button_off
from src.en.story import handle_fast_forward
from src.en.story import tap

logger = Logger.get_logger(__name__)


# Simulation on the home screen, and Combat Training's card on the Simulation screen, with where the card's caption reads.
SIMULATION = (0.875, 0.352)
COMBAT_TRAINING = (0.144, 0.500)
SIMULATION_CARDS = (0.0, 0.60, 1.0, 0.80)
# Where a screen's title reads.
TITLE = (0.0, 0.0, 0.35, 0.09)
TEAM_TITLE = "Team Formation"
# The area names down the left, and the stage names in the list beside them, which leaves out each stage's price.
AREA_COLUMN = (0.0, 0.12, 0.30, 0.68)
STAGE_LIST = (0.65, 0.12, 0.92, 1.0)
# The drag that scrolls the stage list up by about two rows. Drags rather than the wheel, so it works on Android too.
DRAG_FROM, DRAG_TO = (0.78, 0.80), (0.78, 0.35)
# The difficulty strip: its numbers sit `STEP` apart, with the selected one centred at `SELECTED_X`. Taps land on `STRIP_Y`.
STRIP = (0.62, 0.26, 1.0, 0.33)
SELECTED_X, STEP, STRIP_Y = 0.832, 0.048, 0.295
# A number read right of this is a higher difficulty than the selected one.
RIGHT_OF = 0.85
# The furthest one tap on the strip reaches, in steps, so it stays on the numbers drawn.
MAX_REACH = 3
# Combat Efficiency's line, its - and + buttons, and the cap printed beside +. Memory Fragments stages draw none of them.
EFFICIENCY = (0.70, 0.76, 0.97, 0.81)
MINUS, PLUS = (0.695, 0.832), (0.969, 0.832)
EFFICIENCY_CAP = (0.92, 0.81, 0.96, 0.85)
EFFICIENCY_LINE = re.compile(r"Efficiency\D*(\d+)")
# Enter, and the price printed on it.
ENTER = (0.723, 0.914)
PRICE = (0.90, 0.89, 0.99, 0.94)
# The result screen's Reward heading and its bottom bar, which holds Retry and Confirm. Reward reads at y 0.627, or 0.579 on Memory Fragments.
REWARD = (0.50, 0.54, 0.72, 0.67)
RESULT_BAR = (0.50, 0.88, 1.0, 0.96)
# The warning Enter opens when the team is under the recommended level, its "Do not show again today" box and its Enter.
PREP_TITLE, PREP_HEAD = "Battle Prep Confirmation", (0.30, 0.12, 0.70, 0.22)
PREP_TICK, PREP_ENTER = (0.403, 0.723), (0.666, 0.831)
# Seconds a fight may take. Seen live: under 30 at difficulty 10.
FIGHT_LIMIT = 600
# Looks at a result bar without a Reward before the fight counts as lost, in case Reward draws a moment late.
LOSS_LOOKS = 3
# Taps allowed while setting the difficulty or the efficiency, and drags while looking for a stage.
MAX_STEPS = 12
NOTHING_PICKED = "no stage picked"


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


class StageMissing(JobFailed):
    """A picked stage is not in its area's list. Only its own slot fails."""


def fold(text: str) -> str:
    """Fold a stage name so a read and the name it should be compare equal.

    Args:
        text: A stage name, from `Stage.name` or off the screen.

    Returns:
        The name in lower case without spaces, with "Materials" cut to "Material", which the game uses for one stage.
    """
    return re.sub(r"\s+", "", text.casefold()).replace("materials", "material")


def number_in(task, region: tuple) -> int | None:
    """Read the first number in a region.

    Args:
        task: The running task, whose `all_texts` holds the current look.
        region: Where to read, as `(left, top, right, bottom)` screen fractions.

    Returns:
        The number, or None when none reads there.
    """
    found = re.search(r"\d+", lines_in(task, region))
    return None if found is None else int(found[0])


def fight_size(aether: int, cost: int, cap: int, runs_left: int | None) -> int:
    """Pick how many runs the next fight takes.

    Args:
        aether: The Aether held, read off Team Formation.
        cost: Aether one run costs, from the `Stage`.
        cap: The most runs one fight takes, the Combat Efficiency cap read off the screen.
        runs_left: Runs still wanted on this slot, or None to run until the Aether is gone.

    Returns:
        The number of runs, 0 when not even one can be paid for.
    """
    size = min(cap, aether // cost)
    return size if runs_left is None else min(size, runs_left)


def shown_difficulty(boxes, width: int, height: int) -> int | None:
    """Work out the selected difficulty from the numbers read on the strip.

    Args:
        boxes: The current look's OCR boxes.
        width: Screen width in pixels.
        height: Screen height in pixels.

    Returns:
        The difficulty most of the strip's numbers agree on, or None when no number reads.
    """
    votes = Counter()
    for box in boxes:
        if box.name.strip().isdigit() and in_region(box, STRIP, width, height):
            x = (box.x + box.width / 2) / width
            votes[int(box.name) - round((x - SELECTED_X) / STEP)] += 1
    return votes.most_common(1)[0][0] if votes else None


def listed(task) -> list:
    """Find the stage names in the current look of the list.

    Args:
        task: The running task, whose `all_texts` holds the current look.

    Returns:
        Their OCR boxes, top to bottom.
    """
    boxes = [box for box in task.all_texts if in_region(box, STAGE_LIST, task.width, task.height)]
    return sorted(boxes, key=lambda box: box.y)


def open_stage(task, stage: Stage) -> None:
    """Go from wherever the game is to the stage's Team Formation.

    Args:
        task: The running task.
        stage: The stage to open.

    Raises:
        StageMissing: If the stage is not in its area's list.
        JobFailed: If a screen on the way never shows.
    """
    go_home(task)
    tap(task, SIMULATION)
    wait_text(task, ("Combat Training",), SIMULATION_CARDS, 15)
    tap(task, COMBAT_TRAINING)
    wait_text(task, ("Combat Training",), TITLE, 15)
    tap_box(task, wait_text(task, (stage.area,), AREA_COLUMN))
    names = {fold(other.name) for other in STAGES.values() if other.area == stage.area}
    for _ in looks(task, READ_LIMIT):
        if any(fold(box.name) in names for box in listed(task)):
            break
    wanted, seen = fold(stage.name), None
    for _ in range(MAX_STEPS):
        boxes = listed(task)
        found = next((box for box in boxes if fold(box.name) == wanted), None)
        if found is not None:
            tap_box(task, found)
            wait_text(task, (TEAM_TITLE,), TITLE)
            return
        reads = [fold(box.name) for box in boxes]
        if reads == seen:
            raise StageMissing(f"{stage.label} is not in the list")
        seen = reads
        task.swipe_relative(*DRAG_FROM, *DRAG_TO, settle_time=0.5)
        look(task)
    raise StageMissing(f"{stage.label} did not show in {MAX_STEPS} drags")


def settle_strip(task) -> None:
    """Look until the difficulty strip reads the same twice in a row.

    A stage scrolls its strip to the last difficulty fought as it opens, and a frame taken mid-scroll can show a number that is not the one
    it settles on. A strip that never reads the same twice is left to `set_difficulty` after `READ_LIMIT`.

    Args:
        task: The running task, on Team Formation.
    """
    last = ()
    for _ in looks(task, READ_LIMIT):
        shown = (shown_difficulty(task.all_texts, task.width, task.height),)
        if shown == last:
            return
        last = shown


def set_difficulty(task, wanted: str) -> None:
    """Select the difficulty the settings ask for on Team Formation.

    Args:
        task: The running task, on Team Formation.
        wanted: The Training Difficulty setting, `HIGHEST` or a number from 1 to 10.

    Raises:
        JobFailed: If the number cannot be selected, such as one the account has not unlocked.
    """
    settle_strip(task)
    last = None
    for _ in range(MAX_STEPS):
        shown = shown_difficulty(task.all_texts, task.width, task.height)
        if wanted == HIGHEST:
            higher = [box for box in task.all_texts if box.name.strip().isdigit() and in_region(box, (RIGHT_OF, *STRIP[1:]), task.width, task.height)]
            # A higher number that a tap does not select is locked.
            if not higher or shown == last:
                return
            tap_box(task, max(higher, key=lambda box: box.x))
        else:
            if shown is None:
                raise JobFailed("the difficulty did not read")
            if shown == int(wanted):
                return
            steps = max(-MAX_REACH, min(MAX_REACH, int(wanted) - shown))
            tap(task, (SELECTED_X + steps * STEP, STRIP_Y))
        last = shown
        look(task)
    raise JobFailed(f"could not select difficulty {wanted}")


def set_efficiency(task, size: int) -> None:
    """Step Combat Efficiency to the runs the next fight takes.

    Args:
        task: The running task, on Team Formation of a stage that has the slider.
        size: The runs wanted, from `fight_size`.

    Raises:
        JobFailed: If it will not move there.
    """
    for _ in range(MAX_STEPS):
        found = EFFICIENCY_LINE.search(lines_in(task, EFFICIENCY))
        if found is not None and int(found[1]) == size:
            return
        if found is not None:
            tap(task, MINUS if int(found[1]) > size else PLUS)
        look(task)
    raise JobFailed(f"Combat Efficiency would not move to {size}")


def keep_auto(task) -> None:
    """Turn the fight's Auto and Fast-Forward back on wherever the bar shows them off.

    Args:
        task: The running task, in a fight.
    """
    frame = frame_of(task)
    point = auto_off(frame) or button_off(frame, BATTLE_AUTO_IMAGE, AUTO_REGION, BATTLE_AUTO_SLOT)
    if point is not None:
        task.log_info("training Auto is off, turning it on")
        tap(task, point)
    handle_fast_forward(task)


def fight(task) -> None:
    """See one fight through to its result and back to Team Formation.

    Args:
        task: The running task, which has just pressed Enter. A warning that the team is under-levelled is ticked away and entered.

    Raises:
        JobFailed: If the fight is lost or runs past `FIGHT_LIMIT`.
    """
    unrewarded, ticked = 0, False
    for _ in looks(task, FIGHT_LIMIT):
        if text_in_region(task, PREP_TITLE, PREP_HEAD) is not None:
            # A second tap would untick the box, so it is ticked once even if Enter has to be pressed again.
            if not ticked:
                tap(task, PREP_TICK)
                ticked = True
            tap(task, PREP_ENTER)
            continue
        confirm = text_in_region(task, "Confirm", RESULT_BAR)
        if confirm is not None and text_in_region(task, "Reward", REWARD) is not None:
            tap_box(task, confirm)
            wait_text(task, (TEAM_TITLE,), TITLE, 15)
            return
        unrewarded = unrewarded + 1 if confirm is not None else 0
        if unrewarded >= LOSS_LOOKS:
            raise JobFailed("the fight was lost")
        keep_auto(task)
    raise JobFailed("the fight never ended")


def aether_held(task) -> int:
    """Read the Aether held off the counter at the top right.

    Args:
        task: The running task.

    Returns:
        The Aether held, which can be over the cap.

    Raises:
        JobFailed: If the counter does not read.
    """
    for _ in looks(task, READ_LIMIT):
        count = count_of(lines_in(task, AETHER))
        if count is not None:
            return count.left
    raise JobFailed("the Aether did not read")


def run_slot(task, stage: Stage, runs: int) -> int:
    """Open a stage and fight it until its runs are done or the Aether is gone, buying the refills the settings allow.

    Args:
        task: The running task.
        stage: The stage picked in the slot.
        runs: The slot's run count, 0 for as many as the Aether pays for.

    Returns:
        How many runs were done.

    Raises:
        StageMissing: If the stage is not in its list.
        JobFailed: If any step fails, a fight included.
    """
    open_stage(task, stage)
    set_difficulty(task, task.config.get(DIFFICULTY, HIGHEST))
    done, before = 0, None
    while not runs or done < runs:
        aether = aether_held(task)
        if before is not None and aether >= before:
            raise JobFailed("the last fight spent no Aether")
        shown = EFFICIENCY_LINE.search(lines_in(task, EFFICIENCY))
        has_slider = shown is not None
        # The handle covers the cap printed beside + when it sits at the top, and then the efficiency shown is the cap.
        cap = (number_in(task, EFFICIENCY_CAP) or int(shown[1])) if has_slider else 1
        size = fight_size(aether, stage.cost, cap, runs - done if runs else None)
        if not size:
            if not buy_one(task, task.config.get(REFILLS, 0), stage.cost):
                break
            # The dialog opens from home, so the stage is opened again, and the refill's Aether is not a fight that spent none.
            open_stage(task, stage)
            set_difficulty(task, task.config.get(DIFFICULTY, HIGHEST))
            before = None
            continue
        if has_slider:
            set_efficiency(task, size)
        planned = size * stage.cost
        if not any(number_in(task, PRICE) == planned for _ in looks(task, READ_LIMIT)):
            raise JobFailed(f"Enter asks for {number_in(task, PRICE)} Aether, not {planned}")
        logger.info(f"entering {stage.label} for {size} run(s), {planned} of {aether} Aether")
        tap(task, ENTER)
        fight(task)
        done, before = done + size, aether
    return done


def run(task) -> str:
    """Fight each picked stage in slot order.

    Args:
        task: The running task.

    Returns:
        The runs done and Aether spent, and any stage that was not found.

    Raises:
        JobFailed: If a fight or a screen fails, or no picked stage could be found.
    """
    picked = [(STAGES[task.config[stage]], task.config.get(runs, 0)) for stage, runs in SLOTS if task.config.get(stage, OFF) in STAGES]
    if not picked:
        return NOTHING_PICKED
    runs = spent = 0
    missing = []
    for stage, wanted in picked:
        try:
            done = run_slot(task, stage, wanted)
        except StageMissing:
            missing.append(stage.label)
            continue
        runs, spent = runs + done, spent + done * stage.cost
    if len(missing) == len(picked):
        raise JobFailed(f"not found: {', '.join(missing)}")
    summary = f"{runs} run{'' if runs == 1 else 's'}, {spent} Aether"
    return f"{summary}. Not found: {', '.join(missing)}" if missing else summary
