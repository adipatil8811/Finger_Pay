"""
FingerPay - Main Entry Point
Run this file to start the application.
"""

import sys
import os

# Ensure project root is in path
sys.path.insert(0, os.path.dirname(__file__))

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from database.db import initialize_database, authenticate_user
from ui.login_screen import LoginScreen
from ui.main_window import MainWindow


def main():
    initialize_database()

    # Startup Biometric Synchronization Audit
    try:
        from modules.fingerprint_service import FingerprintService
        sync_status = FingerprintService.synchronize_scanner_and_db()
        print(f"[Startup Audit] {sync_status.get('status_message')}")
        print(f"[Startup Audit] DB Templates: {sync_status.get('db_count')}, Scanner Templates: {sync_status.get('scanner_count')}")
    except Exception as e:
        print(f"[Startup Audit] Notice: {e}")

    app = QApplication(sys.argv)
    app.setApplicationName("FingerPay")

    app.setOrganizationName("FingerPay Systems")

    # Global font with full Devanagari OpenType support
    font = QFont("Nirmala UI", 10)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    # High DPI support
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    # Show login
    login = LoginScreen(authenticate_user)

    def on_login(user: dict):
        login.close()
        main_win = MainWindow(user)
        main_win.resize(1200, 750)
        main_win.show()
        # Keep reference alive
        app._main_win = main_win

    login.login_success.connect(on_login)
    login.resize(1100, 700)
    login.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
