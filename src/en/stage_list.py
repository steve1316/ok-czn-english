"""Show Daily's Combat Training stages as one editable list, a line for each stage and its runs.

ok-script has a row for one value at a time, so a list of stage and run count pairs needs a row of its own. It is built from the kit's
drop-down and number box, with a button to add a line and one on each line to remove it. A line that an earlier one leaves no Aether for says so.
"""

from typing import Callable
from typing import Optional

from PySide6.QtCore import QSignalBlocker
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QGridLayout
from PySide6.QtWidgets import QStyledItemDelegate
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget

from ok import Logger
from ok import og
from ok.ui.qt.kit.buttons import Button
from ok.ui.qt.kit.inputs import ComboBox
from ok.ui.qt.kit.inputs import NumberBox
from ok.ui.qt.kit.labels import Label
from ok.ui.qt.kit.theme import theme
from ok.ui.qt.tasks.config_editors import ConfigEditor

from src.en.framework import import_ui
from src.en.overrides import TRAINING_STAGES
from src.en.row_hints import show_warning
from src.en.row_hints import text_column
from src.en.row_hints import warning_label
from src.en.training import AREAS
from src.en.training import STAGES

logger = Logger.get_logger(__name__)

# What the row says. A run count of 0 is shown as `UNTIL_EMPTY`.
ADD, PICK, UNTIL_EMPTY = "Add stage", "Pick a stage", "Until empty"
STAGE_HEADING, RUNS_HEADING = "Stage", "Runs"
WONT_START = "Will not start. Stage {} uses all the Aether first."
LEFTOVERS = "Only gets the Aether Stage {} leaves over."
# The most runs a line can ask for.
MOST_RUNS = 9999
# Pixel widths of a line's number, run count and remove button, the gap between them, and the gap between lines.
NUMBER_WIDTH, RUNS_WIDTH, REMOVE_WIDTH, GAP, LINE_GAP = 14, 160, 28, 9, 8

_applied = False


def warning_for(lines: list, index: int) -> str:
    """Say when a line gets little or no Aether because an earlier one runs until it is gone.

    Args:
        lines: The setting's value, `[stage label, runs]` pairs in the order they are fought.
        index: The line to check.

    Returns:
        The words to show under the line, or "" when nothing is in its way.
    """
    stage = STAGES.get(lines[index][0])
    if stage is None:
        return ""
    draining = [number for number, (label, runs) in enumerate(lines[:index], 1) if label in STAGES and not runs]
    # A 60 Aether stage stops with up to 59 left, which still pays for a 20 Aether one.
    full = [number for number in draining if STAGES[lines[number - 1][0]].cost <= stage.cost]
    if full:
        return og.app.tr(WONT_START).format(full[0])
    return og.app.tr(LEFTOVERS).format(draining[0]) if draining else ""


class StageNames(import_ui("kit.inputs", "_ComboItemDelegate") or QStyledItemDelegate):
    """Draw the open list's stages without the area their heading already names. The closed box keeps the full label."""

    def displayText(self, value, locale):
        return str(value).partition(": ")[2] or str(value)

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled:
            # The stylesheet gives headings and stages one colour.
            for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText):
                option.palette.setColor(role, QColor(theme.tokens()["text_disabled"]))


def stage_box() -> ComboBox:
    """Build a drop-down of every stage, under a heading for each area.

    Returns:
        The drop-down, whose stage items carry their `STAGES` label as data. Headings carry none and cannot be picked.
    """
    box = ComboBox()
    box.setPlaceholderText(og.app.tr(PICK))
    for area in AREAS:
        box.addItem(og.app.tr(area))
        box.model().item(box.count() - 1).setFlags(Qt.ItemFlag.NoItemFlags)
        for stage in STAGES.values():
            if stage.area == area:
                box.addItem(og.app.tr(stage.label), stage.label)
    box.view().setItemDelegate(StageNames(box.view()))
    return box


class StageLine(QWidget):
    """One stage, its run count and its remove button, with room for a warning below."""

    def __init__(self, index: int, on_edit: Callable[[int, list], None], on_remove: Callable[[int], None], parent: QWidget):
        """Build the line.

        Args:
            index: The line's place in the setting. It is shown counted from 1.
            on_edit: Called with the line's index and its new `[stage label, runs]` pair.
            on_remove: Called with the line's index.
            parent: The row the line belongs to.
        """
        super().__init__(parent)
        self.index = index
        self.on_edit = on_edit
        self.number_label = Label(str(index + 1), "secondary", self)
        self.number_label.setFixedWidth(NUMBER_WIDTH)
        self.stage_box = stage_box()
        self.runs_box = NumberBox(0, 0, MOST_RUNS)
        self.runs_box.setFixedWidth(RUNS_WIDTH)
        self.runs_box.spin_box.setSpecialValueText(og.app.tr(UNTIL_EMPTY))
        # Hidden until a stage is picked, without the drop-down growing into its place.
        policy = self.runs_box.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.runs_box.setSizePolicy(policy)
        self.remove_button = Button(icon="trash", variant="subtle")
        self.remove_button.setFixedWidth(REMOVE_WIDTH)
        self.remove_button.setToolTip(og.app.tr("Remove"))
        self.warning = warning_label(self)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(GAP)
        layout.setVerticalSpacing(3)
        layout.setColumnStretch(1, 1)
        for column, widget in enumerate((self.number_label, self.stage_box, self.runs_box, self.remove_button)):
            layout.addWidget(widget, 0, column)
        layout.addWidget(self.warning, 1, 1, 1, 3)
        self.stage_box.currentIndexChanged.connect(self.edited)
        self.runs_box.valueChanged.connect(self.edited)
        self.remove_button.clicked.connect(lambda: on_remove(self.index))

    def edited(self, *_) -> None:
        """Pass on what the line now holds."""
        self.on_edit(self.index, [self.stage_box.currentData() or "", self.runs_box.value()])

    def show_line(self, lines: list) -> None:
        """Draw the line from the setting.

        Args:
            lines: The setting's whole value, which also decides the warning.
        """
        label, runs = lines[self.index]
        with QSignalBlocker(self.stage_box), QSignalBlocker(self.runs_box):
            self.stage_box.setCurrentIndex(self.stage_box.findData(label) if label else -1)
            self.runs_box.setValue(runs)
        self.runs_box.setVisible(label in STAGES)
        show_warning(self.warning, warning_for(lines, self.index))


