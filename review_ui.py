# In review_ui.py

import customtkinter as ctk
import database
import ai_processor # For updating SRS items

class ReviewWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Cognitive Forge - Review")
        self.win.geometry("700x500")
        
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.grab_set() # Modal window

        # --- Data ---
        self.due_cards = []
        self.current_card_index = -1
        self.current_card = None

        # --- UI Widgets ---
        self.main_frame = ctk.CTkFrame(self.win)
        self.main_frame.pack(padx=20, pady=20, fill="both", expand=True)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(1, weight=1) # Question Row is the main expanding element

        # --- NEW: Header with Back Button ---
        header_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=10, pady=(0, 10), sticky="ew")
        
        back_button = ctk.CTkButton(header_frame, text="< Back to Dashboard", width=120, command=self.close)
        back_button.pack(side="left")

        # --- Question Display ---
        self.question_label = ctk.CTkLabel(self.main_frame, text="Loading...", font=ctk.CTkFont(size=20), wraplength=600)
        self.question_label.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")

        # --- Answer Display (initially hidden) ---
        self.answer_label = ctk.CTkLabel(self.main_frame, text="", font=ctk.CTkFont(size=16), wraplength=600, fg_color=("gray85", "gray17"))
        
        # --- Separator ---
        self.separator = ctk.CTkFrame(self.main_frame, height=2, fg_color="gray")

        # --- Control Frame (for buttons) ---
        self.controls_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.controls_frame.grid(row=3, column=0, padx=20, pady=20, sticky="ew")

        # --- State 1: Show Answer Button ---
        self.show_answer_button = ctk.CTkButton(self.controls_frame, text="Show Answer", command=self.show_answer)
        
        # --- State 2: Feedback Buttons ---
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
        """Fetch due cards from the database."""
        self.due_cards = database.get_due_learning_items(limit=20)
        self.current_card_index = -1

    def next_card(self):
        """Display the next card or finish the session."""
        self.current_card_index += 1
        if self.current_card_index >= len(self.due_cards):
            self.display_finished()
            return
        
        self.current_card = self.due_cards[self.current_card_index]
        self.question_label.configure(text=self.current_card['question'])
        self.show_question_view()

    def show_question_view(self):
        """Configure UI to show only the question and 'Show Answer' button."""
        self.answer_label.grid_forget()
        self.separator.grid_forget()
        self.feedback_frame.grid_forget()
        self.show_answer_button.grid(row=0, column=0, pady=10)

    def show_answer(self):
        """Reveal the answer and the feedback buttons."""
        self.answer_label.configure(text=self.current_card['answer'])
        
        self.answer_label.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        self.separator.grid(row=2, column=0, padx=20, pady=(0, 10), sticky="sew")

        self.show_answer_button.grid_forget()
        self.feedback_frame.grid(row=0, column=0, sticky="ew")

    def process_feedback(self, rating):
        """Update the card's SRS data and move to the next card."""
        if self.current_card:
            ai_processor.update_learning_item_srs(self.current_card['id'], rating)
        
        self.next_card()

    def display_finished(self):
        """Show the "session complete" message."""
        self.question_label.configure(text="Review session complete! 🎉")
        self.answer_label.grid_forget()
        self.separator.grid_forget()
        self.controls_frame.grid_forget()
        # The "Back to Dashboard" button is still visible, serving as the primary way out.
        # We can add an additional, centered "Finish" button for clarity.
        close_btn = ctk.CTkButton(self.main_frame, text="Finish Session", command=self.close)
        close_btn.grid(row=3, column=0, pady=20)

    def close(self):
        """Closes the review window, allowing the dashboard to reappear."""
        self.win.destroy()