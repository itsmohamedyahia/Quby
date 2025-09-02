import sys
import os
import ctypes
import threading
import tkinter as tk
from tkinter import messagebox
import keyboard
import pyperclip
import time
import win32gui
import win32con
import win32clipboard
import string
import json
import database
import ai_processor
import dashboard_ui
import browser_ui
import paths
from tkinter import ttk

CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

# --- Global Window Instances ---
dashboard_instance = None
app_instance = None
settings_window = None
browser_instance = None
tray_icon = None

# --- UI and Tray Libraries ---
try:
    import customtkinter as ctk
except ImportError:
    print("FATAL ERROR: customtkinter library not found.")
    sys.exit(1)
try:
    from PIL import Image, ImageDraw
    import pystray
except ImportError:
    print("WARNING: pystray or Pillow library not found. Tray icon will not be available.")
    Image = None
    pystray = None

# --- App Setup ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(u"com.yourname.learningapp.refactored.installer")
    except Exception:
        pass

# --- CHANGE: All path definitions are now handled by the 'paths' module ---
# The old path logic here has been removed. We just use the imported constants.
ICON_PATH = paths.ICON_PATH
BASE_NOTES_PATH = paths.BASE_NOTES_PATH
# --- END CHANGE ---

# --- Settings ---
SETTINGS = { "allow_multiple_instances": False, "no_gui_in_learned_mode": True, "ui_theme": "dark" }
# CHANGE: Use path from the paths module
SETTINGS_FILE = paths.SETTINGS_FILE
LAST_MODE_FILE = paths.LAST_MODE_FILE
LAST_TAGS_FILE = paths.LAST_TAGS_FILE
# END CHANGE

# --- Hotkeys ---
# CHANGE: Use path from the paths module
HOTKEYS_FILE = paths.HOTKEYS_FILE
DEFAULT_HOTKEYS = { "capture": "ctrl+alt+s", "manual":  "ctrl+alt+q", "toggle":  "ctrl+alt+g", "edit":    "ctrl+alt+e" }
HOTKEYS = DEFAULT_HOTKEYS.copy()
hotkey_handles = []

last_pending_snippet = {'id': None, 'timer': None}


# --- AI Settings ---
AI_CONFIG_FILE = paths.AI_CONFIG_FILE
DEFAULT_AI_CONFIG = {
    "model_name": "gemini-2.5-flash-lite",
    "deconstruction_prompts": {
        "words_no_terms": "what does the word or expression \"{context}\" mean in arabic? provide one or more clear definitions. For each definition, provide at least one real-world english sentence example that uses the word/expression. Present the output as a single JSON object with a \"question\" key and an \"answer\" key. The question should be the word/expression itself.",
        "words_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this sentence: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.",
        "questions_no_terms": "Take the following question and provide a concise, accurate answer. Rephrase the original question if necessary for clarity. Present the output as a single JSON object with a \"question\" key and an \"answer\" key. The question is: \"{context}\"",
        "questions_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this question: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.",
        "learned_atomic": "Extract atomic facts from the text below. Each fact should be a distinct question-answer pair. Present the output as a JSON array of objects, where each object has a \"question\" key and an \"answer\" key.\n\nHere's the text:\n\n{context}"
    },
    "synthesis_prompts": {
        "default": "These two facts are related. Create a higher-level question that requires understanding both facts to answer correctly. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.",
        "learned_level_2": "These two level 2 facts are related. Create a 'compare and contrast' question based on them. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.",
        "words_level_2": "Combine these two level 2 vocabulary words into a single complex sentence and ask for the definition of both. Present the output as a single JSON object with a \"question\" key and an \"answer\" key."
    },
    "synthesis_review_delay_days": {
        "default": "1",
        "2": "4",
        "3": "8",
        "4": "16",
        "5": "24",
        "6": "32",
        "7": "48",
        "8": "72"
    }
}
AI_CONFIG = DEFAULT_AI_CONFIG.copy()

# -------------------------
# Settings load/save (Now with Self-Healing)
# -------------------------
def load_settings():
    # CHANGE: The file path is now from the paths module
    if not os.path.exists(SETTINGS_FILE):
        print(f"Settings file not found. Creating default at {SETTINGS_FILE}")
        save_settings() # Create file with default values

    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if "=" not in line: continue
                k, v = line.strip().split("=", 1)
                if k in SETTINGS:
                    if isinstance(SETTINGS[k], bool):
                        SETTINGS[k] = (v.lower() == "true")
                    else:
                        SETTINGS[k] = v
    except Exception as e:
        print(f"Error loading settings: {e}")
    apply_ui_theme()

def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            for k, v in SETTINGS.items():
                f.write(f"{k}={v}\n")
    except Exception as e:
        print(f"Error saving settings: {e}")

