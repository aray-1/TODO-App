"""The TODO and project dialogs."""
from PySide6.QtCore import QDate

from src.dialogs.project_dialog import ProjectDialog
from src.dialogs.todo_dialog import TodoDialog
from src.model.store import Todo


def test_title_is_required(qtbot, store):
    p = store.add_project("Alpha")
    dialog = TodoDialog(store, p.id)
    qtbot.addWidget(dialog)
    dialog.accept()
    assert dialog.error.text() == "Please enter a title."
    assert store.todos == []


def test_new_todo_defaults_to_no_urgency_or_deadline(qtbot, store):
    p = store.add_project("Alpha")
    dialog = TodoDialog(store, p.id)
    qtbot.addWidget(dialog)
    dialog.title.setText("  Write docs ")
    dialog.accept()
    t = store.todos[0]
    assert (t.project_id, t.title, t.urgency, t.deadline, t.module) == (p.id, "Write docs", None, None, "")


def test_edit_round_trip(qtbot, store):
    a, b = store.add_project("Alpha"), store.add_project("Beta")
    store.add_todo(Todo(a.id, "other", module="parser"))
    t = store.add_todo(Todo(a.id, "Fix ADC", urgency="high", deadline="2026-12-01"))
    dialog = TodoDialog(store, todo=t)
    qtbot.addWidget(dialog)
    assert dialog.urgency() == "high"
    assert dialog.has_deadline.isChecked()
    assert dialog.deadline.date() == QDate(2026, 12, 1)
    assert dialog._completer.model().stringList() == ["parser"]
    dialog.urgency_buttons[None].setChecked(True)
    dialog.has_deadline.setChecked(False)
    dialog.module.setText("adc")
    dialog.project.setCurrentIndex(dialog.project.findData(b.id))
    dialog.accept()
    t = store.todo(t.id)
    assert (t.project_id, t.urgency, t.deadline, t.module) == (b.id, None, None, "adc")


def test_quick_deadline(qtbot, store):
    p = store.add_project("Alpha")
    dialog = TodoDialog(store, p.id)
    qtbot.addWidget(dialog)
    assert not dialog.has_deadline.isChecked()
    dialog.set_deadline_in(1)
    assert dialog.values()["deadline"] == QDate.currentDate().addDays(1).toString("yyyy-MM-dd")


def test_project_dialog_validation(qtbot):
    dialog = ProjectDialog(existing=["Alpha"])
    qtbot.addWidget(dialog)
    dialog.accept()
    assert dialog.error.text() == "Please enter a name."
    dialog.edit.setText("alpha")
    dialog.accept()
    assert "already exists" in dialog.error.text()
    rename = ProjectDialog("Alpha", ["Alpha"])
    qtbot.addWidget(rename)
    rename.accept()                                   # keeping its own name is fine
    assert rename.result() == ProjectDialog.Accepted


def test_checklist_editor_in_dialog(qtbot, store):
    from PySide6.QtCore import Qt
    from src.model.store import ChecklistItem
    p = store.add_project("Alpha")
    dialog = TodoDialog(store, p.id)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.title.setText("Release")
    editor = dialog.checklist
    editor.add_field.setFocus()
    qtbot.keyClicks(editor.add_field, "Tag")
    qtbot.keyClick(editor.add_field, Qt.Key_Return)       # adds a step, does not save
    assert dialog.isVisible() and store.todos == []
    assert [r.text.text() for r in editor.rows] == ["Tag"]
    editor.add_step("Build")
    editor.add_step("   ")                                # blank: ignored
    editor.rows[1].done.setChecked(True)
    editor.rows[0].remove_button.click()
    qtbot.keyClicks(editor.add_field, "Publish")          # typed but not entered: still kept
    dialog.accept()
    assert store.todos[0].checklist == [ChecklistItem("Build", True), ChecklistItem("Publish")]

    edit = TodoDialog(store, todo=store.todos[0])
    qtbot.addWidget(edit)
    assert [r.item() for r in edit.checklist.rows] == store.todos[0].checklist


def test_view_shows_everything_and_ticks_steps(qtbot, store):
    from conftest import TODAY
    from src.dialogs.todo_view import TodoView
    from src.model.store import ChecklistItem
    p = store.add_project("Alpha")
    notes = "First line\nSecond line\n" + "long " * 200
    t = store.add_todo(Todo(p.id, "Release <v2>", notes=notes, module="build",
                            checklist=[ChecklistItem("Tag"), ChecklistItem("Build")]))
    view = TodoView(store, t.id, TODAY)
    qtbot.addWidget(view)
    view.show()
    assert view.notes.text() == notes.strip()            # in full, not cut
    assert "&lt;v2&gt;" in view.title.text()
    assert [c.kind for c in view.chips] == ["checklist", "module", "project"]
    assert view.progress.text() == "CHECKLIST · 0 OF 2 DONE"
    view.steps[1].box.click()
    assert store.todo(t.id).checklist[1].done
    assert view.progress.text() == "CHECKLIST · 1 OF 2 DONE"
    assert view.chips[0].text == "1/2"
    view.done_button.click()
    qtbot.waitUntil(lambda: view.done_button.text() == "Mark as not done")
    assert store.todo(t.id).done
    store.delete_todo(t.id)
    qtbot.waitUntil(lambda: not view.isVisible())
