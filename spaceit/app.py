"""Starting SpaceIT: one window per user (a second start brings it forward), the update check and the SmileyyHub
start options.

    SpaceIT                    the window
    SpaceIT <folder>           the window, scanning this folder right away
    SpaceIT --settings         the window, on Settings (SmileyyHub's "Settings" button)
    SpaceIT --language en|pl   use and save this language
"""

from __future__ import annotations

import getpass
import os
import sys
from typing import Optional, Sequence

from . import APP_NAME, REPO, __version__, hub, i18n, selfupdate, theme, updates
from .settings import Settings

SERVER = "SpaceIT-" + "".join(ch for ch in getpass.getuser() if ch.isalnum())
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")


def make_controller(settings: Settings):
    from PySide6.QtCore import QObject, Signal

    from .ui.window import MainWindow

    class Controller(QObject):
        """Connects the window with the settings and the update check (its result comes from another thread)."""

        release = Signal(object, object)

        def __init__(self) -> None:
            super().__init__()
            self.window = MainWindow(settings, ICON)
            self.window.language_changed.connect(self.set_language)
            self.window.check_updates.connect(self.check_updates)
            self.release.connect(self.on_release)
            if updates.auto_check_allowed():
                updates.check_in_background(REPO, APP_NAME, __version__, self.release.emit, delay=5)

        def show(self) -> None:
            self.window.showNormal() if self.window.isMinimized() else self.window.show()
            self.window.raise_()
            self.window.activateWindow()

        def command(self, text: str) -> None:
            """From a second start: 'show', 'settings' or 'scan <folder>'."""
            if text == "settings":
                self.window.highlight_settings()
            elif text.startswith("scan ") and os.path.isdir(text[5:]):
                self.window.start_scan(text[5:])
            self.show()

        def set_language(self, code: str) -> None:
            settings.language = code
            settings.save()
            if self.window.clean.busy:      # its page has to live until it finishes; the choice works from the next start
                return
            i18n.set_language(code)
            self.window.build()

        def check_updates(self) -> None:
            self.window.options.update_status.setText(i18n.t("update.checking"))
            updates.check_in_background(REPO, APP_NAME, __version__,
                                        lambda release, error: self.release.emit(release, error or "latest"))

        def on_release(self, release, error) -> None:
            if release is not None:
                self.window.show_release(release)
                text = i18n.t("update.banner", version=release.version)
            elif error == "latest":
                text = i18n.t("update.latest", version=__version__)
            elif error and self.window.section == "settings":
                text = error
            else:
                return      # the automatic check failed: no need to bother anybody
            self.window.options.update_status.setText(text)

    return Controller()


def run(argv: Optional[Sequence[str]] = None) -> int:
    args = hub.parse(list(argv) if argv is not None else sys.argv[1:])
    if "--version" in args.rest:
        print(f"SpaceIT {__version__}")
        return 0
    folder = next((os.path.abspath(a) for a in args.rest if os.path.isdir(a)), None)
    settings = Settings.load()
    if args.language:
        settings.language = args.language
        settings.save()
    i18n.set_language(settings.language)
    selfupdate.language = i18n.language

    from PySide6.QtGui import QIcon
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("SpaceIT")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("Smileyy")

    command = "settings" if args.settings else f"scan {folder}" if folder else "show"
    socket = QLocalSocket()
    socket.connectToServer(SERVER)
    if socket.waitForConnected(300):  # already running: bring that window forward instead
        socket.write(command.encode("utf-8"))
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        return 0

    theme.apply(app)
    app.setWindowIcon(QIcon(ICON))
    controller = make_controller(settings)
    server = QLocalServer()
    QLocalServer.removeServer(SERVER)
    server.setSocketOptions(QLocalServer.UserAccessOption)

    def on_connection() -> None:
        client = server.nextPendingConnection()
        client.waitForReadyRead(300)
        controller.command(bytes(client.readAll()).decode("utf-8", "replace"))
        client.disconnectFromServer()

    server.newConnection.connect(on_connection)
    server.listen(SERVER)
    controller.command(command)
    return app.exec()
