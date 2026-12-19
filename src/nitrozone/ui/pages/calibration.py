"""Guided AN516-74G1 calibration with an isolated, cancelable draft."""

import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QDialog, QPushButton, QVBoxLayout
from nitrozone.core.calibration import TEST_TIMEOUT
from nitrozone.models.an516_74g1 import MODEL, REVIEW_COLORS, saved_map, valid_mapping

from ..components.layout import button, label, row, rule, segments
from ..components.zone_editor import ZoneEditor
from ..theme import apply_dark_titlebar, set_accent


class CalibrationDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.setWindowTitle("NitroZone")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(680)
        self.resize(min(936, window.width() - 48), 532)
        self.core = window.core
        self.session = object()
        self.step = -1
        self.pending = None
        self.started = False
        self.saving = False
        self.deadline = None
        self.heading = label("Zone calibration", "heading")
        self.context = label(f"{MODEL}  ·  " + ("Demo" if self.core.demo else "Keyboard"), "cyan")
        self.prompt = label("", "muted", wrap=True)
        self.prompt.setMinimumHeight(39)
        self.notice = label("", "small", wrap=True)
        self.timer_label = label("", "small")
        self.editor = ZoneEditor()
        self.editor.set_mapping(saved_map(window.view.store["settings"]))
        self.editor.changed.connect(self._counts)
        self.strip, self.tabs = segments(
            {0: "Zone 1", 1: "Zone 2", 2: "Zone 3", 3: "Zone 4", 4: "Review"}, self._test
        )
        self.undo = button("Undo", self.editor.undo, tip="Undo the last stroke (Ctrl+Z)")
        self.reset = button(
            "Reset layout", self.editor.reset, tip="Restore the photographed key layout in this draft"
        )
        self.cancel = button("Cancel", self.reject)
        self.next = button("Start test", self._next, "primary")
        self.next.setDefault(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(21, 17, 21, 18)
        layout.setSpacing(10)
        layout.addLayout(row(self.heading, None, self.context))
        layout.addWidget(self.prompt)
        layout.addWidget(self.strip)
        layout.addWidget(self.editor)
        info = row(self.notice, self.timer_label)
        info.setStretch(0, 1)
        self.notice.setMinimumHeight(21)
        layout.addLayout(info)
        layout.addWidget(rule())
        layout.addLayout(row(self.undo, self.reset, None, self.cancel, self.next))
        for btn in self.findChildren(QPushButton):
            if btn is not self.next:
                btn.setAutoDefault(False)
        self.timer = QTimer(self)
        self.timer.setInterval(70)
        self.timer.timeout.connect(self._poll)
        self._show_step(-1)

    def showEvent(self, event):
        super().showEvent(event)
        apply_dark_titlebar(self)

    def _counts(self):
        for index in range(4):
            count = self.editor.mapping.count(index)
            tab = self.tabs[index]
            prefix = "Zone " if tab.fontMetrics().horizontalAdvance("Zone 4  ·  102") < 120 else ""
            tab.setText(f"{prefix}{index + 1}  ·  {count}")
            tab.setAccessibleName(f"Zone {index + 1}, {count} keys")
            if self.step in (-1, 4):
                tab.setStyleSheet(f"color: #{REVIEW_COLORS[index]};")
            else:
                tab.setStyleSheet("")
        self.undo.setEnabled(bool(self.editor.history) and self.pending is None)
        if self.step == 4:
            valid = valid_mapping(self.editor.mapping)
            self.next.setEnabled(valid and self.pending is None)
            self.notice.setText(
                "The map changes which zone you select when you click a key."
                if valid
                else "Each zone needs at least one key. Select an empty zone to assign keys."
            )

    def _show_step(self, step):
        self.step = step
        self.editor.show_step(step)
        self.strip.setEnabled(step >= 0)
        self.editor.setEnabled(True)
        self.next.setEnabled(True)
        self.reset.setEnabled(step >= 0)
        for i, tab in self.tabs.items():
            set_accent(tab, "on" if step == i else "")
        if step == -1:
            self.prompt.setText(
                "Try editing the four zones with simulated colors. The demo won’t change your keyboard or save a map to disk."
                if self.core.demo
                else "The test lights one zone at a time in white at brightness 2. Your lid will go dark and effects will pause. Saving or canceling restores your lighting."
            )
            self.notice.setText("Each number shows the key count for that zone.")
        elif step == 4:
            self.prompt.setText(
                "Compare all four colors with the keyboard. To fix a key, select the zone it belongs to, then click the key."
            )
        else:
            subject = "the simulated white strip" if self.core.demo else "the white keys on your laptop"
            self.prompt.setText(
                f"Zone {step + 1} of 4    ·    Match {subject}. Click or drag over any missing keys to add them to this zone."
            )
            self.notice.setText("To remove a key, choose its correct zone and click it there.")
        self.next.setText(
            ("Save map" if not self.core.demo else "Use in demo")
            if step == 4
            else "Review colors"
            if step == 3
            else "Start test"
            if step < 0
            else "Next zone"
        )
        self._counts()

    def _next(self):
        if self.step == 4:
            if valid_mapping(self.editor.mapping):
                self.saving = True
                self._submit(self.core.finish_calibration, self.editor.mapping)
        else:
            self._test(self.step + 1)

    def _test(self, step):
        if self.pending is not None:
            return
        self.target = step
        self.started = True
        self._submit(self.core.test_zone, step)

    def _submit(self, action, payload):
        self.pending = self.core.post(action, self.session, payload)
        for widget in (self.next, self.strip, self.editor, self.undo, self.reset):
            widget.setEnabled(False)
        self.cancel.setEnabled(not self.saving)
        self.timer.start()

    def _poll(self):
        if self.pending is not None:
            if not self.pending.done():
                return
            pending, self.pending = self.pending, None
            if pending.cancelled() or pending.exception() or not pending.result():
                self._failed(
                    "The driver could not complete the test. The map was not saved. Check the activity log and reapply your lighting if needed."
                )
                return
            if self.saving:
                self.timer.stop()
                self.accept()
                return
            self.deadline = time.monotonic() + TEST_TIMEOUT
            self._show_step(self.target)
        if self.core.view.calibration_id is not self.session:
            self._failed("The test ended after inactivity or a connection change. Your previous map is unchanged.")
            return
        remaining = max(0, int(self.deadline - time.monotonic() + 0.99))
        self.timer_label.setText(f"Auto-stop in {remaining // 60}:{remaining % 60:02d}")

    def _failed(self, message):
        self.timer.stop()
        self.saving = False
        self.prompt.setText(message)
        self.next.hide()
        for w in (self.strip, self.editor, self.undo, self.reset):
            w.setEnabled(False)
        self.timer_label.clear()
        self.notice.clear()
        self.cancel.setText("Close")
        self.cancel.setEnabled(True)

    def reject(self):
        if self.saving:
            return
        self.timer.stop()
        if self.started:
            # FIFO also handles closing immediately after Start, before its result arrives.
            self.core.post(self.core.finish_calibration, self.session)
        super().reject()