def load_hotkeys():
    global HOTKEYS
    if not os.path.exists(HOTKEYS_FILE):
        print(f"Hotkeys file not found. Creating default at {HOTKEYS_FILE}")
        save_hotkeys() # Create file with default values

    try:
        with open(HOTKEYS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                HOTKEYS.update(data)
    except Exception as e:
        print(f"Error loading hotkeys: {e}")

def save_hotkeys():
    try:
        with open(HOTKEYS_FILE, "w", encoding="utf-8") as f:
            json.dump(HOTKEYS, f, indent=2)
    except Exception as e:
        print(f"Error saving hotkeys: {e}")

def load_ai_config():
    global AI_CONFIG
    if not os.path.exists(AI_CONFIG_FILE):
        print(f"AI config file not found. Creating default at {AI_CONFIG_FILE}")
        save_ai_config() # Create file with default values

    try:
        with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                AI_CONFIG.update(data) # Update instead of overwrite
    except Exception as e:
        print(f"Error loading AI config: {e}")

def save_ai_config():
    try:
        with open(AI_CONFIG_FILE, "w", encoding="utf-8") as f:
            # Save the current state of AI_CONFIG, which might have user changes
            json.dump(AI_CONFIG, f, indent=4)
    except Exception as e:
        print(f"Error saving AI config: {e}")

def apply_ui_theme():
    theme = SETTINGS.get("ui_theme", "dark").lower()
    ctk.set_appearance_mode("Light" if theme == "light" else "Dark")

    # IMPROVEMENT: Notify all potentially open windows to update theme-dependent styles.
    for window_instance in [app_instance, dashboard_instance, settings_window, browser_instance]:
        if window_instance:
            # Handle both CTkToplevel (root) and regular windows (win)
            window_widget = getattr(window_instance, 'root', getattr(window_instance, 'win', None))
            if window_widget and window_widget.winfo_exists() and hasattr(window_instance, 'update_theme_dependent_styles'):
                window_instance.update_theme_dependent_styles()

def toggle_no_gui_setting():
    SETTINGS["no_gui_in_learned_mode"] = not SETTINGS["no_gui_in_learned_mode"]
    save_settings()
    status = "ENABLED" if SETTINGS["no_gui_in_learned_mode"] else "DISABLED"
    print(f"No GUI in Learned Mode is now: {status}")
    if tray_icon:
        tray_icon.update_menu()

def load_ai_config():
    global AI_CONFIG
    try:
        with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                for key in DEFAULT_AI_CONFIG:
                    AI_CONFIG[key] = data.get(key, DEFAULT_AI_CONFIG[key])
    except (FileNotFoundError, json.JSONDecodeError):
        save_ai_config()
    except Exception as e:
        print(f"Error loading AI config: {e}")
        
# -------------------------
# Register/Unregister hotkeys
# -------------------------
def unregister_hotkeys():
    global hotkey_handles
    for handle in hotkey_handles:
        try:
            keyboard.remove_hotkey(handle)
        except Exception:
            pass
    hotkey_handles = []

def register_hotkeys():
    global hotkey_handles
    unregister_hotkeys()
    print("Attempting to register hotkeys...") # <-- ADD THIS

    try:
        # Add a print statement to each lambda
        h1 = keyboard.add_hotkey(HOTKEYS["capture"], lambda: (print("Capture hotkey triggered!"), hidden_root.after(0, trigger_capture, False)), suppress=True)
        h2 = keyboard.add_hotkey(HOTKEYS["manual"], lambda: (print("Manual hotkey triggered!"), hidden_root.after(0, trigger_capture, True)), suppress=True)
        h3 = keyboard.add_hotkey(HOTKEYS["toggle"], lambda: (print("Toggle hotkey triggered!"), hidden_root.after(0, toggle_no_gui_setting)), suppress=True)
        h4 = keyboard.add_hotkey(HOTKEYS["edit"], lambda: (print("Edit hotkey triggered!"), hidden_root.after(0, trigger_edit)), suppress=True)
        hotkey_handles.extend([h1, h2, h3, h4])
        print("Hotkeys registered successfully.") # <-- ADD THIS
    except Exception as e:
        print(f"FATAL: Failed to register one or more hotkeys: {e}") # <-- ADD THIS

# -------------------------
# UI class
# -------------------------
def update_status_bar(message):
    """Global callback to update the dashboard status bar if it's open."""
    if dashboard_instance and dashboard_instance.root.winfo_exists():
        dashboard_instance.update_status(message)
    print(f"[Status] {message}") # Also print to console for logging

def open_dashboard():
    global dashboard_instance, hidden_root
    if not (dashboard_instance and dashboard_instance.root.winfo_exists()):
        dashboard_ui.ICON_PATH = ICON_PATH
        dashboard_instance = dashboard_ui.DashboardWindow(hidden_root)
        # Give the app a moment to create the window before the first status update
        hidden_root.after(500, lambda: update_status_bar("Dashboard loaded. Ready."))
    else:
        dashboard_instance.show()
        
class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = ctk.CTkToplevel(master)
        self.root.title("Text Processor")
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

# -------------------------
# Clipboard & App Triggers
# -------------------------
def get_clipboard_text():
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            data = ""
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_TEXT):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT).decode("utf-8", errors="ignore")
            return data
        except Exception: time.sleep(0.05)
        finally:
            try: win32clipboard.CloseClipboard()
            except Exception: pass
    return ""

def capture_selected_text():
    original_clipboard = get_clipboard_text()
    pyperclip.copy("")
    time.sleep(0.05)
    keyboard.press_and_release("ctrl+c")
    time.sleep(0.1)
    selected_text = get_clipboard_text()
    pyperclip.copy(original_clipboard)
    return selected_text.strip()

def on_app_closed():
    global app_instance
    app_instance = None
    print("Window closed. Ready for next capture.")

