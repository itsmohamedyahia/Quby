# capture_ui.py

import customtkinter as ctk
import tkinter as tk
import os
import string
import threading
import win32gui
import database
import ai_processor
import paths
from paths import LAST_MODE_FILE, LAST_TAGS_FILE

CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = ctk.CTkToplevel(master)
        self.root.title(f"{paths.APP_NAME} - Capture Editor")
        if os.path.exists(paths.ICON_PATH):
            try: self.root.iconbitmap(paths.ICON_PATH)
            except Exception: pass

        # --- FIX: Make window non-modal by removing topmost and focus_force ---
        # Only set topmost temporarily during initialization if needed
        # self.root.attributes("-topmost", True)  # Commented out to prevent modal behavior
        # --- END FIX ---

        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
        os.makedirs(paths.BASE_NOTES_PATH, exist_ok=True)

        self.root.geometry("450x420")
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        self.top_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.top_frame.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")
        self.top_frame.grid_columnconfigure(0, weight=1)

        self.term_label = ctk.CTkLabel(self.top_frame, text="Term(s) (semicolon-separated):", anchor="w")
        self.term_label.grid(row=0, column=0, sticky="w", pady=(0, 2))
        self.term_entry = ctk.CTkEntry(self.top_frame)
        self.term_entry.grid(row=1, column=0, sticky="ew")
        self.tag_label = ctk.CTkLabel(self.top_frame, text="Tags (comma-separated):", anchor="w")
        self.tag_label.grid(row=2, column=0, sticky="w", pady=(5, 2))
        self.tag_entry = ctk.CTkEntry(self.top_frame, placeholder_text="e.g., python, srs, history")
        
        self.all_tags = []
        self.last_tags = ""
        self._load_last_tags()
        self.tag_entry.insert(0, self.last_tags)

        self.tag_entry.bind("<FocusOut>", self._on_tags_focus_out)
        self.tag_entry.bind("<KeyRelease>", self._on_tags_key_release)
        self.tag_entry.bind("<Tab>", lambda e: (self._on_tab_complete(e), "break")[1])
        self.tag_entry.grid(row=3, column=0, sticky="ew")

        self._saved_terms = ""
        self._default_term_entry_color = self.term_entry.cget("fg_color")
        self._locked_term_entry_color = ("gray80", "gray25")

        self.context_text = ctk.CTkTextbox(self.root, wrap="word")
        self.context_text.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        
        self.placeholder_label = ctk.CTkLabel(self.context_text, text="No text captured?", text_color=("blue", "cyan"), cursor="hand2")
        self.placeholder_label.place(relx=0.5, rely=0.5, anchor="center")
        
        # --- Custom Tooltip Implementation ---
        self.tooltip_widget = ctk.CTkLabel(
            self.root, 
            text="Capture failed or no text was selected.\nPress Escape to close and try again.",
            fg_color=("gray80", "gray20"), 
            corner_radius=6,
            justify="left", 
            padx=8, 
            pady=5,
            wraplength=300 
        )
        self.placeholder_label.bind("<Enter>", self.show_tooltip)
        self.placeholder_label.bind("<Leave>", self.hide_tooltip)

        self.context_text.bind("<Key>", self.on_text_entry)
        self._last_hover_range = None
        self.context_text.bind("<Motion>", self._on_motion)
        self.context_text.bind("<Leave>", self._on_leave)
        self.context_text.bind("<Button-1>", self._on_click)
        self.context_text.bind("<Control-Return>", self._on_ctrl_return_in_text)

        self.bottom_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.bottom_frame.grid(row=2, column=0, padx=10, pady=(5, 10), sticky="ew")
        self.bottom_frame.grid_columnconfigure(1, weight=1)

        self.modes = ["words", "questions", "learned"]
        self.current_mode_index = 0
        self._load_last_mode()

        self.mode_segmented_button = ctk.CTkSegmentedButton(self.bottom_frame, values=[m.capitalize() for m in self.modes], command=self.switch_mode_by_name)
        self.mode_segmented_button.set(self.modes[self.current_mode_index].capitalize())
        self.mode_segmented_button.grid(row=0, column=0, padx=(0, 10))

        self.append_button = ctk.CTkButton(self.bottom_frame, text="Append", command=self.append_data, width=100)
        self.append_button.grid(row=0, column=2, sticky="e")

        self.update_theme_dependent_styles()
        self._update_ui_for_mode()
        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())

    def show_tooltip(self, event):
        """Places the custom tooltip label near the mouse, ensuring it stays within window bounds."""
        # Get mouse position relative to the main window
        x = self.root.winfo_pointerx() - self.root.winfo_rootx() + 15
        y = self.root.winfo_pointery() - self.root.winfo_rooty() + 15

        # Force the widget to update its size internally
        self.tooltip_widget.update_idletasks() 

        # Get the required width of the tooltip and the width of the main window
        tooltip_width = self.tooltip_widget.winfo_reqwidth()
        window_width = self.root.winfo_width()

        # If placing the tooltip at the mouse position would push it off the right edge...
        if x + tooltip_width > window_width:
            # ...then adjust the x-coordinate to align it to the right edge of the window.
            x = window_width - tooltip_width - 5 # 5 is a small padding

        self.tooltip_widget.place(x=x, y=y)
        
    def hide_tooltip(self, event):
        """Removes the custom tooltip label from view."""
        self.tooltip_widget.place_forget()

    def on_text_entry(self, event=None):
        """Hides the placeholder label when the user starts typing."""
        self.placeholder_label.place_forget()
        self.hide_tooltip(None)
        self.context_text.unbind("<Key>")

    def set_captured_text(self, text):
        self.context_text.delete("1.0", "end")
        if text:
            self.context_text.insert("end", text)
            self.placeholder_label.place_forget()
        else:
            self.placeholder_label.place(relx=0.5, rely=0.5, anchor="center")
        
        # --- FIX: Improved window positioning and focus without forcing modality ---
        self.term_entry.focus_set()
        self.root.deiconify()
        self.root.lift()
        # Only use focus_force if the window was opened programmatically, not from user interaction
        # self.root.focus_force()  # Commented out to prevent modal behavior
        self._gentle_foreground()
        # --- END FIX ---

    def _gentle_foreground(self):
        """Bring window to front without forcing focus in a way that creates modal behavior."""
        try:
            self.root.update_idletasks()
            # Use lift() and attributes to bring to front without stealing focus aggressively
            self.root.lift()
            self.root.attributes('-topmost', True)
            self.root.after(100, lambda: self.root.attributes('-topmost', False))
            # Don't use SetForegroundWindow as it can create modal-like behavior
        except Exception: 
            pass

    def update_theme_dependent_styles(self):
        hover_bg_color = "#E0EFFF" if ctk.get_appearance_mode() == "Light" else "#4A4A4A"
        self.context_text.tag_config("hover", background=hover_bg_color)

    def _force_foreground(self):
        """Legacy method - kept for compatibility but modified to be less aggressive."""
        try:
            self.root.update_idletasks()
            # Use the gentler approach instead of SetForegroundWindow
            self._gentle_foreground()
        except Exception: pass

    def switch_mode_by_name(self, mode_name: str):
        try:
            self.current_mode_index = [m.capitalize() for m in self.modes].index(mode_name)
            self._update_ui_for_mode()
        except ValueError: pass

    def get_current_mode(self) -> str:
        return self.modes[self.current_mode_index]

    def switch_mode(self, event=None):
        if event and getattr(event, "keysym", "") == "Prior":
            self.current_mode_index = (self.current_mode_index - 1) % len(self.modes)
        else:
            self.current_mode_index = (self.current_mode_index + 1) % len(self.modes)
        new_mode_name = self.modes[self.current_mode_index].capitalize()
        self.mode_segmented_button.set(new_mode_name)
    
    def append_data(self, event=None):
        mode = self.get_current_mode()
        context = self.context_text.get("1.0", tk.END).strip()
        if not context:
            self.close_window()
            return
        
        terms = self.term_entry.get().strip()
        tags = self.tag_entry.get().strip()
        self._save_last_tags()

        threading.Thread(
            target=ai_processor.main_process_capture,
            args=(mode, context, terms, tags),
            daemon=True
        ).start()
    
        self.close_window()
    
    def close_window(self):
        self.on_close_callback()
        try: self.root.destroy()
        except Exception: pass

    def _load_last_mode(self):
        try:
            with open(LAST_MODE_FILE, "r", encoding="utf-8") as f:
                last_mode = f.read().strip()
                if last_mode in self.modes:
                    self.current_mode_index = self.modes.index(last_mode)
        except Exception: pass

    def _save_last_mode(self):
        try:
            with open(LAST_MODE_FILE, "w", encoding="utf-8") as f:
                f.write(self.get_current_mode())
        except Exception as e:
            print(f"Error saving last mode: {e}")

    def _update_ui_for_mode(self):
        self._save_last_mode()
        current_mode = self.get_current_mode()
        
        is_learned = current_mode == "learned"
        was_disabled = self.term_entry.cget("state") == "disabled"
        self.term_label.configure(text="Term(s) (not used in this mode)" if is_learned else "Term(s) (semicolon-separated):")
        if is_learned:
            if not was_disabled: self._saved_terms = self.term_entry.get()
            self.term_entry.delete(0, tk.END)
            self.term_entry.configure(state="disabled", fg_color=self._locked_term_entry_color)
        else:
            self.term_entry.configure(state="normal", fg_color=self._default_term_entry_color)
            if was_disabled: self.term_entry.insert(0, self._saved_terms)
        
        if current_mode == "words":
            current_tags_text = self.tag_entry.get()
            tags_list = [tag.strip() for tag in current_tags_text.split(',') if tag.strip()]
            if "vocabulary" not in tags_list:
                tags_list.append("vocabulary")
            new_tags_text = ", ".join(tags_list)
            if new_tags_text != current_tags_text:
                self.tag_entry.delete(0, tk.END)
                self.tag_entry.insert(0, new_tags_text)
        else:
            current_tags_text = self.tag_entry.get()
            tags_list = [tag.strip() for tag in current_tags_text.split(',') if tag.strip()]
            if "vocabulary" in tags_list:
                tags_list.remove("vocabulary")
                new_tags_text = ", ".join(tags_list)
                self.tag_entry.delete(0, tk.END)
                self.tag_entry.insert(0, new_tags_text)
    
    def _load_last_tags(self):
        try:
            with open(LAST_TAGS_FILE, "r", encoding="utf-8") as f:
                self.last_tags = f.read().strip()
        except FileNotFoundError:
            self.last_tags = ""
        self.all_tags = database.get_all_unique_tags()
        # print(f"Loaded {len(self.all_tags)} unique tags for autocomplete.") # Can be noisy, optional

    def _save_last_tags(self):
        current_tags = self.tag_entry.get().strip()
        try:
            with open(LAST_TAGS_FILE, "w", encoding="utf-8") as f:
                f.write(current_tags)
        except Exception as e:
            print(f"Error saving last tags: {e}")

    def _on_tags_focus_out(self, event=None):
        current_text = self.tag_entry.get()
        if current_text and not current_text.endswith((',', ' ', ', ')):
            self.tag_entry.insert("end", ", ")
        
    def _on_tags_key_release(self, event=None): pass

    def _on_tab_complete(self, event=None):
        current_text = self.tag_entry.get()
        cursor_pos = self.tag_entry.index(ctk.INSERT)
        start_of_tag = current_text.rfind(',', 0, cursor_pos) + 1
        while start_of_tag < len(current_text) and current_text[start_of_tag] == ' ':
            start_of_tag += 1
        tag_prefix = current_text[start_of_tag:cursor_pos].lower()
        if not tag_prefix: return
        for tag in self.all_tags:
            if tag.lower().startswith(tag_prefix):
                completion = tag[len(tag_prefix):]
                self.tag_entry.delete(start_of_tag, cursor_pos)
                self.tag_entry.insert(start_of_tag, tag)
                self.tag_entry.insert("end", ", ")
                return
            
    def _get_word_at_mouse(self, event):
        try:
            index = self.context_text.index(f"@{event.x},{event.y}")
            start = self.context_text.index(f"{index} wordstart")
            end = self.context_text.index(f"{index} wordend")
            word = self.context_text.get(start, end).strip(string.punctuation + " \t\n\r")
            return (word, start, end) if word else (None, None, None)
        except tk.TclError: return None, None, None

    def _on_motion(self, event):
        if self.term_entry.cget("state") == "disabled": return
        word, start, end = self._get_word_at_mouse(event)
        current_range = (start, end) if word else None
        if current_range == self._last_hover_range: return
        if self._last_hover_range:
            try: self.context_text.tag_remove("hover", *self._last_hover_range)
            except tk.TclError: pass
        if current_range:
            self.context_text.configure(cursor="hand2")
            self.context_text.tag_add("hover", *current_range)
        else:
            self.context_text.configure(cursor="")
        self._last_hover_range = current_range

    def _on_leave(self, event):
        self.context_text.configure(cursor="")
        self._clear_hover_tag()

    def _clear_hover_tag(self):
        if self._last_hover_range:
            try: self.context_text.tag_remove("hover", *self._last_hover_range)
            except tk.TclError: pass
            self._last_hover_range = None

    def _on_click(self, event):
        if self.term_entry.cget("state") == "disabled": return
        word, _, _ = self._get_word_at_mouse(event)
        if not word: return
        existing = {t.strip() for t in self.term_entry.get().split(";") if t.strip()}
        if word not in existing:
            existing.add(word)
            self.term_entry.delete(0, tk.END)
            self.term_entry.insert(0, "; ".join(sorted(list(existing))))

    def _on_return_pressed(self, event):
        if self.root.focus_get() != self.context_text:
            self.append_data(event)
            return "break"

    def _on_ctrl_return_in_text(self, event):
        self.append_data(event)
        return "break"

    def update_content(self, new_content):
        """Method to update the content when window is already open."""
        self.set_captured_text(new_content)

    def edit_context(self):
        """Method to open the window in edit mode."""
        self.root.deiconify()
        self.root.lift()
        self._gentle_foreground()
        self.context_text.focus_set()