"""Device-free Qt integration check used by build.bat and source checkouts."""

import os
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time
from unittest.mock import patch

# The Windows offscreen plugin may fall back to dummy font metrics if its
# private fonts directory is missing. Use native fonts with hidden widgets.
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox, QSystemTrayIcon
import nitroctl as n
from PySide6.QtCore import QPoint, QThread, Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QFontInfo

from nitrozone.ui.signals import SignalBridge
from nitrozone.version import VERSION
from nitrozone.ui.resume import ResumeFilter, WM_POWERBROADCAST, PBT_APMRESUMEAUTOMATIC
from nitrozone.ui.window import NitroWindow
from nitrozone.ui.components import DARK_QSS
from nitrozone.core.controller import NitroCore
from zone_checks import check_zone_editor
from lighting_checks import check_effect_sliders, check_keyboard_input, check_keyboard_layout


def check_layout(app, win):
    """Check the actual scroll range as well as the child controls inside the row."""

    def fit():
        # Changing pages, opening the picker or reflowing a row can post
        # follow-up LayoutRequest events to its parent scroll area.
        for _ in range(5):
            app.processEvents()
        area = win.stack.currentWidget()
        page = win.navigation[win.stack.currentIndex()].accessibleName()
        overflow = area.horizontalScrollBar().maximum()
        if overflow:
            font = QFontInfo(win.sw_wb.font()).family() or "unavailable"
            raise AssertionError(
                f"{page} overflows by {overflow}px at {win.width()}x{win.height()}. "
                f"Viewport {area.viewport().width()}px, page minimum {area.widget().minimumSizeHint().width()}px, "
                f"Qt platform {app.platformName()}, font {font}."
            )

    def check_preferences():
        check_keyboard_layout(win)
        holder = win.lighting_options
        slider = win.sl_br
        assert slider.height() >= slider.LABEL_Y + slider.LABEL_HEIGHT, "Brightness labels clipped"
        assert win.keyboard_card.contentsRect().contains(slider.geometry()), "Brightness outside the card"
        controls = (win.sw_wb, win.sw_fade, win.cb_idle_dim)
        for i, widget in enumerate(controls):
            assert widget.isVisible() and holder.rect().contains(widget.geometry()), (
                "Lighting preference outside its row",
                widget.geometry(),
                holder.rect(),
            )
            for other in controls[:i]:
                assert not widget.geometry().intersects(other.geometry()), "Lighting preferences overlap"

    win.resize(854, 600)
    for i in range(4):
        win.navigation[i].click()
        fit()
        if i != 1:
            continue
        check_preferences()
        win.custom_color.click()
        fit()
        assert win.picker.isVisible()
        check_keyboard_layout(win)
        win.custom_color.click()
        fit()
        # Simulate wider glyphs on any machine and exercise both resize directions.
        old_min = win.sw_wb.minimumWidth()
        win.sw_wb.setMinimumWidth(405)
        fit()
        check_preferences()
        assert win.sw_fade.y() > win.sw_wb.y(), "Lighting preferences did not stack"
        win.sw_wb.setMinimumWidth(old_min)
        win.resize(1200, 760)
        fit()
        check_preferences()
        assert win.sw_fade.x() > win.sw_wb.x(), "Lighting preferences did not expand"
        win.resize(854, 600)
        fit()
        check_preferences()


def check_brightness(win, wait_for):
    slider = win.sl_br
    left = Qt.MouseButton.LeftButton
    assert slider.isVisible() and slider.isEnabled()
    assert (slider.minimum(), slider.maximum()) == (0, 4)

    def applied(level):
        wait_for(lambda: win.view._led()["brightness"] == level and slider.value() == level)
        assert bool(win.view._led()["on"]) == bool(level)
        assert win.lbl_br.text() == f"{level} / 4"

    # Exercise the two ends, the inner dots and their labels.
    for level in range(5):
        y = slider.LABEL_Y + 6 if level % 2 else slider.TRACK_Y
        QTest.mouseClick(slider, left, pos=QPoint(slider.level_x(level), y))
        applied(level)
    QTest.mousePress(slider, left, pos=QPoint(slider.level_x(4), slider.TRACK_Y))
    point = QPoint(slider.level_x(2) + 3, slider.TRACK_Y)
    QTest.mouseMove(slider, point)
    QTest.mouseRelease(slider, left, pos=point)
    applied(2)

    win.led_switch.click()
    wait_for(lambda: not win.view._led()["on"] and slider.value() == 0)
    assert win.view._led()["brightness"] == 2
    win.led_switch.click()
    applied(2)
    for key, target in ((Qt.Key.Key_Home, 0), (Qt.Key.Key_End, 4), (Qt.Key.Key_Left, 3), (Qt.Key.Key_Right, 4)):
        QTest.keyClick(slider, key)
        applied(target)