def trigger_capture(is_manual_open=False):
    global app_instance
    print(f"--- trigger_capture called (is_manual_open={is_manual_open}) ---") # <-- ADD THIS

    if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
        last_mode = ""
        try:
            with open(LAST_MODE_FILE, "r", encoding="utf-8") as f:
                last_mode = f.read().strip()
        except Exception:
            # If the file doesn't exist, we can't do headless mode.
            pass
        
        # If we successfully read a mode, proceed with headless capture
        if last_mode:
            selected_text = capture_selected_text()
            if selected_text:
                process_headless_capture(selected_text, last_mode)
            else:
                print("Capture for headless append failed (no text).")
            return # IMPORTANT: Exit the function after headless processing

    # If not in headless mode, or if it was a manual open, show the GUI
    if app_instance and app_instance.root.winfo_exists():
        selected_text = "" if is_manual_open else capture_selected_text()
        app_instance.update_content(selected_text)
    else:
        selected_text = "" if is_manual_open else capture_selected_text()
        app_instance = TextProcessorApp(hidden_root, on_app_closed)
        app_instance.set_captured_text(selected_text)

def trigger_edit():
    global app_instance, last_pending_snippet
    
    if last_pending_snippet['timer'] is not None:
        print(f"Edit requested. Cancelling processing for snippet ID {last_pending_snippet['id']}.")
        last_pending_snippet['timer'].cancel()
        last_pending_snippet['timer'] = None

    if app_instance and app_instance.root.winfo_exists():
        app_instance.edit_context()
    else:
        app_instance = TextProcessorApp(hidden_root, on_app_closed)
        if last_pending_snippet['id'] is not None:
            conn = database.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT content FROM snippets WHERE id = ?", (last_pending_snippet['id'],))
            row = cursor.fetchone()
            conn.close()
            if row:
                app_instance.set_captured_text(row['content'])
        else:
             app_instance.set_captured_text("")
        app_instance.edit_context()

# -------------------------
# Settings window
# -------------------------
# class SettingsWindow:
#     def __init__(self, master):
#         self.win = ctk.CTkToplevel(master)
#         self.win.title("Settings")
        
#         if os.path.exists(ICON_PATH):
#             try: self.win.iconbitmap(ICON_PATH)
#             except Exception: pass

#         self.win.geometry("520x480")
#         self.win.grid_columnconfigure(0, weight=1)
#         self.win.grid_rowconfigure(0, weight=1)

#         self.tab_view = ctk.CTkTabview(self.win)
#         self.tab_view.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
#         self.tab_view.add("General")
#         self.tab_view.add("Capturer")
#         self.tab_view.add("AI")
#         self.tab_view.add("Review")
        
#         self.populate_general_tab(self.tab_view.tab("General"))
#         self.populate_capturer_tab(self.tab_view.tab("Capturer"))
#         self.populate_ai_tab(self.tab_view.tab("AI"))
#         ctk.CTkLabel(self.tab_view.tab("Review"), text="Review settings will be available here in a future update.").pack(expand=True, padx=20, pady=20)

#         btn_frame = ctk.CTkFrame(self.win, fg_color="transparent")
#         btn_frame.grid(row=1, column=0, pady=15, sticky="ew")
#         btn_frame.grid_columnconfigure(0, weight=1)
#         inner_btn_frame = ctk.CTkFrame(btn_frame, fg_color="transparent")
#         inner_btn_frame.grid(row=0, column=0)
#         ctk.CTkButton(inner_btn_frame, text="Apply", command=self.apply).pack(side="left", padx=6)
#         ctk.CTkButton(inner_btn_frame, text="Reset to Defaults", command=self.reset_defaults).pack(side="left", padx=6)
#         ctk.CTkButton(inner_btn_frame, text="Close", command=self.close, fg_color="#5A5A5A").pack(side="left", padx=6)

#         self.win.protocol("WM_DELETE_WINDOW", self.close)
#         self.win.transient(master)
#         self.win.grab_set()

#     def populate_general_tab(self, tab):
#         tab.grid_columnconfigure(1, weight=1)
#         ctk.CTkLabel(tab, text="UI Theme:", anchor="w").grid(row=0, column=0, padx=10, pady=(15, 10), sticky="w")
#         self.theme_var = ctk.StringVar(value=SETTINGS.get("ui_theme", "dark"))
#         theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
#         theme_frame.grid(row=0, column=1, columnspan=2, padx=6, sticky="ew")
#         ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
#         ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)

#     def populate_capturer_tab(self, tab):
#         tab.grid_columnconfigure(1, weight=1)
#         row = 0
#         self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
#         ctk.CTkCheckBox(tab, text="Enable No-GUI mode for Snippets", variable=self.no_gui_var).grid(row=row, column=0, columnspan=2, padx=10, pady=15, sticky="w")
#         row += 1
#         ctk.CTkLabel(tab, text="Edit hotkeys (e.g., 'ctrl+alt+s'):", anchor="w").grid(row=row, column=0, columnspan=3, padx=10, pady=(15, 8), sticky="w")
#         row += 1
#         self.entries = {}
#         hotkey_labels = {"capture": "Capture selected text", "manual": "Open blank editor", "toggle": "Toggle No-GUI Mode", "edit": "Edit last snippet"}
#         for key, label in hotkey_labels.items():
#             ctk.CTkLabel(tab, text=label, anchor="w").grid(row=row, column=0, padx=10, pady=5, sticky="w")
#             e = ctk.CTkEntry(tab)
#             e.grid(row=row, column=1, padx=6, sticky="ew")
#             e.insert(0, HOTKEYS.get(key, DEFAULT_HOTKEYS[key]))
#             self.entries[key] = e
#             btn = ctk.CTkButton(tab, text="Default", width=80, command=lambda k=key, entry=e: (entry.delete(0, "end"), entry.insert(0, DEFAULT_HOTKEYS[k])))
#             btn.grid(row=row, column=2, padx=(0, 10))
#             row += 1

