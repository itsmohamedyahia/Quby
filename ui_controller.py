# ui_controller.py

import app_state
import dashboard_ui
import settings_ui
import paths
import card_viewer_ui # <-- Import the card viewer UI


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
        

def open_card_viewer_with_data(cards_data):
    """
    Callback function to open the Card Viewer with a specific list of cards.
    This function is designed to be called from a background thread.
    """
    if not cards_data:
        return
        
    def _create_viewer():
        # The CardViewer expects data in the same format as the browser.
        # We'll create placeholder data for the extra columns.
        # Format: (id, question, answer, level, status, due, interval, tags)
        formatted_cards = [
            (
                c.get('id'), 
                c.get('question'), 
                c.get('answer'),
                1, 'new', '', 1, '---' # Placeholder values
            ) for c in cards_data
        ]
        
        # Open the viewer as a Toplevel of the hidden root
        card_viewer_ui.CardViewerWindow(app_state.hidden_root, formatted_cards, 0)

    # Schedule the UI creation to run on the main thread
    if app_state.hidden_root:
        app_state.hidden_root.after(0, _create_viewer)