"""Optional Qt integration check. Run from a checkout with PySide6 installed."""

import os
import ctypes
from ctypes import wintypes
from pathlib import Path
import sys
import time
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QThread

from nitrozone.ui.signals import SignalBridge
from nitrozone.ui.resume import ResumeFilter, WM_POWERBROADCAST, PBT_APMRESUMEAUTOMATIC
from nitrozone.ui.window import NitroWindow
from nitrozone.ui.components import DARK_QSS
from nitrozone.core.controller import NitroCore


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

    try:
        win = NitroWindow(core, bridge)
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
        wait_for(lambda: "RPM" in win.hdr_tele.text() and "--" not in win.hdr_tele.text())
        assert "DEMO" in win.windowTitle()
        assert win.thread() == QThread.currentThread()
        win.mode_btns["turbo"].click()
        wait_for(lambda: win.view._ls()["mode"] == "turbo")
        assert not win.fan_btns["custom"].isEnabled()
        win.fan_btns["max"].click()
        wait_for(lambda: win.view._ls()["fan"] == "max")
        win.cb_ch_start.setCurrentText("50")
        win.cb_ch_stop.setCurrentText("90")
        win.btn_ch_lim.click()
        wait_for(lambda: win.view.preferred_charge_window() == (50, 90))
        win.prof_btns["Night"].click()
        wait_for(lambda: win.view.store["active_profile"] == "Night")
        assert win.view.preferred_charge_window() == (50, 90)
        win.btn_tab_led.click()
        win.fx_btns["music_eq"].click()
        wait_for(lambda: win.view._led()["fx_mode"] == "music_eq")
        core.new_rgb_preset("Test Music")
        win.hw_eff_btns["static"].click()
        wait_for(lambda: win.view._led()["fx_mode"] == "off" and "Test Music" in win.rgb_preset_btns)
        win.rgb_preset_btns["Test Music"].click()
        wait_for(lambda: win.view._led()["fx_mode"] == "music_eq" and core.fx.mode == "music_eq")
        win.fx_btns["ambient"].click()
        wait_for(lambda: win.view._led()["fx_mode"] == "ambient")
        win.fx_btns["temps"].click()
        wait_for(lambda: "CPU" in win.fx_badge.text())
        win.on_color_picked("#4657aa", False)
        wait_for(lambda: win.view._led()["zones"] == ["4657aa"] * 4)
        win.sl_br.setValue(2)
        wait_for(lambda: win.view._led()["brightness"] == 2)
        win.btn_tab_perf.click()
        win.hz_btns[60].click()
        wait_for(lambda: win.view.cur_hz == 60)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            win.btn_mux_disc.click()
        wait_for(lambda: "pending restart" in win.mux_lbl.text())
        assert win.view.gpu_mux == "mshybrid"
        assert win.view.pending_mux == "discrete"
        assert "Controller error" not in core.logger.dump()
        assert "Background update failed" not in core.logger.dump()
        win.close()
        app.processEvents()
        if errors:
            raise errors[0]
    finally:
        core.stop()
        sys.excepthook = old_hook
    print("Qt demo passed: startup, sensors, power, fans, charge, profiles, lighting, display, GPU and exit.")


if __name__ == "__main__":
    check()
