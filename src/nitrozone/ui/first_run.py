"""First hardware launch. Only a read can run before the user opts in."""

from pathlib import Path

from nitrozone.backends.windows.cooling_state import read_cooling
from nitrozone.modes import FAN_LABELS, POWER_LABELS, needs_review
from nitrozone.storage import state
from nitrozone.storage.lifecycle import approved, remember_choice


def describe(core, reading):
    snap, cfg = core.store["last_state"], core.store["settings"]
    current = f"{POWER_LABELS[reading.mode]} / {FAN_LABELS[reading.fan]}"
    if needs_review(snap["mode"], snap["fan"]):
        target = "Legacy Turbo profile paused for review."
    elif cfg.get("auto_power"):
        target = (
            f"AC {POWER_LABELS[cfg['ac_mode']]} / Battery {POWER_LABELS[cfg['battery_mode']]}"
            " with Auto fans when the power source is known."
        )
    else:
        target = f"{POWER_LABELS[snap['mode']]} / {FAN_LABELS[snap['fan']]}."
    lines = [
        f"Current cooling   {current}",
        f"Startup settings   {target}",
        "",
        "Enable controls to restore cooling and lighting now and on future launches.",
        "Charging limits and GPU routing stay unchanged.",
    ]
    if cfg.get("block_cc"):
        lines.append("Your saved preference allows NitroZone to close Acer Control Center.")
    return "\n".join(lines)


def prompt(message, enable):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox

    box = QMessageBox()
    box.setWindowTitle("NitroZone")
    box.setTextFormat(Qt.TextFormat.PlainText)
    box.setText("Review hardware settings" if enable else "Hardware controls paused")
    box.setInformativeText(message)
    yes = box.addButton("Enable controls", QMessageBox.ButtonRole.AcceptRole) if enable else None
    demo = box.addButton("Try demo", QMessageBox.ButtonRole.ActionRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(cancel)
    box.setEscapeButton(cancel)
    box.exec()
    if yes is not None and box.clickedButton() == yes:
        return "enable"
    return "demo" if box.clickedButton() == demo else "exit"


def first_launch(core, minimized):
    folder = Path(state.DATA_DIR)
    if core.connection_error or core.h is None:
        return "exit" if minimized else prompt(core.connection_error or "No device found.", False)
    if approved(folder):
        return "enable"
    if minimized:
        # The login task must not accept the prompt or pop up a window.
        return "exit"
    reading = core.worker.call(read_cooling, core.h)
    if not reading.confirmed or reading.fan == "turbo_fan":
        return prompt(
            "Cooling is unconfirmed or Turbo fan is active. Check Automatic in Acer "
            "Control Center, then reopen NitroZone. No changes were sent.",
            False,
        )
    result = prompt(describe(core, reading), True)
    if result == "enable":
        if not Path(state.STATE_PATH).exists():
            state.save_state(core.store)
        remember_choice(folder)
    return result
