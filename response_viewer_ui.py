# response_viewer_ui.py

import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import ui_utils
import paths
import ai_processor
import json
import re

class ResponseViewerWindow:
    def __init__(self, master, conversation_id, conversation_title):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"Free Mode: {conversation_title}")
        ui_utils.center_window(self.win, 800, 700)
        self.win.transient(master)
        self.win.grab_set()

        self.conversation_id = conversation_id
        self.messages = []

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        self.chat_display = ctk.CTkTextbox(self.win, wrap="word", font=ctk.CTkFont(size=14))
        self.chat_display.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")

        self.chat_display.tag_config("prompt_title", underline=True, spacing1=10)
        self.chat_display.tag_config("prompt_body", lmargin1=15, lmargin2=15, spacing1=5)
        self.chat_display.tag_config("response_title", underline=True, spacing1=10, foreground="#00A0A0")
        self.chat_display.tag_config("response_body", lmargin1=15, lmargin2=15, spacing1=5)

        is_light_mode = ctk.get_appearance_mode() == "Light"
        bold_color_tuple = ("#00599c", "#87c0ff")
        self.chat_display.tag_config("md_bold", foreground=bold_color_tuple[0] if is_light_mode else bold_color_tuple[1])
        
        # Adjust list margins for better visuals
        self.chat_display.tag_config("md_list", lmargin1=30, lmargin2=30)
        
        # ... (Bottom Control Frame and widgets remain the same) ...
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


    # --- NEW, ROBUST MARKDOWN PARSER ---
    def _insert_and_format_text(self, text, base_tag):
        """
        Inserts text line-by-line, parsing for Markdown (bold, lists)
        and applying tags as it goes.
        """
        # Split the text by bold markers, keeping the markers as delimiters
        bold_pattern = r'(\*\*.*?\*\*)'

        for line in text.split('\n'):
            base_tags = [base_tag]
            line_content = line.strip()

            # 1. Handle list items
            list_match = re.match(r'^\s*([\*\-\+•])\s+(.*)', line)
            if list_match:
                # It's a list item. Prepend a bullet and add the list tag.
                self.chat_display.insert("end", "  • ", base_tags)
                base_tags.append('md_list')
                line_content = list_match.group(2) # The text after the bullet
            
            # 2. Handle bold items within the line
            chunks = re.split(bold_pattern, line_content)
            for chunk in chunks:
                if not chunk: continue # Skip empty chunks
                
                if chunk.startswith('**') and chunk.endswith('**'):
                    # This is a bold chunk
                    content = chunk[2:-2] # Strip the asterisks
                    tags_to_apply = tuple(base_tags + ['md_bold'])
                    self.chat_display.insert("end", content, tags_to_apply)
                else:
                    # This is a normal chunk
                    self.chat_display.insert("end", chunk, tuple(base_tags))
            
            # 3. Add the newline at the end of the processed line
            self.chat_display.insert("end", "\n")

    def add_message_to_display(self, prompt, response):
        """Adds a prompt/response pair to the chat display."""
        self.chat_display.configure(state="normal")
        
        self.chat_display.insert("end", "You\n", "prompt_title")
        self.chat_display.insert("end", f"{prompt}\n\n", "prompt_body")

        self.chat_display.insert("end", "AI\n", "response_title")
        # Use the new, robust parser for AI responses
        self._insert_and_format_text(response, "response_body")
        
        self.chat_display.configure(state="disabled")
        self.chat_display.yview_moveto(1.0)
    
    # ... (the rest of the file is unchanged) ...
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