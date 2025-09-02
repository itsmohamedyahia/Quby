import customtkinter as ctk
import tkinter as tk
import os
import string
import threading
import win32gui
import database
import ai_processor
import paths
# --- FIX: Import all necessary path constants ---
from paths import ICON_PATH, BASE_NOTES_PATH, LAST_MODE_FILE, LAST_TAGS_FILE

CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = ctk.CTkToplevel(master)
        self.root.title(f"{paths.APP_NAME} - Capture Editor")
        if os.path.exists(ICON_PATH):
            try: self.root.iconbitmap(ICON_PATH)
            except Exception: pass

        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
        os.makedirs(BASE_NOTES_PATH, exist_ok=True)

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

        self.update_theme_dependent_styles()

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

        self.mode_segmented_button = ctk.CTkSegmentedButton(
            self.bottom_frame,
            values=[m.capitalize() for m in self.modes],
            command=self.switch_mode_by_name)
        self.mode_segmented_button.set(self.modes[self.current_mode_index].capitalize())
        self.mode_segmented_button.grid(row=0, column=0, padx=(0, 10))

        self.append_button = ctk.CTkButton(self.bottom_frame, text="Append", command=self.append_data, width=100)
        self.append_button.grid(row=0, column=2, sticky="e")

        self._update_ui_for_mode()
        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())

    def update_theme_dependent_styles(self):
        """Updates styles that depend on the current light/dark theme."""
        hover_bg_color = "#E0EFFF" if ctk.get_appearance_mode() == "Light" else "#4A4A4A"
        self.context_text.tag_config("hover", background=hover_bg_color)

    def _force_foreground(self):
        try:
            self.root.attributes("-topmost", True)
            self.root.update_idletasks()
            win32gui.SetForegroundWindow(self.root.winfo_id())
            self.root.attributes("-topmost", False)
        except Exception: pass

    def set_captured_text(self, text):
        self.context_text.delete("1.0", "end")
        self.context_text.insert("end", text if text else CAPTURE_FAILED_TEXT)
        self.term_entry.focus_set()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()

    def update_content(self, new_text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert("1.0", new_text if new_text else CAPTURE_FAILED_TEXT)
        self.term_entry.delete(0, tk.END)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        self.term_entry.focus_set()

    def edit_context(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        self.context_text.focus_set()

    def switch_mode_by_name(self, mode_name: str):
        """Switches mode based on button click and is the SINGLE entry point for UI updates."""
        try:
            self.current_mode_index = [m.capitalize() for m in self.modes].index(mode_name)
            # This is now the only function that calls the UI update logic.
            self._update_ui_for_mode()
        except ValueError:
            pass

    def get_current_mode(self) -> str:
        return self.modes[self.current_mode_index]

    def switch_mode(self, event=None):
        """Switches mode via hotkey (PgUp/PgDown) and updates the UI button."""
        if event and getattr(event, "keysym", "") == "Prior": # PageUp
            self.current_mode_index = (self.current_mode_index - 1) % len(self.modes)
        else: # PageDown
            self.current_mode_index = (self.current_mode_index + 1) % len(self.modes)
        
        new_mode_name = self.modes[self.current_mode_index].capitalize()
        
        # Setting the button's value will trigger its command (switch_mode_by_name),
        # ensuring the UI update logic runs exactly once through a single, reliable path.
        self.mode_segmented_button.set(new_mode_name)

    def append_data(self, event=None):
        mode = self.get_current_mode()
        context = self.context_text.get("1.0", tk.END).strip()
        if CAPTURE_FAILED_TEXT in context or not context:
            self.close_window()
            return
        
        terms = self.term_entry.get().strip()
        tags = self.tag_entry.get().strip()
        self._save_last_tags() # Save the tags for headless mode

        # NEW: All modes now go through the central AI processor
        print("Handing off capture to AI Processor in background...")
        threading.Thread(
                target=ai_processor.main_process_capture,
                args=(mode, context, terms, tags)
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
            print("Error saving last mode:", e)

    def _update_ui_for_mode(self):
        """Updates all UI elements based on the current mode. Contains the new robust tag logic."""
        self._save_last_mode() # Save the user's explicit choice
        
        current_mode = self.get_current_mode()
        
        # --- Term Entry Logic (unchanged) ---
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
            # If the current mode is "words", ensure "vocabulary" is present.
            current_tags_text = self.tag_entry.get()
            # Split by comma, strip whitespace from each tag, and filter out empty strings
            tags_list = [tag.strip() for tag in current_tags_text.split(',') if tag.strip()]
            if "vocabulary" not in tags_list:
                tags_list.append("vocabulary")
            # Rejoin and set the text
            new_tags_text = ", ".join(tags_list)
            if new_tags_text != current_tags_text:
                self.tag_entry.delete(0, tk.END)
                self.tag_entry.insert(0, new_tags_text)
        else:
            # For any other mode, REMOVE "vocabulary" if it exists.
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
        print(f"Loaded {len(self.all_tags)} unique tags for autocomplete.")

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
        
    def _on_tags_key_release(self, event=None):
        pass

    def _on_tab_complete(self, event=None):
        current_text = self.tag_entry.get()
        cursor_pos = self.tag_entry.index(ctk.INSERT)
        
        start_of_tag = current_text.rfind(',', 0, cursor_pos) + 1
        while start_of_tag < len(current_text) and current_text[start_of_tag] == ' ':
            start_of_tag += 1
            
        tag_prefix = current_text[start_of_tag:cursor_pos].lower()

        if not tag_prefix:
            return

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
        except tk.TclError:
            return None, None, None

    def _on_motion(self, event):
        if self.term_entry.cget("state") == "disabled":
            return
        word, start, end = self._get_word_at_mouse(event)
        current_range = (start, end) if word else None
        if current_range == self._last_hover_range:
            return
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
