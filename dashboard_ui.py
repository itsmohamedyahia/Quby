import customtkinter as ctk
import database
import review_ui
import os # To get ICON_PATH

# We need the icon path from the main script. A bit of a workaround.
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

        # --- Data ---
        self.due_card_count = 0

        # --- Main Layout ---
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # --- Header ---
        header_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        
        header_label = ctk.CTkLabel(header_frame, text="Cognitive Forge", font=ctk.CTkFont(size=24, weight="bold"))
        header_label.pack(side="left")

        # --- Main Content Area ---
        main_frame = ctk.CTkFrame(self.root)
        main_frame.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        main_frame.grid_columnconfigure(0, weight=1)
        
        # --- Review Section ---
        review_frame = ctk.CTkFrame(main_frame)
        review_frame.pack(pady=20, padx=20, fill="x")
        review_frame.grid_columnconfigure(1, weight=1)
        
        self.review_label = ctk.CTkLabel(review_frame, text="Loading review stats...", anchor="w", font=ctk.CTkFont(size=14))
        self.review_label.grid(row=0, column=0, columnspan=2, padx=10, pady=(10,5), sticky="w")
        
        self.review_button = ctk.CTkButton(review_frame, text="Start Review Session", height=40, font=ctk.CTkFont(size=14), command=self.open_review_window)
        self.review_button.grid(row=1, column=0, padx=10, pady=(5, 10))

        # --- Future Sections ---
        # We can add more frames here for "Browse Snippets", "Statistics", etc.
        
        self.update_stats()

    def update_stats(self):
        """Fetches the latest stats from the database and updates the UI."""
        # We'll need a new DB function for this
        try:
            self.due_card_count = database.get_due_card_count()
            self.review_label.configure(text=f"You have {self.due_card_count} cards due for review.")
            if self.due_card_count == 0:
                self.review_button.configure(state="disabled")
            else:
                self.review_button.configure(state="normal")
        except Exception as e:
            print(f"Error updating stats: {e}")
            self.review_label.configure(text="Could not load review stats.")


    def open_review_window(self):
        """Launches the SRS review window."""
        self.root.withdraw() # Hide dashboard
        review_win_instance = review_ui.ReviewWindow(self.root)
        self.root.wait_window(review_win_instance.win)
        self.update_stats() # Update stats after review session
        self.root.deiconify() # Show dashboard again

    def close(self):
        # We don't want to quit the whole app, just hide the dashboard
        self.root.withdraw()

    def show(self):
        """Brings the dashboard to the front."""
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()