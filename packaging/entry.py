"""Start point of the downloadable app (PyInstaller)."""
import os
import sys

if os.environ.get("SMOKE_TEST"):  # CI: does the packaged app have its modules, assets, fonts and certificates?
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    import tempfile

    os.environ["SPACEIT_CONFIG_DIR"] = tempfile.mkdtemp()
    import certifi
    from PySide6.QtNetwork import QLocalServer  # noqa: F401
    from PySide6.QtWidgets import QApplication

    from spaceit import __version__, theme
    from spaceit.app import ICON
    from spaceit.engine import cleanup, drives, scanner
    from spaceit.settings import Settings
    from spaceit.ui.window import MainWindow

    for path in (certifi.where(), ICON, theme.CHEVRON):
        if not os.path.exists(path):
            sys.exit(f"missing: {path}")
    if sys.platform == "darwin":
        import send2trash  # noqa: F401
    app = QApplication([])
    theme.apply(app)
    if theme.FONT_SANS != "Space Grotesk":
        sys.exit("site fonts missing")
    window = MainWindow(Settings(), ICON)
    scan = scanner.Scan(os.path.dirname(theme.__file__))
    root = scan.run()
    if not root or root.files < 5:
        sys.exit("scanning failed")
    window.scan = scan
    window._show_result()
    window.grab()
    if not drives.drives():
        sys.exit("no disks found")
    if sys.stdout:
        print("SpaceIT", __version__, root.files, "files,", len(cleanup.targets()), "cleanup places OK")
    sys.exit(0)

from spaceit.__main__ import main  # noqa: E402

sys.exit(main())
