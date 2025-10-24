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
from config_manager import SETTINGS, save_settings
import ui_utils
import app_state

CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = ctk.CTkToplevel(master)
        self.root.title(f"{paths.APP_NAME} - Capture Editor")
        if os.path.exists(paths.ICON_PATH):
            try: self.root.iconbitmap(paths.ICON_PATH)
            except Exception: pass

        self.root.attributes("-topmost", True)

        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
        os.makedirs(paths.BASE_NOTES_PATH, exist_ok=True)

# --- CORRECTED POSITIONING LOGIC ---
        saved_x = SETTINGS.get("capture_win_x", -1)
        saved_y = SETTINGS.get("capture_win_y", -1)
        
        win_width = 450
        win_height = 420

        if saved_x != -1 and saved_y != -1:
            # If a position is saved, use it.
            self.root.geometry(f"{win_width}x{win_height}+{saved_x}+{saved_y}")
        else:
            # Otherwise, use the new robust centering.
            self.root.geometry(f"{win_width}x{win_height}")
            ui_utils.center_window(self.root)
        # --- END CORRECTION ---
        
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
        
        self.show_after_var = ctk.BooleanVar(value=SETTINGS.get("show_cards_after_capture", False))
        self.show_after_checkbox = ctk.CTkCheckBox(
            self.bottom_frame, 
            text="Show cards after processing",
            variable=self.show_after_var
        )
        self.show_after_checkbox.grid(row=0, column=1, padx=10, sticky="w")        

        self.append_button = ctk.CTkButton(self.bottom_frame, text="Append", command=self.append_data, width=100)
        self.append_button.grid(row=0, column=2, sticky="e")

        self.update_theme_dependent_styles()
        self._update_ui_for_mode()
        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())

        # --- NEW: Tab Navigation Setup ---
        self.focus_widgets = [self.term_entry, self.tag_entry, self.context_text]
        for widget in self.focus_widgets:
            widget.bind("<Tab>", self._focus_next_widget)
            widget.bind("<Shift-Tab>", self._focus_prev_widget)

    # --- NEW METHODS for Tab Navigation ---
    def _focus_next_widget(self, event):
        """Moves focus to the next widget in the cycle."""
        current_widget = self.root.focus_get()
        try:
            current_index = self.focus_widgets.index(current_widget)
            next_index = (current_index + 1) % len(self.focus_widgets)
            self.focus_widgets[next_index].focus_set()
        except (ValueError, IndexError):
            # If focus is not on a known widget, default to the first one
            self.focus_widgets[0].focus_set()
        return "break" # Prevents the default tab behavior

    def _focus_prev_widget(self, event):
        """Moves focus to the previous widget in the cycle."""
        current_widget = self.root.focus_get()
        try:
            current_index = self.focus_widgets.index(current_widget)
            prev_index = (current_index - 1) % len(self.focus_widgets)
            self.focus_widgets[prev_index].focus_set()
        except (ValueError, IndexError):
            # If focus is not on a known widget, default to the last one
            self.focus_widgets[-1].focus_set()
        return "break" # Prevents the default tab behavior

    def show_tooltip(self, event):
        """Places the custom tooltip label near the mouse, ensuring it stays within window bounds."""
        x = self.root.winfo_pointerx() - self.root.winfo_rootx() + 15
        y = self.root.winfo_pointery() - self.root.winfo_rooty() + 15
        self.tooltip_widget.update_idletasks() 
        tooltip_width = self.tooltip_widget.winfo_reqwidth()
        window_width = self.root.winfo_width()
        if x + tooltip_width > window_width:
            x = window_width - tooltip_width - 5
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
        # --- FIX: Changed format_bidi_text to the correct function name ---
        formatted_text = ui_utils.process_bidi_text(text)

        self.context_text.delete("1.0", "end")
        if text:
            self.context_text.insert("end", formatted_text)
            self.placeholder_label.place_forget()
        else:
            # If the text is empty, re-show the placeholder.
            self.on_text_entry() # Hide existing label just in case
            self.placeholder_label.place(relx=0.5, rely=0.5, anchor="center")
            self.context_text.bind("<Key>", self.on_text_entry)
        
        self.term_entry.focus_set()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()

    # --- ADD THIS METHOD ---
    def update_content(self, text):
        """Public method to update the content of an already-open window."""
        self.set_captured_text(text)
        
    def update_theme_dependent_styles(self):
        hover_bg_color = "#E0EFFF" if ctk.get_appearance_mode() == "Light" else "#4A4A4A"
        self.context_text.tag_config("hover", background=hover_bg_color)

    def _force_foreground(self):
        try:
            self.root.update_idletasks()
            win32gui.SetForegroundWindow(self.root.winfo_id())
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
        self._update_ui_for_mode()
    
    def append_data(self, event=None):
        mode = self.get_current_mode()
        context = self.context_text.get("1.0", tk.END).strip()
        if not context:
            self.close_window()
            return
        
        terms = self.term_entry.get().strip()
        tags = self.tag_entry.get().strip()
        self._save_last_tags()

        show_cards = self.show_after_var.get()
        SETTINGS["show_cards_after_capture"] = show_cards # Save the preference
        
        threading.Thread(
            target=ai_processor.main_process_capture,
            args=(mode, context, terms, tags, show_cards),
            daemon=True
        ).start()
    
        self.close_window()
    
    def close_window(self):
        # --- SAVE POSITION LOGIC ---
        # Get the window's final top-left corner position
        SETTINGS["capture_win_x"] = self.root.winfo_x()
        SETTINGS["capture_win_y"] = self.root.winfo_y()
        # --- END SAVE POSITION LOGIC ---

        SETTINGS["show_cards_after_capture"] = self.show_after_var.get()
        save_settings()
        self.on_close_callback()
        try: self.root.destroy()
        except Exception: pass

        # Check if all windows are closed and minimize to tray if so
        self.check_and_minimize_to_tray()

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
        # --- FIX: If context is empty, focus the context textbox instead of closing ---
        context = self.context_text.get("1.0", tk.END).strip()
        if not context:
            self.on_text_entry()  # Hide placeholder if it exists
            self.context_text.focus_set()
            return "break"

        if self.root.focus_get() != self.context_text:
            self.append_data(event)
            return "break"

    def _on_ctrl_return_in_text(self, event):
        self.append_data(event)
        return "break"

    def check_and_minimize_to_tray(self):
        """Check if all windows are closed and minimize to tray if so."""
        # Check if any windows are still open
        windows_open = False

        # Check dashboard
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
            windows_open = True

        # Check settings window
        if app_state.settings_window and app_state.settings_window.win.winfo_exists():
            windows_open = True

        # Check browser window
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            windows_open = True

        # Check app instance (capture window)
        if app_state.app_instance and hasattr(app_state.app_instance, 'root') and app_state.app_instance.root.winfo_exists():
            windows_open = True

        # If no windows are open, the app will remain running in the system tray
        # The tray icon is already created and running
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")