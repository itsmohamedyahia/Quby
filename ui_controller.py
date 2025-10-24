# ui_controller.py

import app_state
import dashboard_ui
import settings_ui
import paths
import card_viewer_ui
import manual_add_ui # <-- ADD THIS IMPORT
import free_mode_ui
import free_history_ui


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
        
# --- NEW FUNCTION ---
def open_manual_add_window():
    """Controller function to open or show the manual card entry window."""
    if not (app_state.manual_add_instance and app_state.manual_add_instance.win.winfo_exists()):
        app_state.manual_add_instance = manual_add_ui.ManualAddWindow(app_state.hidden_root)
    else:
        app_state.manual_add_instance.win.lift()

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
                1, 'new', '', 1,
                c.get('tags', '---') # <-- FIX: Use the tags from the data, not a placeholder
            ) for c in cards_data
        ]

        # Open the viewer as a Toplevel of the hidden root
        card_viewer_ui.CardViewerWindow(app_state.hidden_root, formatted_cards, 0)

    # Schedule the UI creation to run on the main thread
    if app_state.hidden_root:
        app_state.hidden_root.after(0, _create_viewer)

def delete_card_and_refresh_browser(card_id):
    """
    Deletes a card from the database and refreshes the browser if it's open.
    """
    import database

    # Delete the card from the database
    database.delete_learning_items_by_ids([card_id])

    # Refresh the browser if it's open
    if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
        app_state.browser_instance.populate_table()

def edit_card_and_refresh_browser(card_id, question, answer, tags):
    """
    Updates a card's content and tags in the database and refreshes the browser if it's open.
    """
    import database

    # Update the card content
    database.update_learning_item_content(card_id, question, answer)

    # Get the snippet_id for this learning item
    snippet_id = database.get_snippet_id_for_learning_item(card_id)

    # Update the tags if snippet_id exists
    if snippet_id:
        database.update_snippet_tags(snippet_id, tags)

    # Refresh the browser if it's open
    if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
        app_state.browser_instance.populate_table()

# --- NEW FUNCTION ---
def add_card_and_refresh_browser(question, answer, tags):
    """
    Adds a new manual card to the database and refreshes the browser if it's open.
    """
    import database

    # Add the card to the database
    database.add_manual_learning_item(question, answer, tags)

    # Refresh the browser if it's open
    if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
        app_state.browser_instance.populate_table()
        
def open_free_mode_window():
    """Controller function to open the free mode entry window."""
    if not (app_state.free_mode_instance and app_state.free_mode_instance.win.winfo_exists()):
        app_state.free_mode_instance = free_mode_ui.FreeModeWindow(app_state.hidden_root)
    else:
        app_state.free_mode_instance.win.lift()

def open_free_history_window():
    """Controller function to open the free mode conversation history."""
    if not (app_state.free_history_instance and app_state.free_history_instance.win.winfo_exists()):
        app_state.free_history_instance = free_history_ui.FreeHistoryWindow(app_state.hidden_root)
    else:
        app_state.free_history_instance.win.lift()