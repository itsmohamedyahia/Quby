import tkinter as tk
import keyboard
import app_state
import config_manager
import database
import paths
import app_logic
import tray_icon_manager
import ai_processor
import ui_controller 

def update_status_bar(message):
    """Global callback to update the dashboard status bar if it's open."""
    if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
        app_state.dashboard_instance.update_status(message)
    print(f"[Status] {message}")

def initialize_app():
    """Create the main window and connect all the modules."""
    app_state.hidden_root = tk.Tk()
    app_state.hidden_root.withdraw()

    ai_processor.status_callback = update_status_bar
    ai_processor.post_capture_callback = ui_controller.open_card_viewer_with_data

    config_manager.load_all_configs()
    database.create_tables()
    app_logic.register_hotkeys()
    tray_icon_manager.create_tray_icon()

    # Open dashboard on startup to show taskbar icon
    ui_controller.open_dashboard()

def main():
    """Main execution block."""
    initialize_app()
    # --- CHANGE: Use the constant for the startup message ---
    print(f"{paths.APP_NAME} is running. Use tray icon or hotkeys.")
    app_state.hidden_root.mainloop()
    # --- Cleanup ---
    if app_state.tray_icon:
        app_state.tray_icon.stop()
    keyboard.unhook_all()
    # --- CHANGE: Use the constant for the shutdown message ---
    print(f"{paths.APP_NAME} has shut down.")

if __name__ == "__main__":
    main()
