"""NitroZone application entry point. Use --demo for a completely simulated session."""

import argparse
import faulthandler
import os
import sys
import time
import traceback

from nitrozone.version import VERSION


def _run(demo, minimized):
    from PySide6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon
    from nitrozone.ui.components import DARK_QSS
    from nitrozone.ui.brand import app_icon
    from nitrozone.ui.signals import SignalBridge
    from nitrozone.ui.window import NitroWindow
    from nitrozone.core.controller import NitroCore

    dll_path = None
    if not demo:
        from nitrozone.backends.windows.system import single_instance
        from nitrozone.backends.windows.protocol import find_dll

        if not single_instance():
            return 0
        dll_path = find_dll()
    app = QApplication([sys.argv[0]])
    app.setApplicationName("NitroZone")
    app.setApplicationDisplayName("NitroZone")
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(DARK_QSS)
    start_hidden = minimized and QSystemTrayIcon.isSystemTrayAvailable() and not demo
    bridge = SignalBridge()
    core = NitroCore(dll_path, bridge, start_hidden=start_hidden, demo=demo)
    try:
        win = NitroWindow(core, bridge)
        if not demo:
            from nitrozone.ui.resume import ResumeFilter

            resume_filter = ResumeFilter(win)
            app.installNativeEventFilter(resume_filter)
        app.commitDataRequest.connect(win.prepare_shutdown)
        app.aboutToQuit.connect(core.stop)
        core.start_background()
        if not start_hidden:
            win.show()
            if core.connection_error:
                QMessageBox.warning(win, "Hardware access unavailable", core.connection_error)
        return app.exec()
    finally:
        core.stop()


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, description="NitroZone laptop controls")
    parser.add_argument("--version", action="version", version=f"NitroZone {VERSION}")
    parser.add_argument(
        "--demo", action="store_true", help="Run a simulated session without hardware or saved changes"
    )
    parser.add_argument("--minimized", action="store_true", help="Start in the Windows system tray")
    parser.add_argument("--observe", nargs="?", const="idle", metavar="STUDY",
                        help="Source console only. Run the standalone Windows observer instead of opening the app.")
    args = parser.parse_args()
    if args.observe is not None:
        if args.demo or args.minimized:
            parser.error("Run --observe by itself.")
        if getattr(sys, "frozen", False) or sys.stdin is None:
            if os.name == "nt":
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, "Run nitro_observe.py in a Python console.", "NitroZone", 0)
            return 2
        # No Qt, log redirection, profile load, startup/wake handler or hardware controller.
        from nitro_observe import main as observe
        return observe(["--study", args.observe])
    if args.demo:
        return _run(True, False)
    if os.name != "nt":
        parser.error("Device control requires Windows. Use --demo for a simulated session.")
    from nitrozone.storage.state import DATA_DIR
    from nitrozone.services.log import _rotate_error_log

    os.makedirs(DATA_DIR, exist_ok=True)
    err_path = os.path.join(DATA_DIR, "error.log")
    if getattr(sys, "frozen", False):
        try:
            _rotate_error_log(err_path)
            sys.stderr = open(err_path, "a", encoding="utf-8")
            faulthandler.enable(file=sys.stderr, all_threads=True)
        except OSError:
            pass
    try:
        return _run(False, args.minimized)
    except Exception:
        _rotate_error_log(err_path)
        with open(err_path, "a", encoding="utf-8") as f:
            f.write("\n--- " + time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + traceback.format_exc())
        raise


if __name__ == "__main__":
    sys.exit(main())
