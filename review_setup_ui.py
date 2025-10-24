# review_setup_ui.py

import customtkinter as ctk
from tkcalendar import DateEntry
from tkinter import messagebox
import datetime
import database
import review_ui
import ui_utils
from config_manager import SETTINGS

class ReviewSetupWindow:
    def __init__(self, master, on_close_callback):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Review Setup")
        ui_utils.center_window(self.win, 450, 400)
        self.win.transient(master)
        self.win.grab_set()

        self.master = master
        self.on_close_callback = on_close_callback
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self.win.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.win, text="Start a Review Session", font=ctk.CTkFont(size=18, weight="bold")).grid(
            row=0, column=0, pady=(20, 10))

        ctk.CTkButton(self.win, text="Review All Due Cards", height=40, command=self.start_review_all_due).grid(
            row=1, column=0, padx=30, pady=10, sticky="ew")

        tags_frame = ctk.CTkFrame(self.win)
        tags_frame.grid(row=2, column=0, padx=30, pady=10, sticky="ew")
        tags_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(tags_frame, text="Filter by Tags (comma-separated):").grid(row=0, column=0, padx=10, pady=(10, 5), sticky="w")
        self.tags_entry = ctk.CTkEntry(tags_frame, placeholder_text="e.g., python, history")
        self.tags_entry.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        ctk.CTkButton(tags_frame, text="Review by Tags", command=self.start_review_by_tags).grid(
            row=2, column=0, padx=10, pady=(0, 10))

        date_frame = ctk.CTkFrame(self.win)
        date_frame.grid(row=3, column=0, padx=30, pady=10, sticky="ew")
        date_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(date_frame, text="Filter by Creation Date:").grid(row=0, column=0, columnspan=2, padx=10, pady=(10, 5), sticky="w")
        ctk.CTkLabel(date_frame, text="From:").grid(row=1, column=0, padx=(10, 5), pady=5, sticky="w")
        self.from_date_entry = DateEntry(date_frame, width=12, background='darkblue', foreground='white', borderwidth=2)
        self.from_date_entry.grid(row=1, column=1, padx=(0, 10), pady=5, sticky="ew")

        ctk.CTkLabel(date_frame, text="To:").grid(row=2, column=0, padx=(10, 5), pady=5, sticky="w")
        self.to_date_entry = DateEntry(date_frame, width=12, background='darkblue', foreground='white', borderwidth=2)
        self.to_date_entry.grid(row=2, column=1, padx=(0, 10), pady=5, sticky="ew")
        ctk.CTkButton(date_frame, text="Review by Date", command=self.start_review_by_date).grid(
            row=3, column=0, columnspan=2, padx=10, pady=10)

    # --- THIS METHOD IS CORRECTED ---
    def _start_review_session(self, cards):
        if not cards:
            messagebox.showinfo("No Cards Found", "No cards matched your filter criteria.", parent=self.win)
            return

        # Create the new window. It will initialize and grab focus.
        review_ui.ReviewWindow(master=self.master, on_back_callback=self.on_close_callback, initial_cards=cards)
        
        # Schedule the closing of THIS window after a short delay.
        # This prevents the race condition and allows the new window to take focus smoothly.
        self.win.after(50, self.close)

    def start_review_all_due(self):
        sort_order = SETTINGS.get("review_sort_order", "Due First")
        cards = database.get_due_learning_items(limit=100, sort_by=sort_order)
        self._start_review_session(cards)

    def start_review_by_tags(self):
        tags_str = self.tags_entry.get().strip()
        if not tags_str:
            messagebox.showwarning("Input Needed", "Please enter at least one tag.", parent=self.win)
            return
        tags_list = [tag.strip() for tag in tags_str.split(',') if tag.strip()]
        cards = database.get_learning_items_by_tags(tags_list)
        self._start_review_session(cards)

    def start_review_by_date(self):
        from_date = self.from_date_entry.get_date()
        to_date = self.to_date_entry.get_date()
        cards = database.get_learning_items_by_creation_date(from_date, to_date)
        self._start_review_session(cards)

    def close(self):
        self.win.destroy()