#     def populate_ai_tab(self, tab):
#         tab.grid_columnconfigure(0, weight=1)
#         tab.grid_rowconfigure(1, weight=1)
#         tab.grid_rowconfigure(3, weight=1)
#         model_frame = ctk.CTkFrame(tab, fg_color="transparent")
#         model_frame.grid(row=0, column=0, padx=10, pady=(15, 10), sticky="ew")
#         model_frame.grid_columnconfigure(1, weight=1)
#         ctk.CTkLabel(model_frame, text="AI Model Name:", anchor="w").grid(row=0, column=0, padx=(0, 10))
#         self.ai_model_entry = ctk.CTkEntry(model_frame)
#         self.ai_model_entry.grid(row=0, column=1, sticky="ew")
#         self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))
#         atomic_frame = ctk.CTkFrame(tab, fg_color="transparent")
#         atomic_frame.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
#         atomic_frame.grid_columnconfigure(0, weight=1)
#         atomic_frame.grid_rowconfigure(1, weight=1)
#         atomic_top_bar = ctk.CTkFrame(atomic_frame, fg_color="transparent")
#         atomic_top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 5))
#         ctk.CTkLabel(atomic_top_bar, text="Atomic Deconstruction Prompt:", anchor="w").pack(side="left")
#         ctk.CTkButton(atomic_top_bar, text="Reset", width=60, command=self.reset_atomic_prompt).pack(side="right")
#         self.atomic_prompt_text = ctk.CTkTextbox(atomic_frame, wrap="word", height=120)
#         self.atomic_prompt_text.grid(row=1, column=0, sticky="nsew")
#         self.atomic_prompt_text.insert("1.0", AI_CONFIG.get("atomic_prompt", ""))
#         synthesis_frame = ctk.CTkFrame(tab, fg_color="transparent")
#         synthesis_frame.grid(row=2, column=0, padx=10, pady=(10, 5), sticky="nsew")
#         synthesis_frame.grid_columnconfigure(0, weight=1)
#         synthesis_frame.grid_rowconfigure(1, weight=1)
#         synthesis_top_bar = ctk.CTkFrame(synthesis_frame, fg_color="transparent")
#         synthesis_top_bar.grid(row=0, column=0, sticky="ew", pady=(0, 5))
#         ctk.CTkLabel(synthesis_top_bar, text="Synthesis Prompt:", anchor="w").pack(side="left")
#         ctk.CTkButton(synthesis_top_bar, text="Reset", width=60, command=self.reset_synthesis_prompt).pack(side="right")
#         self.synthesis_prompt_text = ctk.CTkTextbox(synthesis_frame, wrap="word", height=120)
#         self.synthesis_prompt_text.grid(row=1, column=0, sticky="nsew")
#         self.synthesis_prompt_text.insert("1.0", AI_CONFIG.get("synthesis_prompt", ""))

#     def reset_atomic_prompt(self): self.atomic_prompt_text.delete("1.0", "end"); self.atomic_prompt_text.insert("1.0", DEFAULT_AI_CONFIG["atomic_prompt"])
#     def reset_synthesis_prompt(self): self.synthesis_prompt_text.delete("1.0", "end"); self.synthesis_prompt_text.insert("1.0", DEFAULT_AI_CONFIG["synthesis_prompt"])
#     def close(self): global settings_window; settings_window = None; self.win.destroy()
#     def apply(self):
#         general_settings_changed, hotkeys_changed, ai_config_changed = False, False, False
#         if self.theme_var.get() != SETTINGS.get("ui_theme", "dark"): SETTINGS["ui_theme"] = self.theme_var.get(); general_settings_changed = True
#         if self.no_gui_var.get() != SETTINGS["no_gui_in_learned_mode"]: SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get(); general_settings_changed = True
#         new_hotkeys = {k: e.get().strip().lower() for k, e in self.entries.items()}
#         if any(not v for v in new_hotkeys.values()): messagebox.showerror("Invalid hotkey", "Hotkeys cannot be empty.", parent=self.win); return
#         if any(new_hotkeys[k] != HOTKEYS.get(k) for k in new_hotkeys): hotkeys_changed = True
#         if self.ai_model_entry.get().strip() != AI_CONFIG["model_name"]: ai_config_changed = True
#         if self.atomic_prompt_text.get("1.0", "end").strip() != AI_CONFIG["atomic_prompt"]: ai_config_changed = True
#         if self.synthesis_prompt_text.get("1.0", "end").strip() != AI_CONFIG["synthesis_prompt"]: ai_config_changed = True
#         if not (general_settings_changed or hotkeys_changed or ai_config_changed): messagebox.showinfo("No Changes", "No changes were detected.", parent=self.win); return
#         if general_settings_changed: save_settings(); apply_ui_theme(); print("General settings saved.")
#         if hotkeys_changed: HOTKEYS.update(new_hotkeys); save_hotkeys(); hidden_root.after(0, register_hotkeys); print("Hotkeys saved.")
#         if ai_config_changed: AI_CONFIG["model_name"] = self.ai_model_entry.get().strip(); AI_CONFIG["atomic_prompt"] = self.atomic_prompt_text.get("1.0", "end").strip(); AI_CONFIG["synthesis_prompt"] = self.synthesis_prompt_text.get("1.0", "end").strip(); save_ai_config(); print("AI Config saved.")
#         messagebox.showinfo("Success", "All changes have been saved successfully.", parent=self.win)
#     def reset_defaults(self):
#         self.theme_var.set("dark")
#         self.no_gui_var.set(True)
#         for k, entry in self.entries.items(): entry.delete(0, "end"); entry.insert(0, DEFAULT_HOTKEYS[k])
#         self.ai_model_entry.delete(0, "end"); self.ai_model_entry.insert(0, DEFAULT_AI_CONFIG["model_name"]); self.reset_atomic_prompt(); self.reset_synthesis_prompt()

