"""Display, GPU routing, hardware switches and application behavior."""

from functools import partial

from PySide6.QtCore import QThreadPool, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout

from nitrozone.services import updates

from nitrozone.core.graphics import GPU_NAMES, switch_target

from ..components.controls import ToggleSwitch
from ..components.layout import (
    Choice,
    button,
    card,
    frame,
    glyph,
    label,
    page,
    row,
    rule,
)


def _check_update(bridge):
    try:
        result = updates.check_latest()
    except Exception:
        result = ("Update check failed. Try again later.", False)
    bridge.update_ready.emit(*result)


class SystemMixin:
    def build_system(self):
        root, layout = page("System", "Graphics, device switches and startup")
        self.system_note = label("", "note", wrap=True)
        layout.addWidget(self.system_note)
        # A release-candidate suffix is wider than a stable version. Let
        # this secondary label wrap when the card has little space.
        self.backend_label = label(wrap=True)
        self.backend_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        device, body = card("This device", self.backend_label)
        _, cpu, gpu = self.core.device_labels
        body.addWidget(label(f"{cpu}   ·   {gpu}", wrap=True))
        layout.addWidget(device)
        self.graphics, graphics = card("Graphics and display")
        self.mux_lbl = label("", "status", wrap=True)
        self.mux_note = label("", "small", wrap=True)
        self.mux_button = button("", self.offer_switch)
        self.mux_read = button(
            "",
            lambda: self.request(self.core.refresh_graphics),
            "mini",
            symbol="refresh",
            tip="Check active displays again",
        )
        self.mux_read.setFixedSize(32, 32)
        self.sim_restart = button(
            "Simulate restart",
            lambda: self.request(self.core.simulate_gpu_restart),
            tip="Complete the GPU change in the simulator only",
        )
        routing = row(glyph("chip"), self.mux_lbl, self.mux_read, self.mux_button, self.sim_restart)
        routing.setStretch(1, 1)
        graphics.addLayout(routing)
        graphics.addWidget(self.mux_note)
        self.confirm_panel, prompt = frame("track", pad=13, gap=12)
        self.confirm_text = label("", "status", wrap=True)
        prompt.addWidget(self.confirm_text)
        self.mux_cancel = button("Cancel", self.cancel_switch)
        self.mux_accept = button("Confirm switch", self.submit_switch, "primary")
        prompt.addLayout(row(None, self.mux_cancel, self.mux_accept))
        graphics.addWidget(self.confirm_panel)
        graphics.addWidget(rule())
        self.refresh_rate = Choice(
            "Display refresh rate",
            {hz: f"{hz} Hz" for hz in self.core.avail_hz},
            lambda hz: self.request(self.core.set_refresh, hz),
            119,
        )
        graphics.addLayout(row(glyph("screen"), label("Display refresh rate", "status"), None, self.refresh_rate))
        layout.addWidget(self.graphics)

        self.inputs, inputs = card("Keyboard and camera", gap=16)
        self.input_controls = {}
        for key, title in (
            ("win_lock", "Lock Windows key"),
            ("fn_lock", "Lock Fn key"),
            ("swap_win_fn", "Swap Windows and Fn keys"),
            ("camera", "Camera"),
        ):
            toggle = ToggleSwitch()
            toggle.setFixedWidth(38)
            toggle.setAccessibleName(title)
            toggle.clicked.connect(lambda checked, k=key: self.change_input(k, checked))
            self.input_controls[key] = toggle
            inputs.addLayout(row(label(title, "normal", wrap=True), toggle))
            if key == "swap_win_fn":
                inputs.addWidget(rule())
        columns = QHBoxLayout()
        columns.setSpacing(15)
        columns.addWidget(self.inputs, 1)

        self.settings_panel, prefs = card("App preferences", gap=16)
        self.preferences = {}
        for key, title in (
            ("autostart", "Start NitroZone at sign-in"),
            ("block_cc", "Keep Acer Control Center closed"),
            ("reapply_on_wake", "Restore settings after sleep"),
            ("boot_led", "Play lighting effect at startup"),
            ("toast_osd", "Show on-screen notifications"),
        ):
            toggle = ToggleSwitch()
            toggle.setFixedWidth(38)
            toggle.setAccessibleName(title)
            toggle.clicked.connect(lambda value, k=key: self._upd_setting(k, value))
            prefs.addLayout(row(label(title, "normal", wrap=True), toggle))
            self.preferences[key] = toggle
        inputs.addStretch()
        self.preferences["block_cc"].setToolTip("While active, NitroZone may close the Acer CC40.exe interface.")
        columns.addWidget(self.settings_panel, 1)
        layout.addLayout(columns)
        self.bridge.update_ready.connect(self._update_checked, Qt.ConnectionType.QueuedConnection)
        self.update_check = button("Check for updates", self._request_update)
        update_panel, updates_layout = card("Updates", self.update_check)
        self.update_status = label("Checks GitHub for stable releases only when you click. "
                                   "You choose when to download and install.", "small", wrap=True)
        self.open_update = button("Open GitHub release", self._open_release)
        self.open_update.hide()
        updates_layout.addWidget(self.update_status)
        updates_layout.addWidget(self.open_update)
        layout.addWidget(update_panel)
        layout.addStretch()
        return root

    def _request_update(self):
        if not self.update_check.isEnabled():
            return
        self.update_check.setEnabled(False)
        self.open_update.hide()
        self.update_status.setText("Checking GitHub…")
        QThreadPool.globalInstance().start(partial(_check_update, self.bridge))

    def _update_checked(self, message, newer):
        self.update_status.setText(message)
        self.open_update.setVisible(newer)
        self.update_check.setEnabled(True)

    def _open_release(self):
        if not QDesktopServices.openUrl(QUrl(updates.RELEASES)):
            self.update_status.setText(f"Open {updates.RELEASES} in your browser.")

    def change_input(self, key, checked):
        if key == "camera":
            self.request(self.core.toggle_camera, checked)
        else:
            self.request(self.core.toggle_kbd_lock, key, checked)

    def available_switch(self):
        if self.writable and not self.mux_busy:
            return switch_target(self.view.gpu_mux, self.view.pending_mux)
        return None

    def offer_switch(self):
        self.confirm_mux(self.available_switch())

    def confirm_mux(self, target):
        if not target or target != self.available_switch() or self.confirming:
            return
        self.confirming = target
        note = (
            "Simulation only. No device settings will change."
            if self.core.demo
            else "Restart Windows manually when ready. Your apps will stay open."
        )
        self.confirm_text.setText(f"Switch to {GPU_NAMES[target]} on the next restart?\n{note}")
        self.refresh_graphics()
        self.mux_cancel.setFocus()

    def cancel_switch(self):
        self.confirming = None
        self.refresh_graphics()

    def submit_switch(self):
        target, self.confirming = self.confirming, None
        if target and target == self.available_switch():
            self.mux_busy = True
            future = self.request(self.core.switch_gpu_mux, target)
            future.add_done_callback(lambda _: self.bridge.mux_finished.emit())
        self.refresh_graphics()

    def finish_switch(self):
        self.mux_busy = False
        self.refresh_all()

    def refresh_graphics(self):
        c = self.view
        target = self.available_switch()
        current = GPU_NAMES.get(c.gpu_mux, "Unknown")
        self.mux_lbl.setText(f"GPU mode  ·  {current}")
        note = "Estimated from active displays. A change takes effect after a manual restart."
        if c.pending_mux:
            tip = "Simulation only." if self.core.demo else "Restart Windows manually when ready."
            note = f"{GPU_NAMES[c.pending_mux]} pending restart. {tip}"
        elif self.mux_busy:
            note = "Requesting the change…"
        elif c.gpu_mux not in GPU_NAMES:
            note = "Couldn’t identify the active display adapter. Check displays again before switching."
        self.mux_note.setText(note)
        self.sim_restart.setVisible(bool(self.core.demo and c.pending_mux and self.writable))
        self.mux_read.setVisible(not self.core.demo and not c.pending_mux and not self.mux_busy)
        if self.confirming != target:
            self.confirming = None
        self.confirm_panel.setVisible(bool(self.confirming))
        self.mux_button.setVisible(bool(target and not self.confirming))
        self.mux_button.setEnabled(bool(target and not self.confirming))
        self.mux_button.setText(f"Switch to {GPU_NAMES[target]}" if target else "")
        self.refresh_rate.setCurrentIndex(self.refresh_rate.findData(c.cur_hz))

    def refresh_system(self, writable):
        for panel in (self.graphics, self.inputs, self.settings_panel):
            panel.setVisible(self.preview == "win")
        self.graphics.setEnabled(writable)
        self.inputs.setEnabled(writable)
        self.settings_panel.setEnabled(self.preview == "win")
        for key in ("boot_led", "block_cc"):
            self.preferences[key].setEnabled(writable)
        self.refresh_graphics()
        for key, toggle in self.input_controls.items():
            val = self.view.camera_on if key == "camera" else self.view.kbd_locks[key]
            toggle.setChecked(bool(val))
            toggle.setEnabled(val is not None)
            toggle.setToolTip("Unavailable. Reopen System to check again." if val is None else "")
        for key, toggle in self.preferences.items():
            val = self.view.autostart_on if key == "autostart" else self.view.store["settings"].get(key)
            toggle.setChecked(bool(val))
