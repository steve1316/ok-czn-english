"""Add Daily, a mode that starts on the home screen and works through the day's chores once.

Upstream has no such mode: Chaos and Sortie both stop when they see the home screen. `src/config.py` registers this as a trigger task
because `src/en/shell.py` turns those into modes with a Start button. Each job is its own module with a `run(task)` that returns a
short summary or raises `JobFailed`, and a job that fails never stops the ones after it.
"""

from typing import Callable
from typing import NamedTuple

from ok import FinishedException
from ok import TaskDisabledException
from ok import TriggerTask

from src.en import cafe
from src.en import excursions
from src.en import policy
from src.en import training
from src.en.daily_screens import go_home
from src.en.daily_screens import JobFailed
from src.en.dashboard import give_up
from src.en.objectives import REWARDS
from src.en.overrides import CAFE_ORDER
from src.en.overrides import DIFFICULTY
from src.en.overrides import EXCURSIONS
from src.en.overrides import FOR_HERE
from src.en.overrides import GARDEN_CAFE
from src.en.overrides import HIGHEST
from src.en.overrides import OBJECTIVE_REWARDS
from src.en.overrides import OFF
from src.en.overrides import POLICY_OFFICE
from src.en.overrides import REFILLS
from src.en.overrides import SLOTS
from src.en.overrides import TO_GO
from src.en.overrides import TRAINING
from src.en.refills import PRICES

# The difficulties Combat Training offers, by the number the game shows.
DIFFICULTIES = [str(level) for level in range(1, 11)]


class Job(NamedTuple):
    """One chore Daily can do."""

    # The switch that turns it on, which is also the Info row its summary goes to.
    key: str
    # Does the whole job for the task it is given and returns a short summary, such as "8 approved". Raises `JobFailed` when it cannot.
    run: Callable[[TriggerTask], str]


# Every chore, in the order a run does them.
JOBS: list[Job] = [
    Job(GARDEN_CAFE, cafe.run),
    Job(POLICY_OFFICE, policy.run),
    Job(EXCURSIONS, excursions.run),
    # After the Ark City jobs, so the cafe's Aether is spent too.
    Job(TRAINING, training.run),
]


class DailyMode(TriggerTask):
    """Work through the switched-on jobs once, then stop."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.name = "Daily"
        self.description = ("Does the day's chores from the home screen: the Garden Cafe, the Policy Office, excursions and Combat Training."
                            " Spends Crystals only on the Aether Refills you set.")
        self.trigger_interval = 1
        # The current OCR pass, which the `src/en/screen.py` helpers read.
        self.all_texts = []
        self.default_config.update({GARDEN_CAFE: True, CAFE_ORDER: FOR_HERE, POLICY_OFFICE: True, OBJECTIVE_REWARDS: list(REWARDS), EXCURSIONS: True})
        self.config_type[CAFE_ORDER] = {"type": "drop_down", "options": [FOR_HERE, TO_GO]}
        self.config_type[OBJECTIVE_REWARDS] = {"type": "drop_down", "options_available": list(REWARDS)}
        self.default_config[TRAINING] = True
        for stage, runs in SLOTS:
            self.default_config.update({stage: OFF, runs: 0})
            self.config_type[stage] = {"type": "drop_down", "options": [OFF, *training.STAGES]}
            self.config_type[runs] = {"min": 0}
        self.default_config.update({DIFFICULTY: HIGHEST, REFILLS: 0})
        self.config_type[DIFFICULTY] = {"type": "drop_down", "options": [HIGHEST, *DIFFICULTIES]}
        self.config_type[REFILLS] = {"min": 0, "max": len(PRICES)}

    def run(self) -> None:
        """Run each job that is switched on, go back home, then end the run. It fails only when no job could finish."""
        chosen = [job for job in JOBS if self.config.get(job.key)]
        failures = []
        for job in chosen:
            try:
                summary = job.run(self)
            except (TaskDisabledException, FinishedException):
                raise
            except JobFailed as reason:
                failures.append(f"{job.key}: {reason}")
                summary = f"Failed: {reason}"
            except Exception as error:
                self.log_error(f"{job.key} stopped on an unexpected error", error)
                failures.append(f"{job.key}: {error}")
                summary = f"Failed: {error}"
            self.info_set(job.key, summary)
        if chosen:
            # A job can end deep in a menu, such as Excursions on its last portrait. Not getting home does not undo the jobs that finished.
            try:
                go_home(self)
            except JobFailed as reason:
                self.log_info(f"Daily ended away from home: {reason}")
        if not chosen:
            give_up(self, "No Daily job is switched on.")
        elif len(failures) == len(chosen):
            give_up(self, f"No Daily job could finish. {failures[0]}")
        else:
            self.disable()
