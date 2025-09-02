import customtkinter as ctk
import database
import review_ui
import os
import ai_processor
import browser_ui
import main_app # Import to modify the global instance tracker

ICON_PATH = "" 

class DashboardWindow:
    def __init__(self, master):
        self.root = ctk.CTkToplevel(master)
        self.root.title("Cognitive Forge - Dashboard")
        if ICON_PATH and os.path.exists(ICON_PATH):
            try: self.root.iconbitmap(ICON_PATH)
            except Exception: pass
            
        self.root.geometry("600x400")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.due_card_count = 0
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        header_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        
        header_label = ctk.CTkLabel(header_frame, text="Cognitive Forge", font=ctk.CTkFont(size=24, weight="bold"))
        header_label.pack(side="left")

        main_frame = ctk.CTkFrame(self.root)
        main_frame.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        main_frame.grid_columnconfigure(0, weight=1)
        
        review_frame = ctk.CTkFrame(main_frame)
        review_frame.pack(pady=20, padx=20, fill="x")
        
        self.review_label = ctk.CTkLabel(review_frame, text="Loading review stats...", anchor="w", font=ctk.CTkFont(size=14))
        self.review_label.grid(row=0, column=0, columnspan=2, padx=10, pady=(10,5), sticky="w")
        
        review_frame.grid_columnconfigure((0,1), weight=1)

        self.review_button = ctk.CTkButton(review_frame, text="Start Review Session", height=40, font=ctk.CTkFont(size=14), command=self.open_review_window)
        self.review_button.grid(row=1, column=0, padx=10, pady=(5, 10), sticky="ew")

        self.browse_button = ctk.CTkButton(review_frame, text="Browse Knowledge", height=40, font=ctk.CTkFont(size=14), command=self.open_browser_window)
        self.browse_button.grid(row=1, column=1, padx=10, pady=(5, 10), sticky="ew")

        self.status_bar = ctk.CTkLabel(self.root, text="Ready.", anchor="w", font=ctk.CTkFont(size=12))
        self.status_bar.grid(row=2, column=0, padx=20, pady=(5, 10), sticky="ew")
        
        self.update_stats()

    def update_status(self, message):
        """Public method to update the status bar text."""
        self.status_bar.configure(text=message)
        self.root.update_idletasks() # Force UI to refresh immediately
        
    def update_stats(self):
        try:
            self.due_card_count = database.get_due_card_count()
            self.review_label.configure(text=f"You have {self.due_card_count} cards due for review.")
            self.review_button.configure(state="normal" if self.due_card_count > 0 else "disabled")
        except Exception as e:
            print(f"Error updating stats: {e}")
            self.review_label.configure(text="Could not load review stats.")

    def open_browser_window(self):
        # IMPROVEMENT: Track the browser instance for theme updates
        if not (main_app.browser_instance and main_app.browser_instance.win.winfo_exists()):
             main_app.browser_instance = browser_ui.Browser_UI(self.root)
             self.root.wait_window(main_app.browser_instance.win)
             main_app.browser_instance = None # Clear when closed
        self.update_stats() 
    
    def open_review_window(self):
        self.root.withdraw()
        review_win_instance = review_ui.ReviewWindow(self.root)
        self.root.wait_window(review_win_instance.win)
        self.update_stats()
        self.root.deiconify()
    
    def close(self):
        self.root.withdraw()

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()