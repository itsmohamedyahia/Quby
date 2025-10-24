import customtkinter as ctk
import database
import review_ui
import os
import app_state
import browser_ui
import paths
import tkinter as tk
# --- FIX: Import functions from their new, correct locations ---
from app_logic import trigger_capture
import ui_utils
import ui_controller # <-- ADD THIS IMPORT
import review_setup_ui

ICON_PATH = "" 

# In dashboard_ui.py

class DashboardWindow:
    def __init__(self, master, settings_callback):
        self.root = ctk.CTkToplevel(master)
        self.root.title(f"{paths.APP_NAME} - Dashboard")
        if ICON_PATH and os.path.exists(ICON_PATH):
            try: self.root.iconbitmap(ICON_PATH)
            except Exception: pass
            
        ui_utils.center_window(self.root, 600, 450)

        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        header_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        
        header_label = ctk.CTkLabel(header_frame, text=paths.APP_NAME, font=ctk.CTkFont(size=24, weight="bold"))
        header_label.pack(side="left", expand=True)

        self.settings_button = ctk.CTkButton(header_frame, text="Settings", width=100, command=settings_callback)
        self.settings_button.pack(side="right")

        main_frame = ctk.CTkFrame(self.root)
        main_frame.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        # --- CHANGE: Adjusted grid to allow for FOUR buttons ---
        main_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)
        
        review_frame = ctk.CTkFrame(main_frame)
        # --- CHANGE: Span all three columns ---
        review_frame.grid(row=0, column=0, columnspan=4, pady=(20,10), padx=20, sticky="ew")
        self.review_label = ctk.CTkLabel(review_frame, text="Loading review stats...", anchor="w", font=ctk.CTkFont(size=14))
        self.review_label.pack(padx=10, pady=(10,5), anchor="w")
        self.review_button = ctk.CTkButton(review_frame, text="Start Review Session", height=40, font=ctk.CTkFont(size=14), command=self.open_review_window)
        self.review_button.pack(fill="x", expand=True, padx=10, pady=(5, 10))

        # --- Button Row ---
        self.add_card_button = ctk.CTkButton(main_frame, text="New Card", height=40, font=ctk.CTkFont(size=14), command=ui_controller.open_manual_add_window)
        self.add_card_button.grid(row=1, column=0, padx=(20, 5), pady=10, sticky="ew")
        
        self.browse_button = ctk.CTkButton(main_frame, text="Browse", height=40, font=ctk.CTkFont(size=14), command=self.open_browser_window)
        self.browse_button.grid(row=1, column=1, padx=5, pady=10, sticky="ew")

        self.capture_button = ctk.CTkButton(main_frame, text="Capture", height=40, font=ctk.CTkFont(size=14), command=lambda: trigger_capture(is_manual_open=True))
        self.capture_button.grid(row=1, column=2, padx=5, pady=10, sticky="ew")
        
        # --- NEW FREE MODE BUTTON ---
        self.free_mode_button = ctk.CTkButton(main_frame, text="Free Mode", height=40, font=ctk.CTkFont(size=14), command=ui_controller.open_free_mode_window)
        self.free_mode_button.grid(row=1, column=3, padx=(5, 20), pady=10, sticky="ew")
        
        self.status_bar = ctk.CTkLabel(self.root, text="", anchor="w", font=ctk.CTkFont(size=12))
        self.status_bar.grid(row=2, column=0, padx=20, pady=(5, 10), sticky="ew")
        
        self.update_stats()

    def update_stats(self):
        """Fetches the latest stats from the database and updates the UI."""
        # --- BUG FIX: Add a safety check to ensure the window still exists ---
        try:
            # winfo_exists() is the canonical way to check if a widget is alive.
            if not self.root.winfo_exists():
                return # Stop the function if the window has been destroyed.
        except tk.TclError:
            return # The widget is already gone
        # --- END BUG FIX ---
            
        try:
            due_card_count = database.get_due_card_count()
            self.review_label.configure(text=f"You have {due_card_count} cards due for review.")
            self.review_button.configure(state="normal" if due_card_count > 0 else "disabled")
        except Exception as e:
            # Also check here in case the error happens during the database call
            if self.root.winfo_exists():
                print(f"Error updating stats: {e}")
                self.review_label.configure(text="Could not load review stats.")

    def update_status(self, message):
        try:
            if self.root.winfo_exists():
                self.status_bar.configure(text=message)
                self.root.update_idletasks()
        except tk.TclError:
            pass # Ignore if window is destroyed

    def open_browser_window(self):
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            # Browser window already exists, bring it to front
            app_state.browser_instance.win.lift()
            app_state.browser_instance.win.focus_force()
            app_state.browser_instance.win.attributes("-topmost", True)
            app_state.browser_instance.win.after(100, lambda: app_state.browser_instance.win.attributes("-topmost", False))
        else:
            # Create new browser window
            app_state.browser_instance = browser_ui.Browser_UI(self.root)
            self.root.wait_window(app_state.browser_instance.win)
            app_state.browser_instance = None
            # The update_stats call is now safe because of the check inside it.
            self.update_stats()

    def open_review_window(self):
        self.root.withdraw()
        review_setup_ui.ReviewSetupWindow(master=self.root, on_close_callback=self.show_dashboard_again)

    def show_dashboard_again(self):
        self.update_stats()
        self.root.deiconify()
    
    def close(self):
        self.root.withdraw()

        # Check if all windows are closed and minimize to tray if so
        self.check_and_minimize_to_tray()

    def show(self):
        self.update_stats()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def check_and_minimize_to_tray(self):
        """Check if all windows are closed and minimize to tray if so."""
        # Check if any windows are still open
        windows_open = False

        # Check dashboard
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
            windows_open = True

        # Check settings window
        if app_state.settings_window and app_state.settings_window.win.winfo_exists():
            windows_open = True

        # Check browser window
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            windows_open = True

        # Check app instance (capture window)
        if app_state.app_instance and hasattr(app_state.app_instance, 'win') and app_state.app_instance.win.winfo_exists():
            windows_open = True

        # If no windows are open, the app will remain running in the system tray
        # The tray icon is already created and running
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")