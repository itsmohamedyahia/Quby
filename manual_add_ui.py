# manual_add_ui.py

import customtkinter as ctk
from tkinter import messagebox
import ui_utils
import paths
import app_state
import ui_controller

class ManualAddWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        app_state.manual_add_instance = self
        
        self.win.title(f"{paths.APP_NAME} - Add New Card")
        ui_utils.center_window(self.win, 500, 600)

        self.win.transient(master)
        self.win.grab_set()
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        # --- Layout Configuration ---
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(1, weight=1) # Question textbox
        self.win.grid_rowconfigure(3, weight=1) # Answer textbox

        # --- Widgets ---
        ctk.CTkLabel(self.win, text="Question:", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=20, pady=(20, 5), sticky="w"
        )
        self.question_text = ctk.CTkTextbox(self.win, wrap="word", height=150, activate_scrollbars=True)
        self.question_text.grid(row=1, column=0, padx=20, pady=5, sticky="nsew")

        ctk.CTkLabel(self.win, text="Answer:", font=ctk.CTkFont(weight="bold")).grid(
            row=2, column=0, padx=20, pady=(10, 5), sticky="w"
        )
        self.answer_text = ctk.CTkTextbox(self.win, wrap="word", height=150, activate_scrollbars=True)
        self.answer_text.grid(row=3, column=0, padx=20, pady=5, sticky="nsew")

        ctk.CTkLabel(self.win, text="Tags (comma-separated):", font=ctk.CTkFont(weight="bold")).grid(
            row=4, column=0, padx=20, pady=(10, 5), sticky="w"
        )
        self.tags_entry = ctk.CTkEntry(self.win, placeholder_text="e.g., chemistry, organic, reactions")
        self.tags_entry.grid(row=5, column=0, padx=20, pady=5, sticky="ew")
        
        # --- Buttons ---
        button_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        button_frame.grid(row=6, column=0, padx=20, pady=20, sticky="e")
        
        self.cancel_button = ctk.CTkButton(button_frame, text="Cancel", command=self.close)
        self.cancel_button.pack(side="left", padx=5)
        
        self.save_button = ctk.CTkButton(button_frame, text="Save Card", command=self.save_card)
        self.save_button.pack(side="left", padx=5)
        
        # --- Bindings ---
        self.win.bind("<Escape>", lambda e: self.close())
        # Let user save with Ctrl+Enter from any textbox
        self.question_text.bind("<Control-Return>", lambda e: self.save_card())
        self.answer_text.bind("<Control-Return>", lambda e: self.save_card())

        # Start with focus on the question field
        self.question_text.focus_set()

    def save_card(self):
        """Validates input and saves the new card to the database."""
        question = self.question_text.get("1.0", "end-1c").strip()
        answer = self.answer_text.get("1.0", "end-1c").strip()
        tags = self.tags_entry.get().strip()
        
        if not question or not answer:
            messagebox.showwarning("Missing Information", "Both Question and Answer fields are required.", parent=self.win)
            return
            
        # Call the controller function to handle database interaction and UI refresh
        ui_controller.add_card_and_refresh_browser(question, answer, tags)
        
        messagebox.showinfo("Success", "New card has been added successfully.", parent=self.win)
        self.close()

    def close(self):
        """Closes the window and clears the global instance tracker."""
        app_state.manual_add_instance = None
        self.win.destroy()