# review_ui.py

import customtkinter as ctk
import database
import ai_processor
from config_manager import SETTINGS # Import SETTINGS
import ui_utils

class ReviewWindow:
    def __init__(self, master, on_back_callback=None):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Cognitive Forge - Review")
        self.win.geometry("700x550")
        ui_utils.center_window(self.win)

        
        self.on_back_callback = on_back_callback
        
        # Closing with the "X" button just closes this window.
        self.win.protocol("WM_DELETE_WINDOW", self.close_just_window)
        self.win.grab_set()

        self.due_cards = []
        self.current_card_index = -1
        self.current_card = None

        # --- Main Layout ---
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(1, weight=1)

        # --- Header with "Back to Dashboard" Button ---
        header_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(10, 0), sticky="ew")
        
        # This button explicitly triggers the callback to show the dashboard
        back_button = ctk.CTkButton(header_frame, text="< Back to Dashboard", width=120, command=self.go_back_to_dashboard)
        back_button.pack(side="left")

        # --- Main Content Frame (for Q&A) ---
        self.main_frame = ctk.CTkFrame(self.win)
        self.main_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        # --- UI Widgets ---
        self.question_label = ctk.CTkLabel(self.main_frame, text="Loading...", font=ctk.CTkFont(size=20), wraplength=600, justify="left", anchor="nw")
        self.question_label.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")

        self.answer_label = ctk.CTkLabel(self.main_frame, text="", font=ctk.CTkFont(size=16), wraplength=600, fg_color=("gray85", "gray17"), justify="left", anchor="nw")
        self.separator = ctk.CTkFrame(self.main_frame, height=2, fg_color="gray")
        self.controls_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.controls_frame.grid(row=2, column=0, padx=20, pady=20, sticky="ew")

        self.show_answer_button = ctk.CTkButton(self.controls_frame, text="Show Answer", command=self.show_answer)
        
        self.feedback_frame = ctk.CTkFrame(self.controls_frame, fg_color="transparent")
        self.controls_frame.grid_columnconfigure(0, weight=1)
        self.feedback_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.again_btn = ctk.CTkButton(self.feedback_frame, text="Again (<10m)", fg_color="#D32F2F", hover_color="#B71C1C", command=lambda: self.process_feedback(1))
        self.hard_btn = ctk.CTkButton(self.feedback_frame, text="Hard", fg_color="#F57C00", hover_color="#E65100", command=lambda: self.process_feedback(2))
        self.good_btn = ctk.CTkButton(self.feedback_frame, text="Good", fg_color="#388E3C", hover_color="#1B5E20", command=lambda: self.process_feedback(3))
        self.easy_btn = ctk.CTkButton(self.feedback_frame, text="Easy", fg_color="#1976D2", hover_color="#0D47A1", command=lambda: self.process_feedback(4))
        
        self.again_btn.grid(row=0, column=0, padx=5, sticky="ew")
        self.hard_btn.grid(row=0, column=1, padx=5, sticky="ew")
        self.good_btn.grid(row=0, column=2, padx=5, sticky="ew")
        self.easy_btn.grid(row=0, column=3, padx=5, sticky="ew")
        
        self.load_due_cards()
        self.next_card()

    def load_due_cards(self):
        """Fetch due cards from the database using the chosen sort order."""
        # --- CHANGE: Pass the sort order from settings to the DB function ---
        sort_order = SETTINGS.get("review_sort_order", "Due First")
        self.due_cards = database.get_due_learning_items(limit=20, sort_by=sort_order)
        self.current_card_index = -1

    def next_card(self):
        self.current_card_index += 1
        if self.current_card_index >= len(self.due_cards):
            self.display_finished()
            return
        self.current_card = self.due_cards[self.current_card_index]
        self.question_label.configure(text=self.current_card['question'])
        self.show_question_view()

    def show_question_view(self):
        self.answer_label.grid_forget()
        self.separator.grid_forget()
        self.feedback_frame.grid_forget()
        self.show_answer_button.grid(row=0, column=0, pady=10)

    def show_answer(self):
        self.answer_label.configure(text=self.current_card['answer'])
        self.answer_label.grid(row=1, column=0, padx=20, pady=10, sticky="ew")
        self.separator.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="sew")
        self.show_answer_button.grid_forget()
        self.feedback_frame.grid(row=0, column=0, sticky="ew")

    def process_feedback(self, rating):
        if self.current_card:
            ai_processor.update_learning_item_srs(self.current_card['id'], rating)
        self.next_card()

    def display_finished(self):
        self.question_label.configure(text="Review session complete! 🎉")
        self.answer_label.grid_forget()
        self.separator.grid_forget()
        self.controls_frame.grid_forget()
        
        # The "Back to Dashboard" button is still visible, but we can add an explicit "Finish" button
        # that does the same thing for user clarity.
        finish_button = ctk.CTkButton(self.main_frame, text="Finish Session", command=self.go_back_to_dashboard)
        finish_button.grid(row=2, column=0, pady=20)

    def go_back_to_dashboard(self):
        """Closes this window and calls the callback to show the dashboard."""
        if self.on_back_callback:
            self.on_back_callback()
        self.win.destroy()

    def close_just_window(self):
        """Closes only this window, without triggering the dashboard to reappear."""
        self.win.destroy()