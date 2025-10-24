# card_viewer_ui.py

import customtkinter as ctk
import tkinter as tk
import paths
import ui_utils
import ui_controller
import database

class CardViewerWindow:
    def __init__(self, master, all_cards, start_index):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Card Viewer")
        ui_utils.center_window(self.win, 800, 700)
        self.win.resizable(True, True)

        
        self.win.transient(master)

        self.all_cards = all_cards
        self.current_index = start_index

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)  # Header
        self.win.grid_rowconfigure(1, weight=1)  # Question
        self.win.grid_rowconfigure(3, weight=1)  # Answer
        self.win.grid_rowconfigure(5, weight=1)  # Tags

        # Header frame with action buttons
        header_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=15, pady=(15, 5), sticky="ew")

        # Action buttons frame (right side)
        action_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        action_frame.pack(side="right")

        # Delete button
        self.delete_button = ctk.CTkButton(action_frame, text="Delete", fg_color="#B71C1C", hover_color="#8B0000", command=self.delete_current_card)
        self.delete_button.pack(side="right", padx=(5, 0))

        # Edit button
        self.edit_button = ctk.CTkButton(action_frame, text="Edit", command=self.start_edit_mode)
        self.edit_button.pack(side="right", padx=(5, 0))

        # Confirm edit button (initially hidden)
        self.confirm_edit_button = ctk.CTkButton(action_frame, text="✓", width=40, fg_color="#4CAF50", hover_color="#45a049", command=self.confirm_edit)
        self.confirm_edit_button.pack(side="right", padx=(5, 0))
        self.confirm_edit_button.pack_forget()  # Hide initially

        # Question frame
        q_frame = ctk.CTkFrame(self.win, corner_radius=10)
        q_frame.grid(row=1, column=0, padx=15, pady=(5, 5), sticky="nsew")
        q_frame.grid_columnconfigure(0, weight=1)
        q_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(q_frame, text="Question", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")

        self.question_text = ctk.CTkTextbox(q_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=16))
        self.question_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")

        separator1 = ctk.CTkFrame(self.win, height=2)
        separator1.grid(row=2, column=0, padx=15, pady=5, sticky="ew")

        a_frame = ctk.CTkFrame(self.win, corner_radius=10)
        a_frame.grid(row=3, column=0, padx=15, pady=(5, 5), sticky="nsew")
        a_frame.grid_columnconfigure(0, weight=1)
        a_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(a_frame, text="Answer", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")

        self.answer_text = ctk.CTkTextbox(a_frame, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=14))
        self.answer_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="nsew")

        separator2 = ctk.CTkFrame(self.win, height=2)
        separator2.grid(row=4, column=0, padx=15, pady=5, sticky="ew")

        # Tags frame
        t_frame = ctk.CTkFrame(self.win, corner_radius=10)
        t_frame.grid(row=5, column=0, padx=15, pady=(5, 15), sticky="nsew")
        t_frame.grid_columnconfigure(0, weight=1)
        t_frame.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(t_frame, text="Tags", font=ctk.CTkFont(size=12, slant="italic"), text_color="gray").grid(row=0, column=0, padx=10, pady=(5,0), sticky="w")

        self.tags_text = ctk.CTkTextbox(t_frame, wrap="word", activate_scrollbars=False, font=ctk.CTkFont(size=12), height=40)
        self.tags_text.grid(row=1, column=0, padx=10, pady=(0,10), sticky="ew")

        # --- FIX: Use the proven read-only keypress handler from your test ---
        self.question_text.bind("<KeyPress>", self._handle_readonly_keypress)
        self.answer_text.bind("<KeyPress>", self._handle_readonly_keypress)
        self.tags_text.bind("<KeyPress>", self._handle_readonly_keypress)

        nav_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        nav_frame.grid(row=6, column=0, padx=15, pady=(0, 10), sticky="ew")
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
        self.win.bind("<Delete>", lambda e: self.delete_current_card())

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
        card_id, question, answer, level, status, due, interval, tags = card_data

        # --- CHANGE: Apply BiDi processing for display ---
        display_question = ui_utils.process_bidi_text(question)
        display_answer = ui_utils.process_bidi_text(answer)

        # Update textboxes
        self.question_text.configure(state="normal")
        self.question_text.delete("1.0", "end")
        self.question_text.insert("1.0", display_question)
        self.question_text.configure(state="disabled")

        self.answer_text.configure(state="normal")
        self.answer_text.delete("1.0", "end")
        self.answer_text.insert("1.0", display_answer)
        self.answer_text.configure(state="disabled")

        self.tags_text.configure(state="normal")
        self.tags_text.delete("1.0", "end")
        self.tags_text.insert("1.0", tags or "")
        self.tags_text.configure(state="disabled")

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

    def delete_current_card(self):
        """Deletes the current card after confirmation."""
        if not self.all_cards or not (0 <= self.current_index < len(self.all_cards)):
            return

        card_data = self.all_cards[self.current_index]
        card_id = card_data[0]

        # Create confirmation dialog
        dialog = ctk.CTkToplevel(self.win)
        dialog.title("Confirm Deletion")
        dialog.geometry("300x150")
        dialog.transient(self.win)
        dialog.grab_set()
        ui_utils.center_window(dialog)

        label = ctk.CTkLabel(dialog, text="Are you sure you want to delete this card?", font=ctk.CTkFont(size=14))
        label.pack(pady=20)

        def confirm_delete():
            # Delete the card from the database and refresh browser
            ui_controller.delete_card_and_refresh_browser(card_id)

            # Remove the card from the current all_cards list
            if 0 <= self.current_index < len(self.all_cards):
                self.all_cards.pop(self.current_index)

                # Adjust index if we removed the last card
                if self.current_index >= len(self.all_cards):
                    self.current_index = max(0, len(self.all_cards) - 1)

            dialog.destroy()
            self.display_card()

        def cancel_delete():
            dialog.destroy()

        button_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        button_frame.pack(pady=10)

        cancel_btn = ctk.CTkButton(button_frame, text="Cancel", command=cancel_delete)
        cancel_btn.pack(side="left", padx=10)

        delete_btn = ctk.CTkButton(button_frame, text="Delete", fg_color="#B71C1C", hover_color="#8B0000", command=confirm_delete)
        delete_btn.pack(side="right", padx=10)

    def start_edit_mode(self):
        """Enables editing of the current card's content."""
        if not self.all_cards or not (0 <= self.current_index < len(self.all_cards)):
            return
        
        # --- NEW: Get the original, logical text before enabling edit ---
        card_data = self.all_cards[self.current_index]
        _card_id, original_question, original_answer, *_rest = card_data

        # Enable textboxes for editing
        self.question_text.configure(state="normal")
        self.answer_text.configure(state="normal")
        self.tags_text.configure(state="normal")

        # --- NEW: Replace displayed text with original logical text for editing ---
        self.question_text.delete("1.0", "end")
        self.question_text.insert("1.0", original_question)
        
        self.answer_text.delete("1.0", "end")
        self.answer_text.insert("1.0", original_answer)

        # Unbind the read-only keypress handler to allow editing
        self.question_text.unbind("<KeyPress>")
        self.answer_text.unbind("<KeyPress>")
        self.tags_text.unbind("<KeyPress>")

        # Hide edit button and show confirm button
        self.edit_button.pack_forget()
        self.confirm_edit_button.pack()

    def confirm_edit(self):
        """Saves the edited content and exits edit mode."""
        if not self.all_cards or not (0 <= self.current_index < len(self.all_cards)):
            return

        card_data = self.all_cards[self.current_index]
        card_id = card_data[0]

        # Get edited content (from the logical text in the editor)
        question = self.question_text.get("1.0", "end-1c").strip()
        answer = self.answer_text.get("1.0", "end-1c").strip()
        tags = self.tags_text.get("1.0", "end-1c").strip()

        # Update the card in the database
        ui_controller.edit_card_and_refresh_browser(card_id, question, answer, tags)

        # Update the current card data in the local list
        self.all_cards[self.current_index] = (
            card_id, question, answer, card_data[3], card_data[4],
            card_data[5], card_data[6], tags
        )

        # Re-display the card. This correctly applies Bidi formatting and sets state to disabled.
        self.display_card()

        # Rebind the read-only keypress handler
        self.question_text.bind("<KeyPress>", self._handle_readonly_keypress)
        self.answer_text.bind("<KeyPress>", self._handle_readonly_keypress)
        self.tags_text.bind("<KeyPress>", self._handle_readonly_keypress)

        # Hide confirm button and show edit button
        self.confirm_edit_button.pack_forget()
        self.edit_button.pack()