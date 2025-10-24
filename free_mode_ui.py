# free_mode_ui.py

import customtkinter as ctk
from tkinter import messagebox
import ui_utils
import paths
import app_state
import database
import ai_processor
import response_viewer_ui
import ui_controller  # <-- THIS LINE IS THE FIX


class FreeModeWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        app_state.free_mode_instance = self
        
        self.win.title(f"{paths.APP_NAME} - Free Mode")
        ui_utils.center_window(self.win, 600, 700)
        self.win.transient(master)
        self.win.grab_set()
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(1, weight=1)
        self.win.grid_rowconfigure(3, weight=2)

        ctk.CTkLabel(self.win, text="Instructions (System Prompt):", font=ctk.CTkFont(weight="bold")).grid(
            row=0, column=0, padx=20, pady=(20, 5), sticky="w"
        )
        self.instructions_text = ctk.CTkTextbox(self.win, wrap="word", height=120)
        self.instructions_text.grid(row=1, column=0, padx=20, pady=5, sticky="nsew")

        ctk.CTkLabel(self.win, text="Initial Prompt:", font=ctk.CTkFont(weight="bold")).grid(
            row=2, column=0, padx=20, pady=(10, 5), sticky="w"
        )
        self.prompt_text = ctk.CTkTextbox(self.win, wrap="word")
        self.prompt_text.grid(row=3, column=0, padx=20, pady=5, sticky="nsew")
        
        button_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        button_frame.grid(row=4, column=0, padx=20, pady=20, sticky="ew")
        
        self.history_button = ctk.CTkButton(button_frame, text="History", command=ui_controller.open_free_history_window)
        self.history_button.pack(side="left")
        
        self.send_button = ctk.CTkButton(button_frame, text="Start Conversation", command=self.start_conversation)
        self.send_button.pack(side="right")
        
        self.prompt_text.bind("<Control-Return>", lambda e: self.start_conversation())
        self.prompt_text.focus_set()

        # Tab Navigation
        self.focus_widgets = [self.instructions_text, self.prompt_text]
        for widget in self.focus_widgets:
            widget.bind("<Tab>", self._focus_next_widget)
            widget.bind("<Shift-Tab>", self._focus_prev_widget)

    def _focus_next_widget(self, event):
        current_widget = self.win.focus_get()
        try:
            next_index = (self.focus_widgets.index(current_widget) + 1) % len(self.focus_widgets)
            self.focus_widgets[next_index].focus_set()
        except (ValueError, IndexError):
            self.focus_widgets[0].focus_set()
        return "break"

    def _focus_prev_widget(self, event):
        current_widget = self.win.focus_get()
        try:
            prev_index = (self.focus_widgets.index(current_widget) - 1) % len(self.focus_widgets)
            self.focus_widgets[prev_index].focus_set()
        except (ValueError, IndexError):
            self.focus_widgets[-1].focus_set()
        return "break"

    def start_conversation(self):
        instructions = self.instructions_text.get("1.0", "end-1c").strip()
        prompt = self.prompt_text.get("1.0", "end-1c").strip()
        
        if not prompt:
            messagebox.showwarning("Input Required", "The initial prompt cannot be empty.", parent=self.win)
            return
            
        full_prompt = f"{instructions}\n\n---\n\n{prompt}" if instructions else prompt
        
        # 1. Create conversation in DB
        convo_title = prompt[:50] + "..." if len(prompt) > 50 else prompt
        convo_id = database.create_free_conversation(convo_title)
        
        # 2. Get AI response
        ai_response = ai_processor.get_initial_free_response(instructions, prompt)
        
        # 3. Save first message to DB
        database.add_free_message(convo_id, full_prompt, ai_response)
        
        # 4. Open viewer window and close this one
        viewer = response_viewer_ui.ResponseViewerWindow(self.win.master, convo_id, convo_title)
        viewer.add_message_to_display(full_prompt, ai_response)
        
        self.close()
        

    def close(self):
        app_state.free_mode_instance = None
        self.win.destroy()