# def open_settings_window():
#     global settings_window
#     if not (settings_window and settings_window.win.winfo_exists()):
#         settings_window = SettingsWindow(hidden_root)
#     settings_window.win.deiconify()
#     settings_window.win.lift()
#     settings_window.win.focus_force()

class SettingsWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Settings")
        self.win.geometry("800x650")
        if os.path.exists(paths.ICON_PATH):
            try: self.win.iconbitmap(paths.ICON_PATH)
            except Exception: pass
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.transient(master)
        self.win.grab_set()

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        self.tab_view = ctk.CTkTabview(self.win)
        self.tab_view.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.tab_view.add("General")
        self.tab_view.add("Prompts")
        self.tab_view.add("Review")
        
        self.populate_general_tab(self.tab_view.tab("General"))
        self.populate_prompts_tab(self.tab_view.tab("Prompts"))
        self.populate_review_tab(self.tab_view.tab("Review"))
        
        btn_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        btn_frame.grid(row=1, column=0, pady=(5, 10), padx=10, sticky="e")
        ctk.CTkButton(btn_frame, text="Save & Close", command=self.save_and_close).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Reset All Defaults", command=self.reset_defaults).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Cancel", command=self.close, fg_color="#5A5A5A").pack(side="left", padx=5)

    def populate_general_tab(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(tab, text="UI Theme:", anchor="w").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.theme_var = ctk.StringVar(value=SETTINGS.get("ui_theme", "dark"))
        theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
        theme_frame.grid(row=0, column=1, padx=6, sticky="ew")
        ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
        ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)

        self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
        ctk.CTkCheckBox(tab, text="Enable No-GUI mode for captures", variable=self.no_gui_var).grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky="w")

        ctk.CTkLabel(tab, text="AI Model Name:", anchor="w").grid(row=2, column=0, padx=10, pady=10, sticky="w")
        self.ai_model_entry = ctk.CTkEntry(tab)
        self.ai_model_entry.grid(row=2, column=1, padx=6, sticky="ew")
        self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))

        ctk.CTkLabel(tab, text="Hotkeys:", font=ctk.CTkFont(weight="bold")).grid(row=3, column=0, columnspan=2, padx=10, pady=(20, 5), sticky="w")
        
        self.hotkey_entries = {}
        hotkey_labels = {"capture": "Capture text", "manual": "Open blank editor", "toggle": "Toggle No-GUI Mode", "edit": "Edit last snippet"}
        for i, (key, label) in enumerate(hotkey_labels.items()):
            ctk.CTkLabel(tab, text=label).grid(row=4 + i, column=0, padx=10, pady=5, sticky="w")
            entry = ctk.CTkEntry(tab)
            entry.insert(0, HOTKEYS.get(key, ""))
            entry.grid(row=4 + i, column=1, padx=6, sticky="ew")
            self.hotkey_entries[key] = entry

    def populate_prompts_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1) 
        tab.grid_rowconfigure(3, weight=1)
        
        ctk.CTkLabel(tab, text="Deconstruction Prompts (for initial capture)", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=10, pady=(10, 5), sticky="w")
        
        decon_frame = ctk.CTkScrollableFrame(tab, label_text="Edit prompts used when you first capture text")
        decon_frame.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        decon_frame.grid_columnconfigure(1, weight=1)
        
        self.decon_prompt_entries = {}
        self.decon_prompts_data = AI_CONFIG.get("deconstruction_prompts", {}).copy()
        for i, (key, value) in enumerate(self.decon_prompts_data.items()):
            ctk.CTkLabel(decon_frame, text=key).grid(row=i, column=0, padx=5, pady=5, sticky="w")
            entry = ctk.CTkTextbox(decon_frame, height=80, wrap="word")
            entry.insert("1.0", value)
            entry.grid(row=i, column=1, padx=5, pady=5, sticky="ew")
            self.decon_prompt_entries[key] = entry
            
        ctk.CTkLabel(tab, text="Synthesis Prompts (for merging mature cards)", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, padx=10, pady=(10, 5), sticky="w")
        
        synth_frame = ctk.CTkFrame(tab)
        synth_frame.grid(row=3, column=0, padx=10, pady=5, sticky="nsew")
        synth_frame.grid_columnconfigure(0, weight=1)
        synth_frame.grid_rowconfigure(0, weight=1)

        self.synth_prompts_data = AI_CONFIG.get("synthesis_prompts", {}).copy()
        
        notebook = ctk.CTkTabview(synth_frame)
        notebook.pack(fill="both", expand=True)
        table_tab = notebook.add("Rules")
        editor_tab = notebook.add("Edit Prompt")
        
        self.synth_tree = ttk.Treeview(table_tab, columns=("Key", "Prompt"), show="headings")
        self.synth_tree.heading("Key", text="Rule Key (e.g., learned_level_2)")
        self.synth_tree.heading("Prompt", text="Prompt (Truncated)")
        self.synth_tree.column("Key", width=200, stretch=False)
        self.synth_tree.pack(side="left", fill="both", expand=True, padx=5, pady=5)
        
        for key, value in self.synth_prompts_data.items():
            self.synth_tree.insert("", "end", values=(key, value[:80] + "..."))

        self.synth_editor_label = ctk.CTkLabel(editor_tab, text="Select a rule to edit its prompt")
        self.synth_editor_label.pack(pady=5)
        self.synth_prompt_editor = ctk.CTkTextbox(editor_tab, wrap="word", height=150)
        self.synth_prompt_editor.pack(fill="x", expand=True, padx=5, pady=5)
        self.synth_prompt_editor.configure(state="disabled")

        self.synth_tree.bind("<<TreeviewSelect>>", self.on_synth_rule_select)
        self.synth_prompt_editor.bind("<KeyRelease>", self.on_synth_prompt_edit)

        btn_bar = ctk.CTkFrame(table_tab)
        btn_bar.pack(side="left", fill="y", padx=5, pady=5)
        ctk.CTkButton(btn_bar, text="Add Rule", command=self.add_synth_rule).pack(pady=5)
        ctk.CTkButton(btn_bar, text="Remove Rule", command=self.remove_synth_rule).pack(pady=5)

    def on_synth_rule_select(self, event):
        selected_item = self.synth_tree.focus()
        if not selected_item: return
        self.current_synth_key = self.synth_tree.item(selected_item, "values")[0]
        prompt_text = self.synth_prompts_data.get(self.current_synth_key, "")
        self.synth_editor_label.configure(text=f"Editing prompt for: {self.current_synth_key}")
        self.synth_prompt_editor.configure(state="normal")
        self.synth_prompt_editor.delete("1.0", "end")
        self.synth_prompt_editor.insert("1.0", prompt_text)

    def on_synth_prompt_edit(self, event):
        if hasattr(self, 'current_synth_key'):
            new_text = self.synth_prompt_editor.get("1.0", "end-1c")
            self.synth_prompts_data[self.current_synth_key] = new_text
            selected_item = self.synth_tree.focus()
            if selected_item: self.synth_tree.item(selected_item, values=(self.current_synth_key, new_text[:80] + "..."))

    def add_synth_rule(self):
        dialog = ctk.CTkInputDialog(text="Enter new rule key (e.g., words_level_3):", title="Add Synthesis Rule")
        new_key = dialog.get_input()
        if new_key and new_key not in self.synth_prompts_data:
            self.synth_prompts_data[new_key] = "Your new prompt here."
            self.synth_tree.insert("", "end", values=(new_key, "Your new prompt here."[:80] + "..."))

    def remove_synth_rule(self):
        selected_item = self.synth_tree.focus()
        if not selected_item: return
        key_to_remove = self.synth_tree.item(selected_item, "values")[0]
        if key_to_remove == "default":
            messagebox.showerror("Error", "Cannot remove the 'default' prompt.", parent=self.win)
            return
        if key_to_remove in self.synth_prompts_data:
            del self.synth_prompts_data[key_to_remove]
            self.synth_tree.delete(selected_item)
            self.synth_prompt_editor.configure(state="disabled")
            self.synth_prompt_editor.delete("1.0", "end")

    ### --- NEW, IMPROVED REVIEW TAB --- ###
    def populate_review_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1) # Allow the table frame to expand
        
        # Explanatory Label
        explanation = ("Here you can set the initial 'cooldown' period for newly synthesized cards.\n"
                       "When a new card is created by merging two mature cards, it will wait this many days before "
                       "appearing in your review queue for the first time. This prevents immediate repetition.")
        ctk.CTkLabel(tab, text=explanation, justify="left").grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        
        ctk.CTkLabel(tab, text="Synthesis Review Delays", font=ctk.CTkFont(weight="bold")).grid(row=1, column=0, padx=10, pady=(10, 5), sticky="w")

        table_frame = ctk.CTkFrame(tab)
        table_frame.grid(row=2, column=0, padx=10, pady=5, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)

        self.delays_data = AI_CONFIG.get("synthesis_review_delay_days", {}).copy()
        
        self.delay_tree = ttk.Treeview(table_frame, columns=("Level", "Delay"), show="headings", selectmode="browse")
        self.delay_tree.heading("Level", text="New Card Level")
        self.delay_tree.heading("Delay", text="Initial Delay (Days)")
        self.delay_tree.column("Level", width=150, stretch=False, anchor="center")
        self.delay_tree.column("Delay", anchor="center")
        self.delay_tree.grid(row=0, column=0, sticky="nsew")

        self.rebuild_delay_tree()

        # Frame for editing
        edit_frame = ctk.CTkFrame(tab)
        edit_frame.grid(row=3, column=0, padx=10, pady=10, sticky="ew")
        ctk.CTkLabel(edit_frame, text="Level:").pack(side="left", padx=(10, 5))
        self.delay_level_entry = ctk.CTkEntry(edit_frame, width=100)
        self.delay_level_entry.pack(side="left")
        ctk.CTkLabel(edit_frame, text="Delay (days):").pack(side="left", padx=(20, 5))
        self.delay_days_entry = ctk.CTkEntry(edit_frame, width=100)
        self.delay_days_entry.pack(side="left")
        
        self.delay_tree.bind("<<TreeviewSelect>>", self.on_delay_rule_select)
        
        btn_bar = ctk.CTkFrame(edit_frame)
        btn_bar.pack(side="right", padx=10)
        ctk.CTkButton(btn_bar, text="Update/Add", command=self.add_or_update_delay_rule).pack(side="left", padx=5)
        ctk.CTkButton(btn_bar, text="Remove Selected", command=self.remove_delay_rule).pack(side="left", padx=5)

    def rebuild_delay_tree(self):
        # Clear existing items
        for item in self.delay_tree.get_children():
            self.delay_tree.delete(item)
        
        # Sort keys for consistent order
        sorted_keys = sorted(self.delays_data.keys(), key=lambda x: (x != 'default', int(x) if x.isdigit() else float('inf')))
        
        for key in sorted_keys:
            self.delay_tree.insert("", "end", iid=key, values=(key, self.delays_data[key]))
    
    def on_delay_rule_select(self, event):
        selected_item_id = self.delay_tree.focus()
        if not selected_item_id: return
        
        level, days = self.delay_tree.item(selected_item_id, "values")
        self.delay_level_entry.delete(0, "end")
        self.delay_level_entry.insert(0, level)
        self.delay_days_entry.delete(0, "end")
        self.delay_days_entry.insert(0, days)

    def add_or_update_delay_rule(self):
        level = self.delay_level_entry.get().strip()
        days = self.delay_days_entry.get().strip()
        
        if not level:
            messagebox.showwarning("Input Error", "Level cannot be empty.", parent=self.win)
            return
        if not days.isdigit():
            messagebox.showwarning("Input Error", "Delay must be a number.", parent=self.win)
            return
            
        self.delays_data[level] = days
        self.rebuild_delay_tree()
        self.delay_level_entry.delete(0, "end")
        self.delay_days_entry.delete(0, "end")

    def remove_delay_rule(self):
        selected_item_id = self.delay_tree.focus()
        if not selected_item_id:
            messagebox.showwarning("Selection Error", "Please select a rule to remove.", parent=self.win)
            return
        
        if selected_item_id == "default":
            messagebox.showerror("Error", "Cannot remove the 'default' delay rule.", parent=self.win)
            return
            
        if selected_item_id in self.delays_data:
            del self.delays_data[selected_item_id]
            self.rebuild_delay_tree()

    def save_and_close(self):
        # General Tab
        SETTINGS["ui_theme"] = self.theme_var.get()
        SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get()
        save_settings()
        apply_ui_theme()

        for key, entry in self.hotkey_entries.items(): HOTKEYS[key] = entry.get()
        save_hotkeys()
        register_hotkeys()

        AI_CONFIG["model_name"] = self.ai_model_entry.get()
        
        # Prompts Tab
        for key, entry in self.decon_prompt_entries.items(): AI_CONFIG["deconstruction_prompts"][key] = entry.get("1.0", "end-1c")
        AI_CONFIG["synthesis_prompts"] = self.synth_prompts_data
        
        # Review Tab
        AI_CONFIG["synthesis_review_delay_days"] = self.delays_data
            
        save_ai_config()
        print("All settings saved.")
        self.close()

    def reset_defaults(self):
        confirmed = messagebox.askyesno("Confirm Reset", 
            "Are you sure you want to reset ALL settings, including prompts and hotkeys, to their original defaults?",
            parent=self.win)
        if not confirmed: return

        global SETTINGS, HOTKEYS, AI_CONFIG
        SETTINGS = { "allow_multiple_instances": False, "no_gui_in_learned_mode": True, "ui_theme": "dark" }
        HOTKEYS = DEFAULT_HOTKEYS.copy()
        AI_CONFIG = json.loads(json.dumps(DEFAULT_AI_CONFIG)) 

        self.populate_general_tab(self.tab_view.tab("General"))
        self.populate_prompts_tab(self.tab_view.tab("Prompts"))
        self.populate_review_tab(self.tab_view.tab("Review"))
        print("Settings have been reset to defaults in the UI. Click 'Save & Close' to apply.")

    def close(self):
        global settings_window
        settings_window = None
        self.win.destroy()

