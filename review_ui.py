# review_ui.py

import customtkinter as ctk
import database
import ai_processor
from config_manager import SETTINGS
import ui_utils
import ui_controller
import app_state 
import paths 

class ReviewWindow:
    def __init__(self, master, on_back_callback=None, initial_cards=None):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Review")
        ui_utils.center_window(self.win, 900, 750)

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

        # --- Header with "Back to Dashboard" Button and Action Buttons ---
        header_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(10, 0), sticky="ew")

        back_button = ctk.CTkButton(header_frame, text="< Back", width=100, command=self.go_back_to_dashboard)
        back_button.pack(side="left")

        action_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        action_frame.pack(side="right")

        self.delete_button = ctk.CTkButton(action_frame, text="Delete", fg_color="#B71C1C", hover_color="#8B0000", command=self.delete_current_card)
        self.delete_button.pack(side="right", padx=(5, 0))

        self.edit_button = ctk.CTkButton(action_frame, text="Edit", command=self.start_edit_mode)
        self.edit_button.pack(side="right", padx=(5, 0))

        self.confirm_edit_button = ctk.CTkButton(action_frame, text="✓ Save", width=60, fg_color="#4CAF50", hover_color="#45a049", command=self.confirm_edit)
        self.confirm_edit_button.pack(side="right", padx=(5, 0))
        self.confirm_edit_button.pack_forget()

        # --- Main Content Frame (for Q&A) ---
        self.main_frame = ctk.CTkFrame(self.win)
        self.main_frame.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        # --- UI Widgets ---
        self.question_textbox = ctk.CTkTextbox(self.main_frame, wrap="word", font=ctk.CTkFont(size=20), activate_scrollbars=True)
        self.question_textbox.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        self.question_textbox.insert("1.0", "Loading...")
        self.question_textbox.configure(state="disabled")

        self.answer_textbox = ctk.CTkTextbox(self.main_frame, wrap="word", font=ctk.CTkFont(size=16), fg_color=("gray85", "gray17"), activate_scrollbars=True)
        self.answer_textbox.configure(state="disabled")

        self.tags_textbox = ctk.CTkTextbox(self.main_frame, wrap="word", font=ctk.CTkFont(size=12), height=30, activate_scrollbars=False)
        self.tags_textbox.configure(state="disabled")
        
        self.separator = ctk.CTkFrame(self.main_frame, height=2, fg_color="gray")
        
        self.controls_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.controls_frame.grid(row=2, column=0, padx=20, pady=20, sticky="ew")
        self.controls_frame.grid_columnconfigure(0, weight=1)

        self.show_answer_button = ctk.CTkButton(self.controls_frame, text="Show Answer", command=self.show_answer)
        self.show_answer_button.grid(row=0, column=0, pady=10)

        self.feedback_frame = ctk.CTkFrame(self.controls_frame, fg_color="transparent")
        self.feedback_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.again_btn = ctk.CTkButton(self.feedback_frame, text="Again (<10m)", fg_color="#D32F2F", hover_color="#B71C1C", command=lambda: self.process_feedback(1))
        self.hard_btn = ctk.CTkButton(self.feedback_frame, text="Hard", fg_color="#F57C00", hover_color="#E65100", command=lambda: self.process_feedback(2))
        self.good_btn = ctk.CTkButton(self.feedback_frame, text="Good", fg_color="#388E3C", hover_color="#1B5E20", command=lambda: self.process_feedback(3))
        self.easy_btn = ctk.CTkButton(self.feedback_frame, text="Easy", fg_color="#1976D2", hover_color="#0D47A1", command=lambda: self.process_feedback(4))
        
        self.again_btn.grid(row=0, column=0, padx=5, sticky="ew")
        self.hard_btn.grid(row=0, column=1, padx=5, sticky="ew")
        self.good_btn.grid(row=0, column=2, padx=5, sticky="ew")
        self.easy_btn.grid(row=0, column=3, padx=5, sticky="ew")
        
        # --- Load cards and start session ---
        if initial_cards is not None:
            self.due_cards = initial_cards
            self.current_card_index = -1
        else:
            self.load_due_cards()

        self.next_card()

        self.win.bind("<Delete>", lambda e: self.delete_current_card())

    def load_due_cards(self):
        """Fetch due cards from the database using the chosen sort order."""
        sort_order = SETTINGS.get("review_sort_order", "Due First")
        self.due_cards = database.get_due_learning_items(limit=20, sort_by=sort_order)
        self.current_card_index = -1

    def next_card(self):
        self.current_card_index += 1
        if self.current_card_index >= len(self.due_cards):
            self.display_finished()
            return
            
        self.current_card = self.due_cards[self.current_card_index]

        display_question = ui_utils.process_bidi_text(self.current_card['question'])

        self.question_textbox.configure(state="normal")
        self.question_textbox.delete("1.0", "end")
        self.question_textbox.insert("1.0", display_question)
        self.question_textbox.configure(state="disabled")

        tags = self.current_card.get('tags', 'No Tags')
        self.tags_textbox.configure(state="normal")
        self.tags_textbox.delete("1.0", "end")
        self.tags_textbox.insert("1.0", str(tags))
        self.tags_textbox.configure(state="disabled")

        self.show_question_view()

    def show_question_view(self):
        self.answer_textbox.grid_forget()
        self.tags_textbox.grid_forget()
        self.separator.grid_forget()
        self.feedback_frame.grid_forget()
        self.show_answer_button.grid(row=0, column=0, pady=10)

    def show_answer(self):
        display_answer = ui_utils.process_bidi_text(self.current_card['answer'])

        self.answer_textbox.configure(state="normal")
        self.answer_textbox.delete("1.0", "end")
        self.answer_textbox.insert("1.0", display_answer)
        self.answer_textbox.configure(state="disabled")

        self.answer_textbox.grid(row=1, column=0, padx=20, pady=10, sticky="nsew")
        self.separator.grid(row=2, column=0, padx=20, pady=(0, 10), sticky="sew")
        self.tags_textbox.grid(row=3, column=0, padx=20, pady=(0, 10), sticky="ew")

        self.show_answer_button.grid_forget()
        self.feedback_frame.grid(row=4, column=0, sticky="ew")

    def process_feedback(self, rating):
        if self.current_card:
            ai_processor.update_learning_item_srs(self.current_card['id'], rating)
        self.next_card()

    def display_finished(self):
        self.question_textbox.configure(state="normal")
        self.question_textbox.delete("1.0", "end")
        self.question_textbox.insert("1.0", "Review session complete! 🎉")
        self.question_textbox.configure(state="disabled")

        self.answer_textbox.grid_forget()
        self.tags_textbox.grid_forget()
        self.separator.grid_forget()
        self.controls_frame.grid_forget()

        finish_button = ctk.CTkButton(self.main_frame, text="Finish Session", command=self.go_back_to_dashboard)
        finish_button.grid(row=2, column=0, pady=20)

    def go_back_to_dashboard(self):
        if self.on_back_callback:
            self.on_back_callback()
        self.win.destroy()

    def delete_current_card(self):
        if not self.current_card:
            return

        dialog = ctk.CTkToplevel(self.win)
        dialog.title("Confirm Deletion")
        ui_utils.center_window(dialog, 300, 150)
        dialog.transient(self.win)
        dialog.grab_set()

        label = ctk.CTkLabel(dialog, text="Are you sure you want to delete this card?", font=ctk.CTkFont(size=14))
        label.pack(pady=20)

        def confirm_delete():
            ui_controller.delete_card_and_refresh_browser(self.current_card['id'])
            
            if self.current_card_index < len(self.due_cards):
                self.due_cards.pop(self.current_card_index)
                self.current_card_index -= 1

            dialog.destroy()
            self.next_card()

        def cancel_delete():
            dialog.destroy()

        button_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        button_frame.pack(pady=10)
        cancel_btn = ctk.CTkButton(button_frame, text="Cancel", command=cancel_delete)
        cancel_btn.pack(side="left", padx=10)
        delete_btn = ctk.CTkButton(button_frame, text="Delete", fg_color="#B71C1C", hover_color="#8B0000", command=confirm_delete)
        delete_btn.pack(side="right", padx=10)

    def start_edit_mode(self):
        if not self.current_card:
            return

        self.question_textbox.configure(state="normal")
        self.answer_textbox.configure(state="normal")
        self.tags_textbox.configure(state="normal")

        # Use original, logical text for editing (not BiDi processed)
        self.question_textbox.delete("1.0", "end")
        self.question_textbox.insert("1.0", self.current_card['question'])
        self.answer_textbox.delete("1.0", "end")
        self.answer_textbox.insert("1.0", self.current_card['answer'])

        self.edit_button.pack_forget()
        self.confirm_edit_button.pack()

    def confirm_edit(self):
        if not self.current_card:
            return

        question = self.question_textbox.get("1.0", "end-1c").strip()
        answer = self.answer_textbox.get("1.0", "end-1c").strip()
        tags = self.tags_textbox.get("1.0", "end-1c").strip()

        ui_controller.edit_card_and_refresh_browser(self.current_card['id'], question, answer, tags)

        self.current_card['question'] = question
        self.current_card['answer'] = answer
        self.current_card['tags'] = tags
        
        # Re-display with correct BiDi formatting
        display_question = ui_utils.process_bidi_text(self.current_card['question'])
        self.question_textbox.configure(state="normal")
        self.question_textbox.delete("1.0", "end")
        self.question_textbox.insert("1.0", display_question)
        self.question_textbox.configure(state="disabled")
        
        display_answer = ui_utils.process_bidi_text(self.current_card['answer'])
        self.answer_textbox.configure(state="normal")
        self.answer_textbox.delete("1.0", "end")
        self.answer_textbox.insert("1.0", display_answer)
        self.answer_textbox.configure(state="disabled")

        self.tags_textbox.configure(state="disabled")

        self.confirm_edit_button.pack_forget()
        self.edit_button.pack()

    def close_just_window(self):
        self.win.destroy()
        self.check_and_minimize_to_tray()

    def check_and_minimize_to_tray(self):
        windows_open = False
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
            windows_open = True
        if app_state.settings_window and app_state.settings_window.win.winfo_exists():
            windows_open = True
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            windows_open = True
        if app_state.app_instance and hasattr(app_state.app_instance, 'win') and app_state.app_instance.win.winfo_exists():
            windows_open = True
        
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")