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
from config_manager import SETTINGS, save_settings
import ui_utils
import app_state
import custom_tooltip
from paths import LAST_MODE_FILE, LAST_TAGS_FILE, LAST_INSTRUCTIONS_FILE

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

        # --- Window Geometry ---
        saved_x = SETTINGS.get("capture_win_x", -1)
        saved_y = SETTINGS.get("capture_win_y", -1)
        win_width = 450
        win_height = 420
        if saved_x != -1 and saved_y != -1:
            self.root.geometry(f"{win_width}x{win_height}+{saved_x}+{saved_y}")
        else:
            self.root.geometry(f"{win_width}x{win_height}")
            ui_utils.center_window(self.root)
        
        # --- Grid Layout ---
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(1, weight=1)

        # --- Initialize All Instance Variables First ---
        self._last_hover_range = None
        self._saved_terms = ""
        self.all_tags, self.last_tags = [], ""
        self.focus_widgets = []
        self.current_mode_index = 0
        
        # --- Frame Setup ---
        self.top_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.top_frame.grid(row=0, column=0, padx=10, pady=(10, 5), sticky="ew")
        self.top_frame.grid_columnconfigure(0, weight=1)
        self.top_frame.grid_rowconfigure(1, weight=1)

        self.bottom_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        self.bottom_frame.grid(row=2, column=0, padx=10, pady=(5, 10), sticky="ew")
        self.bottom_frame.grid_columnconfigure(1, weight=1)

        # --- Widget Definitions ---
        # Help Icon
        self.help_icon = ctk.CTkLabel(self.top_frame, text="?", font=ctk.CTkFont(size=14, weight="bold"),
                                      fg_color=("gray70", "gray30"), corner_radius=10, width=20, height=20)
        self.help_icon.place(relx=1.0, rely=0, x=-5, y=5, anchor="ne")
        tooltip_text = {
            "Cycle through fields:": "Press Tab to move forward.\nPress Shift+Tab to move backward.",
            "Go to start of text:": "Press Ctrl+Home in the main text area.",
            "Save and Close:": "Press Enter (in fields above text area).\nPress Ctrl+Enter (in the main text area)."
        }
        custom_tooltip.CustomTooltip(self.help_icon, tooltip_text)

        # Standard Mode Widgets
        self.term_label = ctk.CTkLabel(self.top_frame, text="Term(s) (semicolon-separated):", anchor="w")
        self.term_entry = ctk.CTkEntry(self.top_frame)
        self.tag_label = ctk.CTkLabel(self.top_frame, text="Tags (comma-separated):", anchor="w")
        self.tag_entry = ctk.CTkEntry(self.top_frame, placeholder_text="e.g., python, srs, history")
        
        # Free Mode Widgets
        self.instructions_label = ctk.CTkLabel(self.top_frame, text="Instructions (System Prompt):", anchor="w")
        self.instructions_text = ctk.CTkTextbox(self.top_frame, wrap="word", height=80)
        
        # Main Context/Prompt Textbox
        self.context_text = ctk.CTkTextbox(self.root, wrap="word")
        self.context_text.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        
        # Bottom Bar Widgets
        self.modes = ["words", "questions", "learned", "free"]
        self.mode_segmented_button = ctk.CTkSegmentedButton(self.bottom_frame, values=[m.capitalize() for m in self.modes], command=self.switch_mode_by_name)
        self.mode_segmented_button.grid(row=0, column=0, padx=(0, 10))
        
        self.show_after_var = ctk.BooleanVar(value=SETTINGS.get("show_cards_after_capture", False))
        self.show_after_checkbox = ctk.CTkCheckBox(self.bottom_frame, text="Show cards after", variable=self.show_after_var)
        self.show_after_checkbox.grid(row=0, column=1, padx=10, sticky="w")        

        self.append_button = ctk.CTkButton(self.bottom_frame, text="Append", command=self.append_data, width=100)
        self.append_button.grid(row=0, column=2, sticky="e")

        # --- Load Data and Set Initial State ---
        self._load_last_mode()
        self._load_last_tags()
        self._load_last_instructions()
        self.tag_entry.insert(0, self.last_tags)
        self.mode_segmented_button.set(self.modes[self.current_mode_index].capitalize())
        self._default_term_entry_color = self.term_entry.cget("fg_color")
        self._locked_term_entry_color = ("gray80", "gray25")

        # --- Bindings ---
        self.context_text.bind("<Control-Home>", self.move_cursor_to_start)
        self.context_text.bind("<Motion>", self._on_motion)
        self.context_text.bind("<Leave>", self._on_leave)
        self.context_text.bind("<Button-1>", self._on_click)
        self.context_text.bind("<Control-Return>", self._on_ctrl_return_in_text)
        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())
        
        # --- Final UI Setup ---
        self._setup_tab_navigation()
        self.update_theme_dependent_styles()
        self._update_ui_for_mode()

    def _setup_tab_navigation(self):
        """Binds Tab and Shift-Tab events for all relevant widgets."""
        self.term_entry.bind("<Tab>", lambda e: (self.tag_entry.focus_set(), "break")[1])
        self.term_entry.bind("<Shift-Tab>", lambda e: (self.context_text.focus_set(), self.context_text.mark_set("insert", "end"), "break")[1])
        self.tag_entry.bind("<Tab>", lambda e: (self.context_text.focus_set(), self.context_text.mark_set("insert", "end"), "break")[1])
        self.tag_entry.bind("<Shift-Tab>", lambda e: (self.term_entry.focus_set(), "break")[1])
        self.instructions_text.bind("<Tab>", lambda e: (self.context_text.focus_set(), self.context_text.mark_set("insert", "end"), "break")[1])
        self.instructions_text.bind("<Shift-Tab>", lambda e: (self.context_text.focus_set(), self.context_text.mark_set("insert", "end"), "break")[1])
        def context_tab_handler(event):
            mode = self.get_current_mode()
            if mode == 'free': self.instructions_text.focus_set()
            else: self.term_entry.focus_set()
            return "break"
        def context_shift_tab_handler(event):
            mode = self.get_current_mode()
            if mode == 'free': self.instructions_text.focus_set()
            else: self.tag_entry.focus_set()
            return "break"
        self.context_text.bind("<Tab>", context_tab_handler)
        self.context_text.bind("<Shift-Tab>", context_shift_tab_handler)

    def set_captured_text(self, text):
        formatted_text = ui_utils.process_bidi_text(text)
        self.context_text.delete("1.0", "end")
        if text: self.context_text.insert("end", formatted_text)
        self.context_text.mark_set("insert", "end")
        self.context_text.see("end")
        self.context_text.focus_set()
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        def delayed_focus():
            if self.get_current_mode() == 'free': self.instructions_text.focus_set()
            else: self.term_entry.focus_set()
        self.root.after(100, delayed_focus)

    def update_content(self, text):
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
            self.current_mode_index = (self.current_mode_index - 1 + len(self.modes)) % len(self.modes)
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
        if mode == "free":
            instructions = self.instructions_text.get("1.0", tk.END).strip()
            self._save_last_instructions()
            ai_processor.start_new_free_conversation(instructions, context, self.root.master)
        else:
            terms = self.term_entry.get().strip()
            tags = self.tag_entry.get().strip()
            self._save_last_tags()
            show_cards = self.show_after_var.get()
            SETTINGS["show_cards_after_capture"] = show_cards
            threading.Thread(
                target=ai_processor.main_process_capture,
                args=(mode, context, terms, tags, show_cards),
                daemon=True
            ).start()
        self.close_window()
    
    def close_window(self):
        SETTINGS["capture_win_x"] = self.root.winfo_x()
        SETTINGS["capture_win_y"] = self.root.winfo_y()
        SETTINGS["show_cards_after_capture"] = self.show_after_var.get()
        self._save_last_instructions()
        save_settings()
        self.on_close_callback()
        try: self.root.destroy()
        except Exception: pass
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
        is_free_mode = current_mode == "free"
        for widget in [self.term_label, self.term_entry, self.tag_label, self.tag_entry]:
            widget.grid_forget()
        for widget in [self.instructions_label, self.instructions_text]:
            widget.grid_forget()
        if is_free_mode:
            self.instructions_label.grid(row=0, column=0, sticky="w", pady=(0, 2))
            self.instructions_text.grid(row=1, column=0, sticky="nsew")
            self.append_button.configure(text="Start Chat")
            self.show_after_checkbox.grid_forget()
        else:
            self.term_label.grid(row=0, column=0, sticky="w", pady=(0, 2))
            self.term_entry.grid(row=1, column=0, sticky="ew")
            self.tag_label.grid(row=2, column=0, sticky="w", pady=(5, 2))
            self.tag_entry.grid(row=3, column=0, sticky="ew")
            self.append_button.configure(text="Append")
            self.show_after_checkbox.grid(row=0, column=1, padx=10, sticky="w")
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
            if "vocabulary" not in tags_list: tags_list.append("vocabulary")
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

    def _load_last_instructions(self):
        try:
            with open(LAST_INSTRUCTIONS_FILE, "r", encoding="utf-8") as f:
                self.instructions_text.insert("1.0", f.read().strip())
        except FileNotFoundError: pass

    def _save_last_instructions(self):
        current_instructions = self.instructions_text.get("1.0", tk.END).strip()
        try:
            with open(LAST_INSTRUCTIONS_FILE, "w", encoding="utf-8") as f:
                f.write(current_instructions)
        except Exception as e: print(f"Error saving last instructions: {e}")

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

    def move_cursor_to_start(self, event=None):
        self.context_text.mark_set("insert", "1.0")
        self.context_text.see("1.0")
        return "break"
            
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
        context = self.context_text.get("1.0", tk.END).strip()
        if not context:
            self.context_text.focus_set()
            return "break"
        if self.root.focus_get() != self.context_text:
            self.append_data(event)
            return "break"

    def _on_ctrl_return_in_text(self, event):
        self.append_data(event)
        return "break"

    def check_and_minimize_to_tray(self):
        windows_open = False
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists(): windows_open = True
        if app_state.settings_window and app_state.settings_window.win.winfo_exists(): windows_open = True
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists(): windows_open = True
        if app_state.app_instance and hasattr(app_state.app_instance, 'root') and app_state.app_instance.root.winfo_exists(): windows_open = True
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")