def open_settings_window():
    global settings_window
    if not (settings_window and settings_window.win.winfo_exists()):
        settings_window = SettingsWindow(hidden_root)
    else:
        settings_window.win.lift()
# -------------------------
# Tray functionality
# -------------------------
class TrayIconWrapper:
    def __init__(self, icon_obj): self.icon = icon_obj
    def update_menu(self):
        no_gui_text = "Disable No-GUI for Snippets" if SETTINGS["no_gui_in_learned_mode"] else "Enable No-GUI for Snippets"
        theme_text = "Switch to Light Theme" if SETTINGS.get("ui_theme", "dark") == "dark" else "Switch to Dark Theme"
        self.icon.menu = pystray.Menu(
            pystray.MenuItem("Dashboard", lambda: hidden_root.after(0, open_dashboard), default=True),
            pystray.MenuItem("Show Editor", lambda: hidden_root.after(0, trigger_capture, True)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(theme_text, lambda: hidden_root.after(0, toggle_theme_setting)),
            pystray.MenuItem(no_gui_text, lambda: hidden_root.after(0, toggle_no_gui_setting)),
            pystray.MenuItem("Settings...", lambda: hidden_root.after(0, open_settings_window)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit", lambda: hidden_root.after(0, self.stop))
        )
    def stop(self):
        try:
            # Stop the pystray icon (safe to call from pystray thread)
            self.icon.stop()
        except Exception:
            pass
        # Quit Tk mainloop from the Tk thread
        try:
            hidden_root.after(0, hidden_root.quit)
        except Exception:
            # fallback if hidden_root is missing or after fails
            try:
                hidden_root.quit()
            except Exception:
                pass

def toggle_theme_setting():
    SETTINGS["ui_theme"] = "light" if SETTINGS.get("ui_theme", "dark") == "dark" else "dark"
    save_settings()
    apply_ui_theme()
    if tray_icon: tray_icon.update_menu()

def create_tray_icon():
    global tray_icon
    if pystray is None or Image is None:
        return # Silently fail if libraries are not installed

    # ADDED DIAGNOSTIC
    print("Attempting to create tray icon...")

    try:
        img = Image.open(ICON_PATH)
    except Exception as e:
        print(f"Could not load icon file '{ICON_PATH}': {e}. Using default.")
        img = Image.new('RGB', (64, 64), color='black')
        d = ImageDraw.Draw(img)
        d.text((10, 10), "CF", fill='white')

    icon = pystray.Icon("cognitive_forge", img, "Cognitive Forge")
    tray_icon = TrayIconWrapper(icon)
    tray_icon.update_menu()

    # REVERTED to explicit threading model for reliability
    threading.Thread(target=icon.run, daemon=True).start()
    print("Tray icon thread started.")
    
def process_pending_snippet():
    global last_pending_snippet
    if last_pending_snippet['id'] is None:
        return

    snippet_id = last_pending_snippet['id']
    last_pending_snippet['id'] = None
    last_pending_snippet['timer'] = None

    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT content FROM snippets WHERE id = ?", (snippet_id,))
    row = cursor.fetchone()
    
    if row:
        cursor.execute("UPDATE snippets SET status = 'processed' WHERE id = ?", (snippet_id,))
        conn.commit()
        conn.close()
        
        print(f"Buffer time expired. Processing snippet ID {snippet_id}...")
        context = row['content']
        threading.Thread(target=ai_processor.process_snippet, args=(snippet_id, context)).start()
    else:
        conn.close()

def headless_confirm_no_tags():
    root = tk.Tk()
    root.withdraw()
    root.geometry("1x1+"+str(root.winfo_screenwidth()//2)+"+"+str(root.winfo_screenheight()//2))
    confirmed = messagebox.askyesno(
        "No Tags Provided (Headless)",
        "You are about to save a snippet in headless mode without any tags.\n\nAre you sure you want to continue?",
        icon='warning',
        parent=root
    )
    root.destroy()
    return confirmed

# -------------------------
# Headless Processing Logic
# -------------------------

### CHANGE: New function to handle headless capture for ALL modes
def process_headless_capture(text, mode):
    """Handles headless capture by determining tags and calling the central AI processor."""
    print(f"Processing headless capture for mode: '{mode}'...")
    
    # Get the last used tags from the file
    last_tags_str = ""
    try:
        with open(paths.LAST_TAGS_FILE, "r", encoding="utf-8") as f:
            last_tags_str = f.read().strip()
    except FileNotFoundError: pass

    # In headless mode, 'terms' are not applicable. The context is everything.
    terms = "" 
    context = text

    # The tag logic is now handled inside the central AI processor and DB, 
    # but we can still provide the last known tags as a starting point.
    tags = last_tags_str

    # Call the central processor in the background
    threading.Thread(
        target=ai_processor.main_process_capture,
        args=(mode, context, terms, tags)
    ).start()
        
# -------------------------
# Main
# -------------------------
if __name__ == "__main__":
    # Create the hidden main window that drives the event loop
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    # Initialize database and load all settings
    database.create_tables()
    # For brevity, assuming all load functions are defined above
    load_settings()
    load_hotkeys()
    load_ai_config()

    # Register hotkeys
    register_hotkeys()

    # Create the tray icon in a background thread
    create_tray_icon()

    print("Cognitive Forge is running. Use tray icon or hotkeys.")
    
    # Start the Tkinter event loop. This will block until the app is quit.
    hidden_root.mainloop()

    # Cleanup after mainloop exits
    if tray_icon:
        tray_icon.stop()
    keyboard.unhook_all()
    print("Cognitive Forge has shut down.")