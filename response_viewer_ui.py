# response_viewer_ui.py

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import ui_utils
import paths
import ai_processor
import json
import re
from config_manager import SETTINGS 

class ResponseViewerWindow:
    def __init__(self, master, conversation_id, conversation_title):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"Free Mode: {conversation_title}")
        ui_utils.center_window(self.win, 800, 700)
        self.win.transient(master)

        self.conversation_id = conversation_id
        
        # --- NEW: Data structures for checkpoints ---
        self.checkpoints = {}  # Key: start_index of AI answer, Value: index of checkpoint word
        self.answer_blocks = [] # List of (start_index, end_index) for each AI answer

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        self.chat_display = ctk.CTkTextbox(self.win, wrap="word", font=ctk.CTkFont(size=14))
        self.chat_display.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

        # --- Base Tag Configurations ---
        self.chat_display.tag_config("prompt_title", underline=True, spacing1=10)
        self.chat_display.tag_config("prompt_body", lmargin1=15, lmargin2=15, spacing1=5)
        self.chat_display.tag_config("response_title", underline=True, spacing1=10, foreground="#00A0A0")
        self.chat_display.tag_config("response_body", lmargin1=15, lmargin2=15, spacing1=5)

        # --- Markdown Tag Configurations ---
        is_light_mode = ctk.get_appearance_mode() == "Light"
        bold_color_tuple = ("#00599c", "#87c0ff")
        self.chat_display.tag_config("md_bold", foreground=bold_color_tuple[0] if is_light_mode else bold_color_tuple[1])
        self.chat_display.tag_config("md_list", lmargin1=30, lmargin2=30)
        
        # --- NEW: Checkpoint Tag Configuration ---
        checkpoint_fg_color = "black" if is_light_mode else "black"
        self.chat_display.tag_config("checkpoint", 
                                     background="#FFD700", # A nice gold/yellow color
                                     foreground=checkpoint_fg_color,
                                     underline=True)

        # --- NEW: Event Bindings for Checkpoints ---
        self.chat_display.bind("<Double-Button-3>", self._handle_checkpoint) # Double Right-Click
        self.win.bind("<Alt-Up>", self._navigate_prev_checkpoint)
        self.win.bind("<Alt-Down>", self._navigate_next_checkpoint)

        # --- NEW: Bind close hotkey based on settings ---
        self.win.protocol("WM_DELETE_WINDOW", self.close) # Also bind the 'X' button
        hotkey_choice = SETTINGS.get("close_viewer_hotkey", "ctrl_escape")
        if hotkey_choice == 'escape':
            self.win.bind("<Escape>", lambda e: self.close())
            print("Binding <Escape> to close viewer.")
        elif hotkey_choice == 'ctrl_escape':
            self.win.bind("<Control-Escape>", lambda e: self.close())
            print("Binding <Control-Escape> to close viewer.")

        # ... (rest of the __init__ method is unchanged)
        control_frame = ctk.CTkFrame(self.win)
        control_frame.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="ew")
        control_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(control_frame, text="Terms (semicolon-separated):").grid(row=0, column=0, columnspan=2, padx=10, pady=(5,0), sticky="w")
        self.terms_entry = ctk.CTkEntry(control_frame)
        self.terms_entry.grid(row=1, column=0, padx=10, pady=(0, 5), sticky="ew")
        ctk.CTkLabel(control_frame, text="Next Prompt:").grid(row=2, column=0, columnspan=2, padx=10, pady=(5,0), sticky="w")
        self.prompt_entry = ctk.CTkTextbox(control_frame, height=80, wrap="word")
        self.prompt_entry.grid(row=3, column=0, padx=10, pady=(0, 10), sticky="ew")
        btn_frame = ctk.CTkFrame(control_frame, fg_color="transparent")
        btn_frame.grid(row=4, column=0, padx=10, pady=(0, 5), sticky="ew")
        btn_frame.grid_columnconfigure(3, weight=1)
        ctk.CTkButton(btn_frame, text="Generate Cards", command=self.generate_cards).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Send", command=self.send_next_prompt).pack(side="right", padx=5)
        self.prompt_entry.bind("<Control-Return>", lambda e: self.send_next_prompt())

    def _insert_and_format_text(self, text, base_tag):
        bold_pattern = r'(\*\*.*?\*\*)'
        for line in text.split('\n'):
            base_tags = [base_tag]
            line_content = line.strip()
            list_match = re.match(r'^\s*([\*\-\+•])\s+(.*)', line)
            if list_match:
                self.chat_display.insert("end", "  • ", base_tags)
                base_tags.append('md_list')
                line_content = list_match.group(2)
            chunks = re.split(bold_pattern, line_content)
            for chunk in chunks:
                if not chunk: continue
                if chunk.startswith('**') and chunk.endswith('**'):
                    content = chunk[2:-2]
                    tags_to_apply = tuple(base_tags + ['md_bold'])
                    self.chat_display.insert("end", content, tags_to_apply)
                else:
                    self.chat_display.insert("end", chunk, tuple(base_tags))
            self.chat_display.insert("end", "\n")

    def add_message_to_display(self, prompt, response):
        self.chat_display.configure(state="normal")
        
        self.chat_display.insert("end", "You\n", "prompt_title")
        self.chat_display.insert("end", f"{prompt}\n\n", "prompt_body")

        # --- MODIFIED: Track answer block boundaries ---
        answer_start_index = self.chat_display.index("end-1c")
        self.chat_display.insert("end", "AI\n", "response_title")
        self._insert_and_format_text(response, "response_body")
        answer_end_index = self.chat_display.index("end-1c")
        self.answer_blocks.append((answer_start_index, answer_end_index))
        
        self.chat_display.configure(state="disabled")
        self.chat_display.yview_moveto(1.0)

    # --- ALL METHODS BELOW THIS LINE ARE NEW OR MODIFIED FOR CHECKPOINTS ---

    def _handle_checkpoint(self, event):
        """Adds, moves, or removes a checkpoint on double right-click."""
        click_index = self.chat_display.index(f"@{event.x},{event.y}")
        
        # Find which answer block was clicked
        target_answer_start = None
        for start, end in self.answer_blocks:
            if self.chat_display.compare(click_index, ">=", start) and self.chat_display.compare(click_index, "<", end):
                target_answer_start = start
                break
        
        if not target_answer_start:
            return "break" # Click was not in an AI answer

        word_start = self.chat_display.index(f"{click_index} wordstart")
        word_end = self.chat_display.index(f"{click_index} wordend")
        
        # Check if the clicked word is already a checkpoint
        current_tags = self.chat_display.tag_names(click_index)
        if "checkpoint" in current_tags:
            # It is a checkpoint, so remove it
            self.chat_display.tag_remove("checkpoint", word_start, word_end)
            if target_answer_start in self.checkpoints:
                del self.checkpoints[target_answer_start]
            return "break"

        # If we reach here, it's a new checkpoint.
        # First, remove any old checkpoint for this answer block
        if target_answer_start in self.checkpoints:
            old_checkpoint_index = self.checkpoints[target_answer_start]
            old_word_start = self.chat_display.index(f"{old_checkpoint_index} wordstart")
            old_word_end = self.chat_display.index(f"{old_checkpoint_index} wordend")
            self.chat_display.tag_remove("checkpoint", old_word_start, old_word_end)

        # Add the new checkpoint
        self.chat_display.tag_add("checkpoint", word_start, word_end)
        self.checkpoints[target_answer_start] = word_start
        
        return "break" # Prevents default right-click menu

    def _scroll_to_center(self, index):
        """Scrolls the textbox to vertically center the line at the given index."""
        self.chat_display.see(index) # First, make sure it's visible
        # A simple and effective trick is to yview to the index, then scroll up by half a page.
        self.chat_display.yview_pickplace(index)
        self.chat_display.yview_scroll(-5, "units") # Adjust this number for fine-tuning

    def _navigate_next_checkpoint(self, event=None):
        if not self.checkpoints: return
        
        current_index = self.chat_display.index(tk.INSERT)
        sorted_indices = sorted(self.checkpoints.values())
        
        # Find the first checkpoint after the current cursor position
        next_checkpoint = None
        for index in sorted_indices:
            if self.chat_display.compare(index, ">", current_index):
                next_checkpoint = index
                break
        
        # If no checkpoint is after the cursor, wrap around to the first one
        if not next_checkpoint and sorted_indices:
            next_checkpoint = sorted_indices[0]
            
        if next_checkpoint:
            self._scroll_to_center(next_checkpoint)

    def _navigate_prev_checkpoint(self, event=None):
        if not self.checkpoints: return
        
        current_index = self.chat_display.index(tk.INSERT)
        sorted_indices = sorted(self.checkpoints.values(), reverse=True)

        # Find the first checkpoint before the current cursor position
        prev_checkpoint = None
        for index in sorted_indices:
            if self.chat_display.compare(index, "<", current_index):
                prev_checkpoint = index
                break
        
        # If no checkpoint is before the cursor, wrap around to the last one
        if not prev_checkpoint and sorted_indices:
            prev_checkpoint = sorted_indices[0] # The last one because list is reversed
        
        if prev_checkpoint:
            self._scroll_to_center(prev_checkpoint)

    # --- Unchanged Methods Below ---
    def get_full_conversation_text(self):
        return self.chat_display.get("1.0", "end")

    def send_next_prompt(self):
        next_prompt = self.prompt_entry.get("1.0", "end-1c").strip()
        terms = self.terms_entry.get().strip()

        if not next_prompt and not terms:
            messagebox.showwarning("Input Required", "Please enter a prompt or specify terms.", parent=self.win)
            return
        
        payload = {
            'conversation_id': self.conversation_id,
            'next_prompt': next_prompt,
            'terms': terms,
            'full_context': self.get_full_conversation_text()
        }
        
        import threading
        threading.Thread(target=self._process_and_update, args=(payload,), daemon=True).start()

        self.prompt_entry.delete("1.0", "end")
        self.terms_entry.delete(0, "end")

    def _process_and_update(self, payload):
        response = ai_processor.process_free_mode_continuation(payload)
        if response:
            final_prompt, ai_response = response
            self.win.after(0, self.add_message_to_display, final_prompt, ai_response)

    def generate_cards(self):
        selected_text = ""
        try:
            selected_text = self.chat_display.get("sel.first", "sel.last").strip()
        except tk.TclError:
            pass
        
        if not selected_text:
            confirmed = messagebox.askyesno(
                "Confirm", 
                "No text is selected. Do you want to generate cards from the entire conversation?", 
                parent=self.win)
            if not confirmed:
                return

        payload = {
            'conversation_id': self.conversation_id,
            'selected_text': selected_text,
            'full_context': self.get_full_conversation_text()
        }
        
        ai_processor.generate_cards_from_free_mode(payload)

    def close(self):
        """Destroys the window."""
        self.win.destroy()