class StageListEditor(ConfigEditor):
    """The settings row for `TRAINING_STAGES`, saved as `[stage label, runs]` pairs."""

    def __init__(self, config_desc: dict, config, key: str):
        """Build the row and a line for each saved stage.

        Args:
            config_desc: The mode's descriptions by config key.
            config: The mode's saved `Config`.
            key: The setting's config key.
        """
        super().__init__(config_desc, config, key)
        # The row has no control on the right, so its text column takes the whole width.
        self.layout().setSpacing(0)
        self.lines = []
        self.headings = QWidget(self)
        headings = QGridLayout(self.headings)
        # A grid leaves no gap beside an empty column, so the number and the button are margins here.
        headings.setContentsMargins(NUMBER_WIDTH + GAP, 4, GAP + REMOVE_WIDTH, 0)
        headings.setHorizontalSpacing(GAP)
        headings.setColumnStretch(0, 1)
        headings.setColumnMinimumWidth(1, RUNS_WIDTH)
        headings.addWidget(Label(og.app.tr(STAGE_HEADING), "secondary", self.headings), 0, 0)
        self.runs_heading = Label(og.app.tr(RUNS_HEADING), "secondary", self.headings)
        headings.addWidget(self.runs_heading, 0, 1)
        self.add_button = Button(og.app.tr(ADD), "plus")
        self.add_button.clicked.connect(self.add_line)
        self.line_box = QVBoxLayout()
        self.line_box.setSpacing(LINE_GAP)
        footer = QGridLayout()
        footer.setContentsMargins(NUMBER_WIDTH + GAP, LINE_GAP, 0, 0)
        footer.addWidget(self.add_button, 0, 0, Qt.AlignmentFlag.AlignLeft)
        column = text_column(self)
        column.addWidget(self.headings)
        column.addLayout(self.line_box)
        column.addLayout(footer)
        self.update_value()

    def saved(self) -> list:
        """Copy the saved lines, since `Config` only saves a value that differs from the one it holds.

        Returns:
            A new list of `[stage label, runs]` pairs.
        """
        return [list(line) for line in self.config.get(self.key) or []]

    def save(self, lines: list) -> None:
        """Save the lines and redraw them.

        Args:
            lines: The new `[stage label, runs]` pairs.
        """
        self.update_config(lines)
        self.update_value()

    def add_line(self) -> None:
        """Add a line with no stage picked yet, which a run skips."""
        self.save([*self.saved(), ["", 0]])

    def edit_line(self, index: int, line: list) -> None:
        """Save a change to one line.

        Args:
            index: The line changed.
            line: Its new `[stage label, runs]` pair.
        """
        lines = self.saved()
        lines[index] = line
        self.save(lines)

    def remove_line(self, index: int) -> None:
        """Take one line out of the list.

        Args:
            index: The line to remove.
        """
        lines = self.saved()
        del lines[index]
        self.save(lines)

    def update_value(self) -> None:
        """Redraw every line from the setting, reusing the ones already built."""
        saved = self.saved()
        while len(self.lines) < len(saved):
            line = StageLine(len(self.lines), self.edit_line, self.remove_line, self)
            self.lines.append(line)
            self.line_box.addWidget(line)
        while len(self.lines) > len(saved):
            line = self.lines.pop()
            self.line_box.removeWidget(line)
            line.hide()
            line.deleteLater()
        for line in self.lines:
            line.show_line(saved)
        self.headings.setVisible(bool(saved))
        self.runs_heading.setVisible(any(label in STAGES for label, _ in saved))


def apply() -> None:
    """Have the settings form build the stage list's row, which ok-script has no editor for."""
    global _applied
    if _applied:
        return
    form = import_ui("tasks.config_form", "ConfigForm")
    if form is None:
        return
    original = form._create_config_widget

    def patched(self, key: str, value) -> Optional[QWidget]:
        if key == TRAINING_STAGES:
            return StageListEditor(self.config_description, self.config, key)
        return original(self, key, value)

    form._create_config_widget = patched
    _applied = True
    logger.info("Combat Training stages shown as one list")
