"""Exercise the actual zone editor and independent lid controls in the hidden Qt demo."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from nitrozone.models.an516_74g1 import MAP_KEY, KEYS, FACTORY_MAP


def check_zone_editor(win, choose, wait_for):
    left = Qt.MouseButton.LeftButton
    key_index = {key.legend: i for i, key in enumerate(KEYS) if not key.keypad}

    def keypos(editor, name):
        return editor.key_rects[key_index[name]].center().toPoint()

    def start():
        win.calibrate.click()
        dialog = win.zone_dialog
        assert dialog.isVisible() and dialog.step == -1 and not win.core.calibration_id
        dialog.next.click()
        wait_for(lambda: dialog.step == 0)
        assert win.core.calibration_id is dialog.session
        assert not dialog.editor.geometry().intersects(dialog.notice.geometry())
        assert not dialog.editor.geometry().intersects(dialog.strip.geometry())
        return dialog

    choose(win.hardware, "static")
    wait_for(lambda: win.view._led()["effect"] == "static")
    assert win.lid_mode.isEnabled()
    choose(win.lid_mode, "spectrum")
    wait_for(lambda: win.view._led()["lid_mode"] == "spectrum" and win.sl_lid.isVisible())
    assert not win.sl_sp.isVisible()
    first = win.keyboard_preview.colors
    wait_for(lambda: win.keyboard_preview.colors[4] != first[4])
    assert win.keyboard_preview.colors[:4] == first[:4]
    QTest.mouseClick(win.sl_lid, left, pos=QPoint(win.sl_lid.level_x(4), win.sl_lid.LABEL_Y + 7))
    wait_for(lambda: win.view._led()["lid_speed"] == 4 and win.lbl_lid.text() == "4 / 4")

    dialog = start()
    board = dialog.editor
    assert not win.core._lid_queued
    QTest.mousePress(board, left, pos=keypos(board, "R"))
    QTest.mouseMove(board, keypos(board, "T"))
    QTest.mouseRelease(board, left, pos=keypos(board, "T"))
    assert board.zone_at(keypos(board, "R")) == board.zone_at(keypos(board, "T")) == 0
    dialog.undo.click()
    assert board.mapping == FACTORY_MAP
    dialog.next.click()
    wait_for(lambda: dialog.step == 1)
    QTest.mouseClick(board, left, pos=keypos(board, "W"))
    assert board.zone_at(keypos(board, "W")) == 1
    dialog.reset.click()
    assert board.mapping == FACTORY_MAP
    dialog.undo.click()
    assert board.zone_at(keypos(board, "W")) == 1
    dialog.tabs[4].click()
    wait_for(lambda: dialog.step == 4)
    assert not board.geometry().intersects(dialog.notice.geometry())
    dialog.next.click()
    wait_for(lambda: win.zone_dialog is None and MAP_KEY in win.view.store["settings"])
    assert win.core._lid_queued
    QTest.mouseClick(win.keyboard_preview, left, pos=keypos(win.keyboard_preview, "W"))
    assert win.selected_zones == {1}
    assert win.keyboard_preview.mapping[key_index["W"]] == 1
    dialog = start()
    dialog.reset.click()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    wait_for(lambda: win.zone_dialog is None and win.core.view.calibration_id is None)
    assert win.keyboard_preview.mapping[key_index["W"]] == 1
    dialog = start()
    dialog.reset.click()
    dialog.tabs[4].click()
    wait_for(lambda: dialog.step == 4)
    dialog.next.click()
    wait_for(lambda: win.zone_dialog is None and win.keyboard_preview.mapping == FACTORY_MAP)
    assert MAP_KEY not in win.view.store["settings"]

    choose(win.hardware, "wave")
    wait_for(lambda: not win.lid_mode.isEnabled() and win.sl_sp.isEnabled())
    assert not win.sl_lid.isVisible()
    choose(win.live, "music_eq")
    wait_for(lambda: win.sl_lid.isVisible() and win.sl_fps.isEnabled() and win.sl_sens.isEnabled())
    choose(win.lid_mode, "breathe")
    wait_for(lambda: win.view._led()["lid_mode"] == "breathe")
    win.zone_tiles["logo"].click()
    win.on_color_picked("#ff0000", True)
    wait_for(lambda: win.view._led()["logo"] == "ff0000" and win.keyboard_preview.colors[4].endswith("0000"))
    assert win.view._led()["fx_mode"] == "music_eq"
    choose(win.lid_mode, "off")
    wait_for(lambda: win.keyboard_preview.colors[4] == "#000000" and not win.sl_lid.isVisible())
    assert win.sl_fps.isEnabled() and win.sl_sens.isEnabled()
    choose(win.lid_mode, "follow")
    wait_for(lambda: win.view._led()["lid_mode"] == "follow")
    choose(win.hardware, "static")
    wait_for(lambda: win.view._led()["fx_mode"] == "off" and win.view._led()["effect"] == "static")
    win.btn_sel_all.click()
