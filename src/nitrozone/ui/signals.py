from PySide6.QtCore import QObject, Signal


class SignalBridge(QObject):
    state_changed = Signal()
    telemetry_ready = Signal(dict, list)
    fx_preview = Signal(list)
    fx_status = Signal(str)
    log_line = Signal(str)
    show_window = Signal()
    notice = Signal(str, str)
    stale = Signal()
    power_changed = Signal(object, object)
    battery_ready = Signal(object)
    mux_finished = Signal()
    update_ready = Signal(str, bool)
