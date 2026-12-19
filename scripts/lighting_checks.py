"""Integration checks for the real Qt keyboard preview in the isolated demo."""

from unittest.mock import patch

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtTest import QTest

from nitrozone.ui.components.keymap import KEYS, MAIN_WIDTH, MODEL, ROW_Y


def check_model_layout():
    """Guard the AN516-74G1 layout against generic desktop replacements."""
    rows = [[k for k in KEYS if k.y == y] for y in ROW_Y]
    assert MODEL == "AN516-74G1" and len(KEYS) == 102
    assert [len(row) for row in rows] == [20, 18, 18, 16, 17, 13]
    assert [k.legend for k in rows[0]] == [
        "Esc",
        *(f"F{i}" for i in range(1, 13)),
        "PrtSc",
        "Ins",
        "Del",
        "Home",
        "End",
        "PgUp",
        "PgDn",
    ]
    assert [k.legend for k in rows[5]] == [
        "Ctrl",
        "Fn",
        "Win",
        "Alt",
        "Space",
        "Alt Gr",
        "Copilot",
        "Ctrl",
        "←",
        "↓",
        "→",
        "0",
        ".",
    ]
    assert [k.legend for k in KEYS if k.clear] == list("WASD")
    assert [k.symbol for k in rows[1] if k.symbol and k.keypad] == ["Light cycle", "Light power", "Light down"]
    assert [k.legend for k in rows[4][-6:]] == ["Shift", "↑", "1", "2", "3", "Enter"]
    assert rows[4][-5].x == rows[5][-4].x  # Up sits directly over down.
    assert rows[4][-4].x == rows[5][-3].x  # The right arrow sits below 1.
    assert [(k.legend, k.keypad) for k in KEYS if k.height == 2] == [("+", True), ("Enter", True)]
    for row in rows:
        assert sum(key.width for key in row if not key.keypad) == MAIN_WIDTH


def check_slider_layout(win):
    for slider in (win.sl_br, win.sl_sp, win.sl_fps, win.sl_sens):
        assert slider.height() >= slider.LABEL_Y + slider.LABEL_HEIGHT
        assert slider.parentWidget().rect().contains(slider.geometry())
        boxes = slider.label_boxes()
        assert slider.minimum() in boxes and slider.maximum() in boxes
        for step, box in boxes.items():
            assert QRectF(slider.rect()).contains(box), (step, box, slider.size())
            assert box.center().x() == slider.level_x(step)
            assert all(not box.intersects(other) for v, other in boxes.items() if v != step)
        assert (
            len({slider.level_x(n) for n in range(slider.minimum(), slider.maximum() + 1)})
            == slider.maximum() - slider.minimum() + 1
        )


def check_keyboard_layout(win):
    preview = win.keyboard_preview
    check_slider_layout(win)
    assert MODEL in preview.accessibleName()
    assert preview.lid.width() == preview.lid.height()
    assert not preview.board.intersects(preview.lid)
    assert preview.lid.right() <= preview.width()
    assert preview.lid.center().y() == preview.board.center().y()
    assert preview.zone_at(preview.lid.center()) == "logo"
    assert {key.zone for key in KEYS} == {0, 1, 2, 3}
    for idx, (key, rect) in enumerate(zip(KEYS, preview.key_rects, strict=True)):
        inside = rect.adjusted(0.01, 0.01, -0.01, -0.01)
        assert all(not inside.intersects(prev) for prev in preview.key_rects[:idx]), key
        assert preview.key_at(rect.center()) == key
        if key.height == 2:
            for part in (0.25, 0.75):
                point = rect.center()
                point.setY(rect.top() + part * rect.height())
                assert preview.key_at(point) == key
        assert preview.board.contains(rect), (key, rect)
        assert preview.zone_at(rect.center()) == key.zone, key
    for key, selector in win.zone_tiles.items():
        assert selector.isVisible() and preview.rect().contains(selector.geometry()), key
        assert selector.isChecked() == (key in win.selected_zones), key


