"""The checklist part of the TODO dialog: one row per step (a tick box, the text
and a remove button) and a field below them that adds a step on Enter."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLineEdit, QScrollArea,
                               QToolButton, QVBoxLayout, QWidget)

from data.icons import icon
from data.theme import theme_manager
from src.model.store import ChecklistItem

MAX_LIST_HEIGHT = 190     # past this the steps scroll


class StepEdit(QLineEdit):
    """A line edit that keeps Enter to itself (``submitted``) instead of letting it
    press the dialog's default button. Ctrl+Enter still saves the dialog."""
    submitted = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers() & Qt.ControlModifier:
            self.submitted.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class StepRow(QWidget):
    remove_requested = Signal(object)
    submitted = Signal(object)

    def __init__(self, item: ChecklistItem, parent=None):
        super().__init__(parent)
        theme = theme_manager().theme
        self.done = QCheckBox()
        self.done.setChecked(item.done)
        self.done.setToolTip("Done")
        self.done.setCursor(Qt.PointingHandCursor)
        self.text = StepEdit(item.text)
        self.text.setObjectName("StepEdit")
        self.text.setPlaceholderText("Step")
        self.text.submitted.connect(lambda: self.submitted.emit(self))
        remove = QToolButton()
        remove.setIcon(icon("close", theme.text_muted))
        remove.setIconSize(QSize(12, 12))
        remove.setToolTip("Remove step")
        remove.setCursor(Qt.PointingHandCursor)
        remove.setFocusPolicy(Qt.NoFocus)
        remove.clicked.connect(lambda: self.remove_requested.emit(self))
        self.remove_button = remove
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.done)
        layout.addWidget(self.text, 1)
        layout.addWidget(remove)

    def item(self) -> ChecklistItem:
        return ChecklistItem(self.text.text().strip(), self.done.isChecked())


class ChecklistEditor(QWidget):
    def __init__(self, items: list[ChecklistItem] = (), parent=None):
        super().__init__(parent)
        self.rows: list[StepRow] = []
        self._list = QWidget()
        self._list_layout = QVBoxLayout(self._list)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(2)
        self._list_layout.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self._list)

        self.add_field = StepEdit()
        self.add_field.setObjectName("AddStep")
        self.add_field.setPlaceholderText("Add a step and press Enter")
        self.add_field.addAction(icon("plus", theme_manager().theme.text_muted),
                                 QLineEdit.LeadingPosition)
        self.add_field.submitted.connect(self._add_from_field)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.scroll)
        layout.addWidget(self.add_field)
        for item in items:
            self._add_row(ChecklistItem(item.text, item.done))
        self._fit()

    def items(self) -> list[ChecklistItem]:
        """The steps in order, without empty ones. A step still typed in the add
        field (Enter not pressed) is included."""
        items = [row.item() for row in self.rows]
        pending = self.add_field.text().strip()
        if pending:
            items.append(ChecklistItem(pending))
        return [item for item in items if item.text]

    def add_step(self, text: str) -> None:
        if text.strip():
            self._add_row(ChecklistItem(text.strip()))
            self._fit()

    # -- internals
    def _add_row(self, item: ChecklistItem) -> StepRow:
        row = StepRow(item)
        row.remove_requested.connect(self._remove_row)
        row.submitted.connect(lambda _row: self.add_field.setFocus())
        self._list_layout.insertWidget(len(self.rows), row)
        self.rows.append(row)
        return row

    def _add_from_field(self) -> None:
        text = self.add_field.text().strip()
        if not text:
            return
        self.add_field.clear()
        self.add_step(text)
        self.scroll.ensureWidgetVisible(self.rows[-1])

    def _remove_row(self, row: StepRow) -> None:
        index = self.rows.index(row)
        self.rows.remove(row)
        row.hide()
        row.deleteLater()
        self._fit()
        if self.rows:
            self.rows[min(index, len(self.rows) - 1)].text.setFocus()
        else:
            self.add_field.setFocus()

    def _fit(self) -> None:
        """Show as many rows as fit in MAX_LIST_HEIGHT, the rest by scrolling."""
        self.scroll.setVisible(bool(self.rows))
        if self.rows:
            spacing = self._list_layout.spacing()
            height = sum(r.sizeHint().height() for r in self.rows) + spacing * (len(self.rows) - 1)
            self.scroll.setFixedHeight(min(height, MAX_LIST_HEIGHT))
