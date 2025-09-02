import threading
try:
    from PIL import Image, ImageDraw
    import pystray
except ImportError:
    Image = None; pystray = None
import app_state
import paths
from config_manager import SETTINGS, save_settings, apply_ui_theme
from app_logic import trigger_capture, toggle_no_gui_setting
# --- FIX: Import the controller functions from the new ui_controller module ---
from ui_controller import open_dashboard, open_settings_window

class TrayIconWrapper:
    def __init__(self, icon_obj):
        self.icon = icon_obj

    def update_menu(self):
        no_gui_text = "Disable No-GUI for Captures" if SETTINGS["no_gui_in_learned_mode"] else "Enable No-GUI for Captures"
        theme_text = "Switch to Light Theme" if SETTINGS.get("ui_theme", "dark") == "dark" else "Switch to Dark Theme"
        
        # --- BUG FIX: Set default=True on the Dashboard MenuItem ---
        self.icon.menu = pystray.Menu(
            pystray.MenuItem(
                "Dashboard", 
                lambda: app_state.hidden_root.after(0, open_dashboard), 
                default=True  # This makes it the action for left-click/double-click
            ),
            pystray.MenuItem("Capture Editor", lambda: app_state.hidden_root.after(0, trigger_capture, True)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(theme_text, lambda: app_state.hidden_root.after(0, toggle_theme_setting)),
            pystray.MenuItem(no_gui_text, lambda: app_state.hidden_root.after(0, toggle_no_gui_setting)),
            pystray.MenuItem("Settings...", lambda: app_state.hidden_root.after(0, open_settings_window)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", self.stop)
        )
        # --- END BUG FIX ---

    def stop(self):
        """Forcefully closes all open windows and quits the application."""
        print("Shutdown initiated from tray icon.")
        self.icon.stop()
        
        # --- CHANGE: Force-close all known windows ---
        # Schedule the destruction on the main thread
        if app_state.hidden_root:
            app_state.hidden_root.after(0, self.destroy_all_windows)

    def destroy_all_windows(self):
        """Helper to destroy all windows before quitting."""
        for window_instance in [app_state.dashboard_instance, app_state.settings_window, app_state.browser_instance, app_state.app_instance]:
            if window_instance:
                # Find the actual tk/ctk window widget
                window_widget = getattr(window_instance, 'root', getattr(window_instance, 'win', None))
                if window_widget and window_widget.winfo_exists():
                    try:
                        window_widget.destroy()
                    except:
                        pass
        # After destroying windows, quit the main loop
        app_state.hidden_root.quit()

def toggle_theme_setting():
    SETTINGS["ui_theme"] = "light" if SETTINGS.get("ui_theme", "dark") == "dark" else "dark"
    save_settings()
    apply_ui_theme()
    if app_state.tray_icon:
        app_state.tray_icon.update_menu()

def create_tray_icon():
    global tray_icon
    if pystray is None or Image is None:
        return

    print("Attempting to create tray icon...")

    try:
        # --- FIX: Use the imported paths.ICON_PATH ---
        img = Image.open(paths.ICON_PATH)
    except Exception as e:
        # --- FIX: Use the imported paths.ICON_PATH ---
        print(f"Could not load icon file '{paths.ICON_PATH}': {e}. Using default.")
        img = Image.new('RGB', (64, 64), color='black')
        d = ImageDraw.Draw(img)
        d.text((10, 10), "CF", fill='white')

    icon = pystray.Icon(paths.APP_NAME.lower(), img, paths.APP_NAME)
    app_state.tray_icon = TrayIconWrapper(icon)
    app_state.tray_icon.update_menu()

    # The setup function for pystray runs in the icon's own thread.
    # We must schedule the GUI action on the main Tkinter thread using `after`.
    def setup(icon):
        icon.visible = True
        icon.activate = lambda: app_state.hidden_root.after(0, open_dashboard)

    threading.Thread(target=icon.run, args=(setup,), daemon=True).start()
    print("Tray icon thread started.")