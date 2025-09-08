# card_viewer_ui.py

import customtkinter as ctk
import tkinter as tk
import paths
import ui_utils

class CardViewerWindow:
    def __init__(self, master, all_cards, start_index):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Card Viewer")
        self.win.geometry("750x600")
        self.win.minsize(500, 400)
        ui_utils.center_window(self.win)

        
        self.win.transient(master)

        self.all_cards = all_cards
        self.current_index = start_index

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)
        self.win.grid_rowconfigure(2, weight=1)

        q_frame = ctk.CTkFrame(self.win, corner_radius=10)
        q_frame.grid(row=0, column=0, padx=15, pady=(15, 5), sticky="nsew")
        q_frame.grid_columnconfigure(0, weight=1)
        q_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(q_frame, text="Question", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")
        
        self.question_text = ctk.CTkTextbox(q_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=16))
        self.question_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")

        separator = ctk.CTkFrame(self.win, height=2)
        separator.grid(row=1, column=0, padx=15, pady=5, sticky="ew")

        a_frame = ctk.CTkFrame(self.win, corner_radius=10)
        a_frame.grid(row=2, column=0, padx=15, pady=(5, 15), sticky="nsew")
        a_frame.grid_columnconfigure(0, weight=1)
        a_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(a_frame, text="Answer", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")
        
        self.answer_text = ctk.CTkTextbox(a_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=14))
        self.answer_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")

        # --- FIX: Use the proven read-only keypress handler from your test ---
        self.question_text.bind("<KeyPress>", self._handle_readonly_keypress)
        self.answer_text.bind("<KeyPress>", self._handle_readonly_keypress)
        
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

    def _handle_readonly_keypress(self, event):
        """
        Allows copy and navigation keys, but blocks any keys that would modify the text.
        This logic is based on your successful test script.
        """
        # Allow Ctrl+C, Ctrl+A, Ctrl+X (standard copy/select operations)
        if event.state & 0x4 and event.keysym.lower() in ('c', 'a', 'x'):
            return

        # Allow all navigation and modifier keys to function normally
        nav_keys = (
            'Left', 'Right', 'Up', 'Down', 'Home', 'End', 'Prior', 'Next', 
            'Control_L', 'Control_R', 'Shift_L', 'Shift_R', 'Alt_L', 'Alt_R'
        )
        if event.keysym in nav_keys:
            return
        
        # If the key is not a recognized navigation or copy command, block it.
        return "break"

    def display_card(self):
        if not self.all_cards or not (0 <= self.current_index < len(self.all_cards)):
            return
        
        card_data = self.all_cards[self.current_index]
        card_id, question, answer = card_data[0], card_data[1], card_data[2]

        # Keep textboxes in "normal" state so they can receive keypress events
        for textbox, content in [(self.question_text, question), (self.answer_text, answer)]:
            textbox.delete("1.0", "end")
            textbox.insert("1.0", content)
        
        self.win.title(f"{paths.APP_NAME} - Card Viewer - ID: {card_id}")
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