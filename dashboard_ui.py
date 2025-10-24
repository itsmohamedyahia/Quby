# dashboard_ui.py

import customtkinter as ctk
import database
import review_setup_ui
import os
import app_state
import browser_ui
import paths
import tkinter as tk
from app_logic import trigger_capture
import ui_utils
import ui_controller

ICON_PATH = "" 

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
        main_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)
        
        review_frame = ctk.CTkFrame(main_frame)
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

        # --- NEW: Free Mode History Button ---
        self.history_button = ctk.CTkButton(main_frame, text="History", height=40, font=ctk.CTkFont(size=14), command=ui_controller.open_free_history_window)
        self.history_button.grid(row=1, column=2, padx=5, pady=10, sticky="ew")

        self.capture_button = ctk.CTkButton(main_frame, text="Capture", height=40, font=ctk.CTkFont(size=14), command=lambda: trigger_capture(is_manual_open=True))
        self.capture_button.grid(row=1, column=3, padx=(5, 20), pady=10, sticky="ew")
        
        self.status_bar = ctk.CTkLabel(self.root, text="", anchor="w", font=ctk.CTkFont(size=12))
        self.status_bar.grid(row=2, column=0, padx=20, pady=(5, 10), sticky="ew")
        
        self.update_stats()

    def update_stats(self):
        try:
            if not self.root.winfo_exists():
                return
        except tk.TclError:
            return
            
        try:
            due_card_count = database.get_due_card_count()
            self.review_label.configure(text=f"You have {due_card_count} cards due for review.")
            self.review_button.configure(state="normal" if due_card_count > 0 else "disabled")
        except Exception as e:
            if self.root.winfo_exists():
                print(f"Error updating stats: {e}")
                self.review_label.configure(text="Could not load review stats.")

    def update_status(self, message):
        try:
            if self.root.winfo_exists():
                self.status_bar.configure(text=message)
                self.root.update_idletasks()
        except tk.TclError:
            pass

    def open_browser_window(self):
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            app_state.browser_instance.win.lift()
            app_state.browser_instance.win.focus_force()
            app_state.browser_instance.win.attributes("-topmost", True)
            app_state.browser_instance.win.after(100, lambda: app_state.browser_instance.win.attributes("-topmost", False))
        else:
            app_state.browser_instance = browser_ui.Browser_UI(self.root)

    def open_review_window(self):
        self.root.withdraw()
        review_setup_ui.ReviewSetupWindow(master=self.root, on_close_callback=self.show_dashboard_again)

    def show_dashboard_again(self):
        self.update_stats()
        self.root.deiconify()
    
    def close(self):
        self.root.withdraw()
        self.check_and_minimize_to_tray()

    def show(self):
        self.update_stats()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def check_and_minimize_to_tray(self):
        # ... (implementation is unchanged)
        windows_open = False
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists(): windows_open = True
        if app_state.settings_window and app_state.settings_window.win.winfo_exists(): windows_open = True
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists(): windows_open = True
        if app_state.app_instance and hasattr(app_state.app_instance, 'root') and app_state.app_instance.root.winfo_exists(): windows_open = True
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")