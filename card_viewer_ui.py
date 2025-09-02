# card_viewer_ui.py

import customtkinter as ctk
import tkinter as tk

class CardViewerWindow:
    def __init__(self, master, all_cards, start_index):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Card Viewer")
        # --- CHANGE: Larger default size and now resizable ---
        self.win.geometry("750x600")
        self.win.minsize(500, 400) # Set a reasonable minimum size
        self.win.transient(master)
        self.win.grab_set()

        # --- Data ---
        self.all_cards = all_cards
        self.current_index = start_index

        # --- Layout ---
        self.win.grid_columnconfigure(0, weight=1)
        # --- CHANGE: Allow question and answer frames to expand ---
        self.win.grid_rowconfigure(0, weight=1) # Question
        self.win.grid_rowconfigure(2, weight=1) # Answer

        # --- Question Frame ---
        q_frame = ctk.CTkFrame(self.win, corner_radius=10)
        # --- CHANGE: Adjusted padding for better spacing ---
        q_frame.grid(row=0, column=0, padx=15, pady=(15, 5), sticky="nsew")
        q_frame.grid_columnconfigure(0, weight=1)
        q_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(q_frame, text="Question", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")
        
        self.question_text = ctk.CTkTextbox(q_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=16))
        self.question_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")

        # --- NEW: Separator ---
        separator = ctk.CTkFrame(self.win, height=2)
        separator.grid(row=1, column=0, padx=15, pady=5, sticky="ew")

        # --- Answer Frame ---
        a_frame = ctk.CTkFrame(self.win, corner_radius=10)
        # --- CHANGE: Adjusted padding ---
        a_frame.grid(row=2, column=0, padx=15, pady=(5, 15), sticky="nsew")
        a_frame.grid_columnconfigure(0, weight=1)
        a_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(a_frame, text="Answer", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")
        
        self.answer_text = ctk.CTkTextbox(a_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=14))
        self.answer_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")
        
        # --- Navigation Frame ---
        nav_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        nav_frame.grid(row=3, column=0, padx=15, pady=(0, 10), sticky="ew")
        nav_frame.grid_columnconfigure(1, weight=1)

        self.prev_button = ctk.CTkButton(nav_frame, text="< Previous", width=100, command=self.show_prev_card)
        self.prev_button.grid(row=0, column=0, sticky="w")

        self.position_label = ctk.CTkLabel(nav_frame, text="")
        self.position_label.grid(row=0, column=1, sticky="ew")

        self.next_button = ctk.CTkButton(nav_frame, text="Next >", width=100, command=self.show_next_card)
        self.next_button.grid(row=0, column=2, sticky="e")
        
        self.win.bind("<Left>", lambda e: self.show_prev_card())
        self.win.bind("<Right>", lambda e: self.show_next_card())
        self.win.bind("<Escape>", lambda e: self.win.destroy())

        self.display_card()

    def display_card(self):
        """Updates the UI with the content of the current card."""
        if not self.all_cards or not (0 <= self.current_index < len(self.all_cards)):
            return

        # The card data is passed as a list/tuple from the treeview:
        # (ID, Question, Answer, Level, Status, Due, Interval, Tags)
        card_data = self.all_cards[self.current_index]
        card_id = card_data[0]
        question = card_data[1]
        answer = card_data[2]

        # Use a context manager to temporarily enable the widget for editing
        for textbox, content in [(self.question_text, question), (self.answer_text, answer)]:
            textbox.configure(state="normal")
            textbox.delete("1.0", "end")
            textbox.insert("1.0", content)
            textbox.configure(state="disabled")
        
        self.win.title(f"Card Viewer - ID: {card_id}")
        self.position_label.configure(text=f"{self.current_index + 1} / {len(self.all_cards)}")
        
        self.prev_button.configure(state="normal" if self.current_index > 0 else "disabled")
        self.next_button.configure(state="normal" if self.current_index < len(self.all_cards) - 1 else "disabled")

    def show_prev_card(self):
        if self.current_index > 0:
            self.current_index -= 1
            self.display_card()

    def show_next_card(self):
        if self.current_index < len(self.all_cards) - 1:
            self.current_index += 1
            self.display_card()