def check_keyboard_input(win, wait_for):
    preview = win.keyboard_preview
    control = Qt.KeyboardModifier.ControlModifier
    left = Qt.MouseButton.LeftButton

    def click(legend, add=False):
        i = next(i for i, key in enumerate(KEYS) if key.legend == legend)
        QTest.mouseClick(
            preview,
            left,
            control if add else Qt.KeyboardModifier.NoModifier,
            pos=preview.key_rects[i].center().toPoint(),
        )

    check_model_layout()
    check_keyboard_layout(win)
    with patch.object(win.core, "post") as writes:
        click("W")
        assert win.selected_zones == {0}
        click("Space", True)
        assert win.selected_zones == {0, 1}
        click("P", True)
        assert win.selected_zones == {0, 1, 2}
        click("↓")
        assert win.selected_zones == {2}
        click("→")
        assert win.selected_zones == {3}
        click("Copilot")
        assert win.selected_zones == {2}
        click("Num")
        assert win.selected_zones == {3}
        QTest.mouseClick(preview, left, control, pos=preview.lid.center().toPoint())
        assert win.selected_zones == {3, "logo"}
        check_keyboard_layout(win)
        writes.assert_not_called()
    old = win.view._led()["zones"][:3]
    win.on_color_picked("#e39a4d", True)
    wait_for(lambda: win.view._led()["logo"] == "e39a4d" and win.view._led()["zones"] == [*old, "e39a4d"])
    assert preview.colors[-2:] == ("#e39a4d", "#e39a4d")
    QTest.mouseClick(preview, left, pos=preview.lid.center().toPoint())
    assert win.selected_zones == {"logo"}
    QTest.mouseClick(preview, left, control, pos=preview.lid.center().toPoint())
    assert win.selected_zones == {"logo"}
    QTest.keyClick(win.zone_tiles[1], Qt.Key.Key_Space)
    assert win.selected_zones == {1}
    win.btn_sel_all.click()
    assert win.selected_zones == {0, 1, 2, 3, "logo"}


def check_effect_sliders(win, choose, wait_for):
    def expect(*active):
        for param, widgets in win.effect_controls.items():
            for w in widgets:
                assert w.isEnabled() == (param in active), (param, active, w)
                assert bool(w.toolTip()) == (param not in active)
        assert win.sl_br.isEnabled()

    def hardware(mode):
        choose(win.hardware, mode)
        wait_for(lambda: win.view._led()["effect"] == mode and win.view._led()["fx_mode"] == "off")

    def live(mode):
        choose(win.live, mode)
        wait_for(lambda: win.view._led()["fx_mode"] == mode)

    def select(slider, value, label=False):
        if label:
            pos = slider.label_boxes()[value].center().toPoint()
        else:
            pos = QPoint(slider.level_x(value), slider.TRACK_Y)
        QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=pos)
        assert slider.value() == value

    assert win.sl_sp.marks == (1, 2, 3, 4)
    assert win.sl_fps.marks == tuple(range(4, 16))
    assert win.sl_sens.marks == tuple(range(5, 36, 5))
    assert list(win.sl_sens.labels.values()) == ["0.5", "1", "1.5", "2", "2.5", "3", "3.5"]
    choose(win.preset, "Nitro Wave")
    wait_for(lambda: win.view.store["active_rgb_preset"] == "Nitro Wave")
    assert win.keyboard_preview.colors == ("#0ef6a1", "#159bff", "#ffbaaa", "#ff4cd7", "#00d4ff")
    assert win.view._led()["effect"] == "wave" and win.sl_sp.value() == 2
    expect("speed")
    hardware("static")
    expect()
    with patch.object(win.core, "post") as writes:
        for key, (_, slider, _) in win.effect_controls.items():
            previous = slider.value()
            QTest.mouseClick(
                slider, Qt.MouseButton.LeftButton, pos=QPoint(slider.level_x(slider.maximum()), slider.TRACK_Y)
            )
            assert slider.value() == previous
            win._on_slider(key, 1)
        writes.assert_not_called()
    hardware("breathing")
    expect("speed")
    select(win.sl_sp, 4, label=True)
    wait_for(lambda: win.view._led()["speed"] == 4)
    select(win.sl_sp, 2)
    wait_for(lambda: win.view._led()["speed"] == 2)
    live("music_wave")
    expect("fx_fps", "sens")
    select(win.sl_sens, 35, label=True)
    wait_for(lambda: win.view._led()["sens"] == 3.5)
    select(win.sl_sens, 20)
    wait_for(lambda: win.view._led()["sens"] == 2.0)
    QTest.keyClick(win.sl_sens, Qt.Key.Key_Right)
    wait_for(lambda: win.view._led()["sens"] == 2.1)
    first = win.keyboard_preview.colors
    wait_for(lambda: win.keyboard_preview.colors != first)
    second = win.keyboard_preview.colors
    wait_for(lambda: win.keyboard_preview.colors != second)
    win.led_switch.click()
    wait_for(lambda: not win.view._led()["on"])
    expect()
    assert win.keyboard_preview.level == 0
    win.led_switch.click()
    wait_for(lambda: win.view._led()["on"])
    expect("fx_fps", "sens")
    for mode in ("smooth_wave", "cyberpunk", "ambient"):
        live(mode)
        expect("fx_fps")
    select(win.sl_fps, 4, label=True)
    wait_for(lambda: win.view._led()["fx_fps"] == 4)
    QTest.keyClick(win.sl_fps, Qt.Key.Key_End)
    wait_for(lambda: win.view._led()["fx_fps"] == 15)
    select(win.sl_fps, 12)
    wait_for(lambda: win.view._led()["fx_fps"] == 12)
    live("temps")
    expect()
    live("off")
    expect("speed")
    assert win.sl_sp.value() == 2 and win.sl_sens.value() == 21 and win.sl_fps.value() == 12
    hardware("static")
    expect()
