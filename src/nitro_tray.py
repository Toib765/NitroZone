"""NitroZone application entry point. Use --demo for a completely simulated session."""

import argparse
import faulthandler
import os
import sys
import time
import traceback

from nitrozone.version import VERSION


def _run(demo, minimized, *, smoke=False, demo_ready=None):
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
    if not demo:
        from nitrozone.ui.first_run import first_launch, prompt

        core = None
        try:
            core = NitroCore(dll_path, bridge, start_hidden=start_hidden)
            decision = first_launch(core, minimized)
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            if core:
                core.stop()
                core = None
            if minimized:
                return 1
            decision = prompt(
                f"Could not open your settings safely. Check %APPDATA%\\nitro and its backups.\n{exc}",
                False,
            )
        if decision != "enable":
            if core:
                core.stop()
            if decision != "demo":
                return 0
            demo, start_hidden = True, False
            bridge = SignalBridge()
    if demo:
        if os.name == "nt":
            import ctypes
            # Keep a named kernel object alive until process exit, including multiple demos.
            mutex = ctypes.windll.kernel32.CreateMutexW
            mutex.restype = ctypes.c_void_p
            mutex(None, False, "Local\\NitroZoneDemo")
        core = NitroCore(None, bridge, demo=True)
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
        if demo and demo_ready is not None:
            demo_ready(app, win)
        if smoke:
            from PySide6.QtCore import QTimer

            if not core.demo or len(win.navigation) < 5:
                return 2
            for nav in win.navigation:
                nav.click()
                app.processEvents()
            QTimer.singleShot(300, app.quit)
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
    parser.add_argument("--maintenance", choices=("start", "keep", "remove"), help=argparse.SUPPRESS)
    parser.add_argument("--smoke-demo", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.smoke_demo:
        if args.maintenance or args.observe is not None or args.minimized:
            return 2
        return _run(True, False, smoke=True)
    if args.maintenance:
        if args.demo or args.minimized or args.observe is not None or os.name != "nt":
            return 2
        from nitrozone.backends.windows.maintenance import maintain

        return maintain(args.maintenance)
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

    from pathlib import Path
    from nitrozone.storage.lifecycle import approved, ensure_plain_folder, linked

    try:
        ensure_plain_folder(Path(DATA_DIR))
        if args.minimized and not approved(Path(DATA_DIR)):
            return 0
        os.makedirs(DATA_DIR, exist_ok=True)
        if any(linked(Path(DATA_DIR) / name) for name in ("error.log", "error.log.old")):
            raise OSError("Invalid log path.")
    except OSError:
        if not args.minimized:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, "Check your NitroZone data folder. To preview, run NitroZone.exe --demo.", "NitroZone", 0)
        return 1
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
