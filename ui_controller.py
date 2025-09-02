# ui_controller.py

import app_state
import dashboard_ui
import settings_ui
import paths

# This file is now the central point for creating and managing windows.

def open_dashboard():
    """Controller function to open or show the main dashboard window."""
    if not (app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists()):
        # Pass the function to open the settings window into the dashboard's constructor
        app_state.dashboard_instance = dashboard_ui.DashboardWindow(
            master=app_state.hidden_root,
            settings_callback=open_settings_window
        )
    else:
        app_state.dashboard_instance.show()

def open_settings_window():
    """Controller function to open or show the settings window."""
    if not (app_state.settings_window and app_state.settings_window.win.winfo_exists()):
        app_state.settings_window = settings_ui.SettingsWindow(app_state.hidden_root)
    else:
        app_state.settings_window.win.lift()