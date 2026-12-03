"""A TODO opened from its card: everything shown in full and read-only (title,
chips, notes, checklist), with the checklist's steps ticked off right here.
Edit, Mark as done and Delete are in the footer."""
import html
from datetime import date

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from data.theme import theme_manager
from src.board.todo_card import project_chip, todo_chips
from src.dialogs.todo_dialog import TodoDialog, confirm_delete_todo
from src.model.store import ChecklistItem, Store, Todo

WIDTH = 620
MAX_SCREEN_SHARE = 0.8    # the dialog grows with its content up to this much of the screen


def _repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class StepView(QWidget):
    """One checklist step: a tick box and its wrapped text. Clicking anywhere on
    the row ticks it."""

    def __init__(self, item: ChecklistItem, on_toggle, parent=None):
        super().__init__(parent)
        self.setObjectName("StepView")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setCursor(Qt.PointingHandCursor)
        self._on_toggle = on_toggle
        self.box = QCheckBox()
        self.box.setCursor(Qt.PointingHandCursor)
        self.box.clicked.connect(lambda _=False: self._on_toggle(self))
        self.label = QLabel()
        self.label.setObjectName("StepText")
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.text = item.text
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(8)
        layout.addWidget(self.box, 0, Qt.AlignTop)
        layout.addWidget(self.label, 1)
        self.set_done(item.done)

    def set_done(self, done: bool) -> None:
        self.box.setChecked(done)
        escaped = html.escape(self.text)
        self.label.setText(f"<s>{escaped}</s>" if done else escaped)
        self.label.setProperty("done", done)
        _repolish(self.label)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self._on_toggle(self)


class TodoView(QDialog):
    def __init__(self, store: Store, todo_id: str, today: date | None = None, parent=None):
        super().__init__(parent)
        self.store = store
        self.todo_id = todo_id
        self.today = today
        self._quiet = False                 # set while this dialog itself changes the store
        self.setWindowTitle("TODO")
        self.setMinimumWidth(460)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.delete_button = QPushButton("Delete")
        self.delete_button.setObjectName("DangerButton")
        self.delete_button.clicked.connect(self._delete)
        self.done_button = QPushButton()
        self.done_button.clicked.connect(lambda: self.store.toggle_done(self.todo_id))
        self.edit_button = QPushButton("Edit")
        self.edit_button.setObjectName("PrimaryButton")
        self.edit_button.setToolTip("Edit (Ctrl+E)")
        self.edit_button.setShortcut("Ctrl+E")
        self.edit_button.clicked.connect(self._edit)
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.accept)
        self.close_button.setDefault(True)
        for button in (self.delete_button, self.done_button, self.edit_button, self.close_button):
            button.setCursor(Qt.PointingHandCursor)
        footer = QHBoxLayout()
        footer.setContentsMargins(20, 12, 20, 16)
        footer.setSpacing(8)
        footer.addWidget(self.delete_button)
        footer.addStretch(1)
        footer.addWidget(self.done_button)
        footer.addWidget(self.edit_button)
        footer.addWidget(self.close_button)
        line = QFrame()
        line.setObjectName("Separator")
        line.setFixedHeight(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(line)
        layout.addLayout(footer)

        store.todos_changed.connect(self._store_changed)
        self._build()
        self._size_to_content()
        self.close_button.setFocus()

    @property
    def todo(self) -> Todo | None:
        return self.store.todo(self.todo_id)

    # -- content
    def _build(self) -> None:
        todo = self.todo
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(24, 20, 24, 18)
        body.setSpacing(0)

        self.title = QLabel(f"<s>{html.escape(todo.title)}</s>" if todo.done
                            else html.escape(todo.title))
        self.title.setObjectName("ViewTitle")
        self.title.setTextFormat(Qt.RichText)
        self.title.setProperty("done", todo.done)
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        body.addWidget(self.title)

        self.chip_row = QHBoxLayout()
        self.chip_row.setSpacing(6)
        self._fill_chips()
        body.addSpacing(10)
        body.addLayout(self.chip_row)

        body.addSpacing(18)
        body.addWidget(self._section("NOTES"))
        body.addSpacing(6)
        if todo.notes.strip():
            self.notes = QLabel(todo.notes.strip())
            self.notes.setObjectName("ViewNotes")
            self.notes.setTextFormat(Qt.PlainText)
            self.notes.setWordWrap(True)
            self.notes.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            self.notes.setCursor(Qt.IBeamCursor)
        else:
            self.notes = QLabel("No notes.")
            self.notes.setObjectName("ViewEmpty")
        self.notes.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        body.addWidget(self.notes)

        self.steps: list[StepView] = []
        self.progress = None
        if todo.checklist:
            body.addSpacing(18)
            self.progress = self._section("")
            body.addWidget(self.progress)
            body.addSpacing(4)
            for item in todo.checklist:
                step = StepView(item, self._toggle_step)
                body.addWidget(step)
                self.steps.append(step)
            self._update_progress()

        body.addSpacing(18)
        body.addStretch(1)
        meta = QLabel(self._meta_text(todo))
        meta.setObjectName("ViewMeta")
        body.addWidget(meta)

        self.scroll.setWidget(content)
        self.done_button.setText("Mark as not done" if todo.done else "Mark as done")

    def _fill_chips(self) -> None:
        while self.chip_row.count():
            item = self.chip_row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        todo = self.todo
        theme = theme_manager().theme
        chips = todo_chips(todo, theme, self.today)
        project = self.store.project(todo.project_id)
        if project is not None:
            chips.append(project_chip(project.name, theme))
        self.chips = chips
        for chip in chips:
            self.chip_row.addWidget(chip)
        self.chip_row.addStretch(1)

    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("SectionLabel")
        return label

    def _update_progress(self) -> None:
        ticked, total = self.todo.checklist_progress()
        self.progress.setText(f"CHECKLIST · {ticked} OF {total} DONE")

    @staticmethod
    def _meta_text(todo: Todo) -> str:
        created = date.fromisoformat(todo.created[:10])
        return f"Created {created.day} {created:%b %Y}"

    def _size_to_content(self) -> None:
        """As tall as the content (within the screen), so short TODOs get a small
        dialog and long notes scroll."""
        content = self.scroll.widget()
        width = WIDTH
        inner = width - self.scroll.verticalScrollBar().sizeHint().width()
        height = content.layout().totalHeightForWidth(inner)
        footer = self.layout().itemAt(2).layout().totalSizeHint().height() + 1
        screen = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
        self.resize(width, min(height + footer, int(screen.height() * MAX_SCREEN_SHARE)))

    # -- actions
    def _toggle_step(self, step: StepView) -> None:
        index = self.steps.index(step)
        self._quiet = True
        try:
            self.store.toggle_checklist_item(self.todo_id, index)
        finally:
            self._quiet = False
        step.set_done(self.todo.checklist[index].done)
        self._update_progress()
        self._fill_chips()

    def _edit(self) -> None:
        if self.todo is not None:
            TodoDialog(self.store, todo=self.todo, parent=self).exec()

    def _delete(self) -> None:
        confirm_delete_todo(self, self.store, self.todo_id)   # closes via _store_changed

    def _store_changed(self) -> None:
        if self._quiet or not self.isVisible():
            return
        # deferred: the change may come from a widget of this dialog that _build replaces
        QTimer.singleShot(0, self._sync)

    def _sync(self) -> None:
        if self.todo is None:
            self.reject()                   # deleted
            return
        value = self.scroll.verticalScrollBar().value()
        self._build()
        QTimer.singleShot(0, lambda: self.scroll.verticalScrollBar().setValue(value))