def check():
    app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)
    bridge = SignalBridge()
    errors = []
    messages = []
    bridge.notice.connect(lambda *a: messages.append(a))
    old_hook = sys.excepthook
    sys.excepthook = lambda *a: errors.append(a[1])
    core = NitroCore(None, bridge, demo=True)

    def wait_for(condition, timeout=4):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            app.processEvents()
            if errors:
                raise errors[0]
            if messages:
                raise AssertionError(messages)
            if condition():
                return
            time.sleep(0.01)
        raise AssertionError(f"Timed out at {condition.__code__.co_firstlineno}\n{core.logger.dump()}")

    def choose(widget, key):
        index = widget.findData(key)
        assert index >= 0 and widget.isVisible() and widget.isEnabled(), (widget.accessibleName(), key)
        widget.setCurrentIndex(index)
        widget.activated.emit(index)

    try:
        with patch.object(QSystemTrayIcon, "isSystemTrayAvailable", return_value=False):
            win = NitroWindow(core, bridge)
        for widget in (win, win.log_dialog):
            widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
        win.show()
        event_filter = ResumeFilter(win)
        msg = wintypes.MSG()
        msg.hWnd, msg.message = int(win.winId()), WM_POWERBROADCAST
        with patch.object(core, "post") as post:
            event_filter.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
            post.assert_not_called()
            msg.wParam = PBT_APMRESUMEAUTOMATIC
            event_filter.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg))
            post.assert_called_once_with(core.resume, key="resume")
        core.start_background()
        wait_for(lambda: "RPM" in win.cpu.detail.text() and "RPM" in win.gpu.detail.text())
        assert win.windowTitle() == "NitroZone"
        assert win.environment.currentText() == "Windows demo"
        assert "Sample data" in win.header_version.text()
        assert f"v{VERSION}" in win.header_version.text()
        assert win.thread() == QThread.currentThread()
        assert win.stack.count() == 4
        assert win.battery_percent.text() == "78%"
        assert win.cpu.value.text().isdigit() and win.gpu.value.text().isdigit()
        assert len(win.cpu.trace.samples) == 30
        win.cpu.detail.click()
        assert win.cpu.unit.text() == "RPM"
        win.cpu.detail.click()
        assert win.cpu.unit.text() == "°C"
        icon_key = win.windowIcon().cacheKey()
        assert not win.windowIcon().isNull()
        win.mode_btns["turbo"].click()
        wait_for(lambda: win.view._ls()["mode"] == "turbo")
        assert win.windowIcon().cacheKey() != icon_key and win.windowTitle() == "NitroZone"
        assert win.tray.icon().cacheKey() == win.windowIcon().cacheKey()
        assert not win.fan_btns["custom"].isEnabled()
        win.fan_btns["max"].click()
        wait_for(lambda: win.view._ls()["fan"] == "max")

        win.battery_link.click()
        assert win.stack.currentIndex() == 2
        choose(win.cb_ch_start, 95)
        assert not win.btn_ch_lim.isEnabled() and win.limit_hint.isVisible()
        choose(win.cb_ch_start, 50)
        choose(win.cb_ch_stop, 90)
        assert win.btn_ch_lim.isEnabled() and not win.limit_hint.isVisible()
        win.btn_ch_lim.click()
        wait_for(lambda: win.view.preferred_charge_window() == (50, 90))
        win.navigation[0].click()
        choose(win.profile, "Night")
        wait_for(lambda: win.view.store["active_profile"] == "Night")
        assert win.view.preferred_charge_window() == (50, 90)
        with patch.object(QInputDialog, "getText", return_value=("Focus", True)):
            win.profile_menu.menu().actions()[1].trigger()
        wait_for(lambda: win.profile.currentText() == "Focus")
        win.light_link.click()
        assert win.stack.currentIndex() == 1
        choose(win.live, "music_eq")
        wait_for(lambda: win.view._led()["fx_mode"] == "music_eq")
        with patch.object(QInputDialog, "getText", return_value=("Test Music", True)):
            win.preset_menu.menu().actions()[1].trigger()
        wait_for(lambda: win.preset.currentText() == "Test Music")
        choose(win.hardware, "static")
        wait_for(lambda: win.view._led()["fx_mode"] == "off" and win.preset.findData("Test Music") >= 0)
        choose(win.preset, "Test Music")
        wait_for(lambda: win.view._led()["fx_mode"] == "music_eq" and core.fx.mode == "music_eq")
        assert win.sl_fps.isEnabled() and win.sl_sens.isEnabled() and not win.sl_sp.isEnabled()
        choose(win.live, "ambient")
        wait_for(lambda: win.view._led()["fx_mode"] == "ambient")
        choose(win.live, "temps")
        wait_for(lambda: "CPU" in win.fx_badge.text())
        win.on_color_picked("#4657aa", False)
        wait_for(lambda: win.view._led()["zones"] == ["4657aa"] * 4)
        win.zone_tiles[2].click()
        win.custom_color.click()
        assert win.picker.isVisible()
        win.picker.set_hex("#cba321", notify=True)
        wait_for(lambda: win.view._led()["zones"] == ["4657aa", "4657aa", "cba321", "4657aa"])
        assert win.view._led()["logo"] == "4657aa"
        win.custom_color.click()
        check_keyboard_input(win, wait_for)
        check_brightness(win, wait_for)
        check_effect_sliders(win, choose, wait_for)
        check_zone_editor(win, choose, wait_for)
        win.navigation[3].click()
        choose(win.refresh_rate, 60)
        wait_for(lambda: win.view.cur_hz == 60)
        win.input_controls["win_lock"].click()
        wait_for(lambda: win.view.kbd_locks["win_lock"])
        win.preferences["autostart"].click()
        wait_for(lambda: win.view.autostart_on)
        with (
            patch.object(n, "set_gpu_mux", wraps=n.set_gpu_mux) as writes,
            patch.object(QMessageBox, "question") as popup,
        ):
            for current, target, name in (
                ("mshybrid", "discrete", "Discrete GPU only"),
                ("discrete", "mshybrid", "MSHybrid"),
            ):
                assert win.view.gpu_mux == current and win.view.pending_mux is None
                assert win.mux_button.text() == f"Switch to {name}"
                win.confirm_mux(current)
                assert not win.confirm_panel.isVisible()
                popup.assert_not_called()
                writes.assert_not_called()
                win.mux_button.click()
                assert win.confirm_panel.isVisible()
                win.mux_cancel.click()
                assert win.mux_button.isVisible()
                writes.assert_not_called()
                win.mux_button.click()
                win.mux_accept.click()
                win.submit_switch()
                wait_for(lambda: "pending restart" in win.mux_note.text() and not win.mux_busy)
                assert win.view.gpu_mux == current and win.view.pending_mux == target
                assert not win.mux_button.isVisible()
                win.confirm_mux(target)
                assert not win.confirm_panel.isVisible()
                writes.assert_called_once_with(core.h, target)
                win.sim_restart.click()
                wait_for(lambda expected=target: win.view.gpu_mux == expected and win.view.pending_mux is None)
                writes.reset_mock()

        check_layout(app, win)
        choose(win.environment, "linux")
        assert not win.graphics.isVisible()
        win.navigation[0].click()
        assert not win.power_card.isVisible() and win.cpu.value.text().isdigit()
        assert win.gpu.value.text() == "—"
        assert not win.keyboard_card.isVisible()
        choose(win.environment, "offline")
        assert win.cpu.value.text() == "—" and not win.profile.isVisible()
        assert all(not sl.isEnabled() for sl in (win.sl_sp, win.sl_fps, win.sl_sens, win.sl_br))
        choose(win.environment, "win")
        assert win.power_card.isVisible() and win.profile.isVisible()
        win.toggle_log()
        assert win.log_dialog.isVisible()
        win.toggle_log()
        assert "Controller error" not in core.logger.dump()
        assert "Background update failed" not in core.logger.dump()
        win.close()
        app.processEvents()
        if errors:
            raise errors[0]
    finally:
        core.stop()
        sys.excepthook = old_hook
    print(
        "Qt demo passed. All four pages, mode icons, keyboard and lid, effect sliders, calibration, lid animation, brightness, responsive layouts, both GPU directions, read-only previews and shutdown verified."
    )


if __name__ == "__main__":
    with patch.object(QMessageBox, "warning", side_effect=AssertionError("Unexpected demo warning")):
        check()
