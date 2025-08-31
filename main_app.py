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
import database # Our new database handler
import ai_processor
import threading # We need this to run the AI call in the background
import dashboard_ui

CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

dashboard_instance = None

# --- New UI library ---
try:
    import customtkinter as ctk
except ImportError:
    print("Error: customtkinter library not found.")
    print("Please install it using: pip install customtkinter")
    sys.exit(1)

# optional tray libs (Pillow + pystray)
try:
    from PIL import Image, ImageDraw
    import pystray
except Exception:
    Image = None
    pystray = None

# --- CRITICAL: Set theme BEFORE creating any windows ---
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


# --- Windows AppID: must be set early for correct taskbar grouping ---
if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(u"com.yourname.learningapp.improved")
    except Exception:
        pass

# --- Paths: handle PyInstaller onefile bundle vs. normal script ---
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
    BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
else:
    APP_DIR = os.path.abspath(os.path.dirname(__file__))
    BUNDLE_DIR = APP_DIR

SCRIPT_DIR = APP_DIR
ICON_PATH = os.path.join(BUNDLE_DIR, "learning.ico")

# --- Data paths ---
BASE_NOTES_PATH = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Classified", "backlog_for_ai")

# --- Settings ---
SETTINGS = {
    "allow_multiple_instances": False,
    "no_gui_in_learned_mode": True,
    "ui_theme": "dark"
}
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.conf")
LAST_MODE_FILE = os.path.join(SCRIPT_DIR, "last_mode.txt")
LAST_TAGS_FILE = os.path.join(SCRIPT_DIR, "last_tags.txt") # ADD THIS

# Hotkeys persistence
HOTKEYS_FILE = os.path.join(SCRIPT_DIR, "hotkeys.conf")
DEFAULT_HOTKEYS = {
    "capture": "ctrl+alt+s",
    "manual":  "ctrl+alt+q",
    "toggle":  "ctrl+alt+g",
    "edit":    "ctrl+alt+e",
}

HOTKEYS = DEFAULT_HOTKEYS.copy()
hotkey_handles = []

app_instance = None
tray_icon = None

last_pending_snippet = {'id': None, 'timer': None}


# --- AI Settings ---
AI_CONFIG_FILE = os.path.join(SCRIPT_DIR, "ai_config.json")
DEFAULT_AI_CONFIG = {
    "model_name": "gemini-2.5-flash-lite",
    "atomic_prompt": """Extract questions out of the text below. The questions collectively, not necessarily singularly, should test all the information in the text. The answer should  Present the output as a JSON array of objects, where each object has a "question" key and an "answer" key.
Example format:
[
{{
"question": "What is the capital of France?",
"answer": "The capital of France is Paris."
}},
{{
"question": "What is the main function of a CPU?",
"answer": "The main function of a Central Processing Unit (CPU) is to execute instructions and perform calculations."
}}
]
Not a good example:
{{
"question": "What is the axilla and what is its general shape?",
"answer": "The axilla is an irregularly shaped pyramidal area formed by muscles and bones of the shoulder and the lateral surface of the thoracic wall. It is located between the upper limb and the thorax."
}}
Reason: the answer includes the location of the axilla and this was not asked in the question. also, "what is the axilla" could be answered without mentioning what it is formed by. It wouldn't be clear if the user answered incorrectly if he didn't mention those details as they were not asked. Questions and answers should be direct.
Here's the text:

{text_snippet}""",
    "synthesis_prompt": """Below are two cards that I have mastered. I want to create a higher-level card that tests the info of both those cards. The new question can be just one that tests the info in both cards, a case scenario (but that doesn't need knowledge of other concepts outside of the cards), a multiple choice question with choices being part of the question key, or a just a harder question.

Present the output as a single JSON object with a "question" key and an "answer" key.
Example format:
{{
"question": "A developer needs to process a 10GB log file to find lines containing 'ERROR' on a machine with limited RAM. Should they use a list comprehension or a generator expression, and why?",
"answer": "They should use a generator expression. While a list comprehension would also work, it would first load all matching lines into memory, likely causing a MemoryError. A generator expression creates an iterator, processing one line at a time, making it highly memory-efficient and suitable for large files."
}}

Not a good example:
{{
"question": "What is the axilla and what is its general shape?",
"answer": "The axilla is an irregularly shaped pyramidal area formed by muscles and bones of the shoulder and the lateral surface of the thoracic wall. It is located between the upper limb and the thorax."
}}

Reason: the answer includes the location of the axilla and this was not asked in the question. also, "what is the axilla" could be answered without mentioning what it is formed by. It wouldn't be clear if the user answered incorrectly if he didn't mention those details as they were not asked. Questions and answers should be direct.


{facts}"""
}
AI_CONFIG = DEFAULT_AI_CONFIG.copy()


# -------------------------
# Settings load/save
# -------------------------
def load_settings():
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
    except FileNotFoundError:
        save_settings()
    except Exception as e:
        print("Error loading settings:", e)
    apply_ui_theme()

def apply_ui_theme():
    theme = SETTINGS.get("ui_theme", "dark").lower()
    ctk.set_appearance_mode("Light" if theme == "light" else "Dark")

    # --- BUG FIX: If the app window is open, notify it to update its theme-dependent styles. ---
    global app_instance
    if app_instance and hasattr(app_instance, 'root') and app_instance.root.winfo_exists():
        app_instance.update_theme_dependent_styles()

def save_settings():
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            for k, v in SETTINGS.items():
                f.write(f"{k}={v}\n")
    except Exception as e:
        print("Error saving settings:", e)

def load_hotkeys():
    global HOTKEYS
    try:
        with open(HOTKEYS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                for k in DEFAULT_HOTKEYS:
                    HOTKEYS[k] = data.get(k, DEFAULT_HOTKEYS[k])
    except (FileNotFoundError, json.JSONDecodeError):
        save_hotkeys()
    except Exception as e:
        print("Error loading hotkeys:", e)

def save_hotkeys():
    try:
        with open(HOTKEYS_FILE, "w", encoding="utf-8") as f:
            json.dump(HOTKEYS, f, indent=2)
    except Exception as e:
        print("Error saving hotkeys:", e)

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
                # Ensure all keys from default are present
                for key in DEFAULT_AI_CONFIG:
                    AI_CONFIG[key] = data.get(key, DEFAULT_AI_CONFIG[key])
    except (FileNotFoundError, json.JSONDecodeError):
        save_ai_config() # Create the file if it doesn't exist or is invalid
    except Exception as e:
        print(f"Error loading AI config: {e}")

def save_ai_config():
    try:
        with open(AI_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(AI_CONFIG, f, indent=2)
    except Exception as e:
        print(f"Error saving AI config: {e}")
        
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
    try:
        # The keyboard callback runs in a separate thread.
        # GUI operations MUST be scheduled on the main thread via hidden_root.after()
        h1 = keyboard.add_hotkey(HOTKEYS["capture"], lambda: hidden_root.after(0, trigger_capture, False), suppress=True)
        h2 = keyboard.add_hotkey(HOTKEYS["manual"], lambda: hidden_root.after(0, trigger_capture, True), suppress=True)
        h3 = keyboard.add_hotkey(HOTKEYS["toggle"], lambda: hidden_root.after(0, toggle_no_gui_setting), suppress=True)
        h4 = keyboard.add_hotkey(HOTKEYS["edit"], lambda: hidden_root.after(0, trigger_edit), suppress=True)
        hotkey_handles.extend([h1, h2, h3, h4])
    except Exception as e:
        print("Failed to register one or more hotkeys:", e)

# -------------------------
# UI class
# -------------------------
def open_dashboard():
    global dashboard_instance, hidden_root
    if not (dashboard_instance and dashboard_instance.root.winfo_exists()):
        # Pass the icon path to the dashboard
        dashboard_ui.ICON_PATH = ICON_PATH
        dashboard_instance = dashboard_ui.DashboardWindow(hidden_root)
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

        self.root.geometry("450x350")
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
        # --- Autocomplete and Tag Memory Logic ---
        self.all_tags = [] # Will be populated
        self.last_tags = ""
        self._load_last_tags()
        self.tag_entry.insert(0, self.last_tags)

        # Bind events for the new features
        self.tag_entry.bind("<FocusOut>", self._on_tags_focus_out)
        self.tag_entry.bind("<KeyRelease>", self._on_tags_key_release)
        # We return "break" for Tab to prevent the default focus-switching behavior
        self.tag_entry.bind("<Tab>", lambda e: (self._on_tab_complete(e), "break")[1])

        self.tag_entry.grid(row=3, column=0, sticky="ew")

        # Increase window height to fit the new fields
        self.root.geometry("450x420")

        # --- MODIFIED: Added a variable to hold terms during learned mode ---
        self._saved_terms = ""
        self._default_term_entry_color = self.term_entry.cget("fg_color")
        self._locked_term_entry_color = ("gray80", "gray25")

        self.context_text = ctk.CTkTextbox(self.root, wrap="word")
        self.context_text.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")

        # --- BUG FIX: Moved color setting to its own method and call it here. ---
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

    # --- BUG FIX: New method to handle theme-dependent style updates. ---
    def update_theme_dependent_styles(self):
        """Updates styles that depend on the current light/dark theme."""
        if ctk.get_appearance_mode() == "Light":
            # This is the cyan-like color for light mode
            hover_bg_color = "#E0EFFF"
        else:
            # This is the gray color for dark mode
            hover_bg_color = "#4A4A4A"
        
        # This will create the tag if it doesn't exist, or reconfigure it if it does.
        self.context_text.tag_config("hover", background=hover_bg_color)

    def _force_foreground(self):
        try:
            hwnd = int(self.root.winfo_id())
            self.root.attributes("-topmost", True)
            self.root.update_idletasks()
            win32gui.SetForegroundWindow(hwnd)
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
        if CAPTURE_FAILED_TEXT in context or not context:
            self.close_window()
            return
        
        # (Inside append_data, after the CAPTURE_FAILED_TEXT check)
        tags = self.tag_entry.get().strip()

        # --- NEW: Confirmation for empty tags in relevant modes ---
        if mode in ["questions", "learned"] and not tags:
            user_confirmed = messagebox.askyesno(
                "No Tags Provided",
                "You haven't provided any tags. This makes it harder to find and synthesize this knowledge later.\n\nAre you sure you want to continue without tags?",
                icon='warning',
                parent=self.root
            )
            if not user_confirmed:
                print("User cancelled append due to no tags.")
                # Don't close the window, let the user add tags.
                return 
        
        self._save_last_mode()
        self._save_last_tags()
        file_path = os.path.join(BASE_NOTES_PATH, f"{mode}.txt")
        try:
            if mode == "words":
                file_path = os.path.join(BASE_NOTES_PATH, f"{mode}.txt")
                with open(file_path, "a", encoding="utf-8") as f:
                    terms = [t.strip() for t in self.term_entry.get().strip().split(";") if t.strip()]
                    processed_context = context
                    if terms:
                        for term in terms:
                            processed_context = processed_context.replace(term, f"**{term}**")
                    f.write(f"- [ ] {processed_context}\n")
            elif mode == "questions":
                file_path = os.path.join(BASE_NOTES_PATH, f"{mode}.txt")
                with open(file_path, "a", encoding="utf-8") as f:
                    terms = [t.strip() for t in self.term_entry.get().strip().split(";") if t.strip()]
                    question = f"what does {', '.join([f'<{t}>' for t in terms])} mean in this context: {context}" if terms else context
                    f.write(f"- [ ] {question}\n")
            elif mode == "learned":
                global last_pending_snippet
                
                # If there's a snippet waiting in the buffer, process it now.
                if last_pending_snippet['timer'] is not None:
                    last_pending_snippet['timer'].cancel() # Cancel the old timer
                    process_pending_snippet()

                # Save the new snippet with 'pending' status.
                # The database schema now sets this as the default.
                snippet_id = database.add_snippet(context, tags=tags.lower())
                                
                if snippet_id:
                    print(f"Snippet saved as 'pending' with ID {snippet_id}. Starting 5s buffer...")
                    
                    # Store the new snippet's ID and create a timer
                    last_pending_snippet['id'] = snippet_id
                    timer = threading.Timer(5.0, process_pending_snippet)
                    last_pending_snippet['timer'] = timer
                    timer.start()

                    # We can add a toast notification here later.
                    # For now, the print statement is our feedback.
                else:
                    print("Failed to save snippet to database.")
        except Exception as e:
            print("Error during data processing:", e) # Made this message more generic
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

    # --- MODIFIED: This entire method is replaced to handle saving/restoring terms ---
    def _update_ui_for_mode(self):
        current_mode = self.get_current_mode()
        is_learned = current_mode == "learned"
        is_words = current_mode == "words"
        was_disabled = self.term_entry.cget("state") == "disabled"

        # --- Term Entry Logic (as before) ---
        self.term_label.configure(
            text="Term(s) (not used in this mode)" if is_learned else "Term(s) (semicolon-separated):"
        )
        if is_learned:
            if not was_disabled:
                self._saved_terms = self.term_entry.get()
            self.term_entry.delete(0, tk.END)
            self.term_entry.configure(state="disabled", fg_color=self._locked_term_entry_color)
        else:
            self.term_entry.configure(state="normal", fg_color=self._default_term_entry_color)
            if was_disabled:
                self.term_entry.insert(0, self._saved_terms)
        
        # --- NEW: Smart Tag Box Logic ---
        # Get the previously displayed mode before the switch happened
        # We can infer this by checking the term_entry's previous state
        previous_mode_was_words = self.term_label.cget('text') == "Term(s) (semicolon-separated):" and not was_disabled
        
        if is_words:
            # If we are now in 'words' mode, set the tag to 'vocabulary'
            self.tag_entry.delete(0, tk.END)
            self.tag_entry.insert(0, "vocabulary")
        elif previous_mode_was_words:
            # If we just switched AWAY from 'words' mode, clear the 'vocabulary' tag
            # to allow the user to enter their own.
            self.tag_entry.delete(0, tk.END)
    
    # --- New Tagging Methods ---

    def _load_last_tags(self):
        """Loads the last used tags and all existing tags from the DB."""
        try:
            with open(LAST_TAGS_FILE, "r", encoding="utf-8") as f:
                self.last_tags = f.read().strip()
        except FileNotFoundError:
            self.last_tags = "" # No last tags yet
        
        # Populate the list for autocomplete
        self.all_tags = database.get_all_unique_tags()
        print(f"Loaded {len(self.all_tags)} unique tags for autocomplete.")

    def _save_last_tags(self):
        """Saves the current tags to the last_tags file."""
        current_tags = self.tag_entry.get().strip()
        try:
            with open(LAST_TAGS_FILE, "w", encoding="utf-8") as f:
                f.write(current_tags)
        except Exception as e:
            print(f"Error saving last tags: {e}")

    def _on_tags_focus_out(self, event=None):
        """Auto-add a comma when the user clicks away from the tag entry."""
        current_text = self.tag_entry.get()
        # Add comma only if there's text and it doesn't end with a comma or space
        if current_text and not current_text.endswith((',', ' ', ', ')):
            self.tag_entry.insert("end", ", ")
        
    def _on_tags_key_release(self, event=None):
        """Placeholder for any future key-based logic."""
        # We could add live suggestions here later, but for now it's not needed.
        pass

    def _on_tab_complete(self, event=None):
        """Handles the Tab key press for tag autocompletion."""
        current_text = self.tag_entry.get()
        cursor_pos = self.tag_entry.index(ctk.INSERT)
        
        # Find the start of the current tag the cursor is in
        start_of_tag = current_text.rfind(',', 0, cursor_pos) + 1
        # Trim leading spaces
        while start_of_tag < len(current_text) and current_text[start_of_tag] == ' ':
            start_of_tag += 1
            
        tag_prefix = current_text[start_of_tag:cursor_pos].lower()

        if not tag_prefix:
            return # Nothing to complete

        # Find the first matching tag
        for tag in self.all_tags:
            if tag.lower().startswith(tag_prefix):
                # Found a match!
                completion = tag[len(tag_prefix):] # The part we need to add
                
                # Replace the prefix with the full tag
                self.tag_entry.delete(start_of_tag, cursor_pos)
                self.tag_entry.insert(start_of_tag, tag)
                
                # Add a comma and space for the next tag
                self.tag_entry.insert("end", ", ")
                return # Stop after the first match
            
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
            try:
                self.context_text.tag_remove("hover", *self._last_hover_range)
            except tk.TclError:
                pass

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
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_TEXT):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT).decode("utf-8", errors="ignore")
            else: data = ""
            win32clipboard.CloseClipboard()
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
    if original_clipboard != selected_text:
        pyperclip.copy(original_clipboard)
    return selected_text.strip()

def on_app_closed():
    global app_instance
    app_instance = None
    print("Window closed. Ready for next capture.")

def trigger_capture(is_manual_open=False):
    global app_instance
    if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
        last_mode = ""
        try:
            with open(LAST_MODE_FILE, "r", encoding="utf-8") as f: last_mode = f.read().strip()
        except Exception: pass
        
        if last_mode == "learned":
            selected_text = capture_selected_text()
            if selected_text:
                # --- NEW: Headless Tag Check ---
                # We get the last used tags, which is our best guess for what the user wants.
                last_tags = ""
                try:
                    with open(LAST_TAGS_FILE, "r", encoding="utf-8") as f:
                        last_tags = f.read().strip()
                except FileNotFoundError:
                    pass
                
                # If the last used tags are empty, we must ask for confirmation.
                if not last_tags:
                    if not headless_confirm_no_tags():
                        print("Headless append cancelled by user (no tags).")
                        return # Stop the process
                
                # If we proceed, save the snippet to the database
                try:
                    snippet_id = database.add_snippet(selected_text, tags=last_tags.lower())
                    if snippet_id:
                        print(f"Headless snippet saved to database with ID {snippet_id} and tags '{last_tags}'. Triggering AI processing...")
                        processing_thread = threading.Thread(
                            target=ai_processor.process_snippet,
                            args=(snippet_id, selected_text)
                        )
                        processing_thread.start()
                    else:
                        print("Headless append to database failed.")
                except Exception as e:
                    print("Headless append failed:", e)
            else:
                print("Capture for headless append failed (no text).")
            return

    if app_instance and app_instance.root.winfo_exists():
        selected_text = "" if is_manual_open else capture_selected_text()
        app_instance.update_content(selected_text)
    else:
        selected_text = "" if is_manual_open else capture_selected_text()
        app_instance = TextProcessorApp(hidden_root, on_app_closed)
        app_instance.set_captured_text(selected_text)

def trigger_edit():
    global app_instance, last_pending_snippet
    
    # If a snippet is in the buffer, cancel its processing timer.
    if last_pending_snippet['timer'] is not None:
        print(f"Edit requested. Cancelling processing for snippet ID {last_pending_snippet['id']}.")
        last_pending_snippet['timer'].cancel()
        last_pending_snippet['timer'] = None
        # We don't clear the ID, so we can re-load it.

    if app_instance and app_instance.root.winfo_exists():
        app_instance.edit_context()
    else:
        app_instance = TextProcessorApp(hidden_root, on_app_closed)
        # --- NEW: Load the pending snippet if it exists ---
        if last_pending_snippet['id'] is not None:
            conn = database.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT content FROM snippets WHERE id = ?", (last_pending_snippet['id'],))
            row = cursor.fetchone()
            conn.close()
            if row:
                app_instance.set_captured_text(row['content'])
                # Now the user can edit it. If they close, we should cancel it.
                # If they save again, the append_data logic will handle it.
        else:
             app_instance.set_captured_text("")
        
        app_instance.edit_context()

# -------------------------
# Settings window (FIXED)
# -------------------------
settings_window = None

class SettingsWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Settings")
        
        if os.path.exists(ICON_PATH):
            try: self.win.iconbitmap(ICON_PATH)
            except Exception: pass

        self.win.geometry("520x480")
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        # --- Create Tab View ---
        self.tab_view = ctk.CTkTabview(self.win)
        self.tab_view.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.tab_view.add("General")
        self.tab_view.add("Capturer")
        self.tab_view.add("AI")
        self.tab_view.add("Review") # Placeholder for future
        
        # --- Populate Tabs ---
        self.populate_general_tab(self.tab_view.tab("General"))
        self.populate_capturer_tab(self.tab_view.tab("Capturer"))
        self.populate_ai_tab(self.tab_view.tab("AI"))
        
        # --- Review Tab is empty for now ---
        ctk.CTkLabel(self.tab_view.tab("Review"), text="Review settings will be available here in a future update.").pack(expand=True, padx=20, pady=20)


        # --- Bottom Buttons ---
        btn_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        btn_frame.grid(row=1, column=0, pady=15, sticky="ew")
        btn_frame.grid_columnconfigure(0, weight=1) # Center the buttons
        
        inner_btn_frame = ctk.CTkFrame(btn_frame, fg_color="transparent")
        inner_btn_frame.grid(row=0, column=0)

        ctk.CTkButton(inner_btn_frame, text="Apply", command=self.apply).pack(side="left", padx=6)
        ctk.CTkButton(inner_btn_frame, text="Reset to Defaults", command=self.reset_defaults).pack(side="left", padx=6)
        ctk.CTkButton(inner_btn_frame, text="Close", command=self.close, fg_color="#5A5A5A").pack(side="left", padx=6)

        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.transient(master)
        self.win.grab_set()
         
    def populate_general_tab(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        
        # UI Theme
        ctk.CTkLabel(tab, text="UI Theme:", anchor="w").grid(row=0, column=0, padx=10, pady=(15, 10), sticky="w")
        self.theme_var = ctk.StringVar(value=SETTINGS.get("ui_theme", "dark"))
        theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
        theme_frame.grid(row=0, column=1, columnspan=2, padx=6, sticky="ew")
        ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
        ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)

    def populate_capturer_tab(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        row = 0
        
        # No GUI Checkbox
        self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
        ctk.CTkCheckBox(tab, text="Enable No-GUI mode for Snippets", variable=self.no_gui_var).grid(row=row, column=0, columnspan=2, padx=10, pady=15, sticky="w")
        row += 1

        # Hotkeys Section
        ctk.CTkLabel(tab, text="Edit hotkeys (e.g., 'ctrl+alt+s'):", anchor="w").grid(row=row, column=0, columnspan=3, padx=10, pady=(15, 8), sticky="w")
        row += 1

        self.entries = {}
        hotkey_labels = {
            "capture": "Capture selected text", "manual": "Open blank editor",
            "toggle": "Toggle No-GUI Mode", "edit": "Edit last snippet"
        }
        for key, label in hotkey_labels.items():
            ctk.CTkLabel(tab, text=label, anchor="w").grid(row=row, column=0, padx=10, pady=5, sticky="w")
            e = ctk.CTkEntry(tab)
            e.grid(row=row, column=1, padx=6, sticky="ew")
            e.insert(0, HOTKEYS.get(key, DEFAULT_HOTKEYS[key]))
            self.entries[key] = e
            btn = ctk.CTkButton(tab, text="Default", width=80, command=lambda k=key, entry=e: (entry.delete(0, "end"), entry.insert(0, DEFAULT_HOTKEYS[k])))
            btn.grid(row=row, column=2, padx=(0, 10))
            row += 1

    def populate_ai_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1) # Makes the textbox expand
        tab.grid_rowconfigure(3, weight=1) # Makes the textbox expand

        # --- Model Name ---
        model_frame = ctk.CTkFrame(tab, fg_color="transparent")
        model_frame.grid(row=0, column=0, padx=10, pady=(15,10), sticky="ew")
        model_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(model_frame, text="AI Model Name:", anchor="w").grid(row=0, column=0, padx=(0,10))
        self.ai_model_entry = ctk.CTkEntry(model_frame)
        self.ai_model_entry.grid(row=0, column=1, sticky="ew")
        self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))

        # --- Atomic Prompt ---
        atomic_frame = ctk.CTkFrame(tab, fg_color="transparent")
        atomic_frame.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        atomic_frame.grid_columnconfigure(0, weight=1)
        atomic_frame.grid_rowconfigure(1, weight=1)
        
        atomic_top_bar = ctk.CTkFrame(atomic_frame, fg_color="transparent")
        atomic_top_bar.grid(row=0, column=0, sticky="ew", pady=(0,5))
        ctk.CTkLabel(atomic_top_bar, text="Atomic Deconstruction Prompt:", anchor="w").pack(side="left")
        ctk.CTkButton(atomic_top_bar, text="Reset", width=60, command=self.reset_atomic_prompt).pack(side="right")
        
        self.atomic_prompt_text = ctk.CTkTextbox(atomic_frame, wrap="word", height=120)
        self.atomic_prompt_text.grid(row=1, column=0, sticky="nsew")
        self.atomic_prompt_text.insert("1.0", AI_CONFIG.get("atomic_prompt", ""))

        # --- Synthesis Prompt ---
        synthesis_frame = ctk.CTkFrame(tab, fg_color="transparent")
        synthesis_frame.grid(row=2, column=0, padx=10, pady=(10,5), sticky="nsew")
        synthesis_frame.grid_columnconfigure(0, weight=1)
        synthesis_frame.grid_rowconfigure(1, weight=1)

        synthesis_top_bar = ctk.CTkFrame(synthesis_frame, fg_color="transparent")
        synthesis_top_bar.grid(row=0, column=0, sticky="ew", pady=(0,5))
        ctk.CTkLabel(synthesis_top_bar, text="Synthesis Prompt:", anchor="w").pack(side="left")
        ctk.CTkButton(synthesis_top_bar, text="Reset", width=60, command=self.reset_synthesis_prompt).pack(side="right")
        
        self.synthesis_prompt_text = ctk.CTkTextbox(synthesis_frame, wrap="word", height=120)
        self.synthesis_prompt_text.grid(row=1, column=0, sticky="nsew")
        self.synthesis_prompt_text.insert("1.0", AI_CONFIG.get("synthesis_prompt", ""))

    def reset_atomic_prompt(self):
        self.atomic_prompt_text.delete("1.0", "end")
        self.atomic_prompt_text.insert("1.0", DEFAULT_AI_CONFIG["atomic_prompt"])

    def reset_synthesis_prompt(self):
        self.synthesis_prompt_text.delete("1.0", "end")
        self.synthesis_prompt_text.insert("1.0", DEFAULT_AI_CONFIG["synthesis_prompt"])
        
    def close(self):
        global settings_window
        settings_window = None
        self.win.destroy()

    def apply(self):
        # --- A single, unified apply logic ---
        
        # Flags to track what has changed
        general_settings_changed = False
        hotkeys_changed = False
        ai_config_changed = False

        # --- 1. Check and stage General Settings ---
        if self.theme_var.get() != SETTINGS.get("ui_theme", "dark"):
            SETTINGS["ui_theme"] = self.theme_var.get()
            general_settings_changed = True

        if self.no_gui_var.get() != SETTINGS["no_gui_in_learned_mode"]:
            SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get()
            general_settings_changed = True

        # --- 2. Check and stage Hotkey Settings ---
        new_hotkeys = {k: e.get().strip().lower() for k, e in self.entries.items()}
        if any(not v for v in new_hotkeys.values()):
            messagebox.showerror("Invalid hotkey", "Hotkeys cannot be empty.", parent=self.win)
            return
        
        if any(new_hotkeys[k] != HOTKEYS.get(k) for k in new_hotkeys):
            hotkeys_changed = True

        # --- 3. Check and stage AI Config Settings ---
        if self.ai_model_entry.get().strip() != AI_CONFIG["model_name"]:
            ai_config_changed = True
        if self.atomic_prompt_text.get("1.0", "end").strip() != AI_CONFIG["atomic_prompt"]:
            ai_config_changed = True
        if self.synthesis_prompt_text.get("1.0", "end").strip() != AI_CONFIG["synthesis_prompt"]:
            ai_config_changed = True

        # --- 4. Now, apply all staged changes if any were detected ---
        
        if not (general_settings_changed or hotkeys_changed or ai_config_changed):
            messagebox.showinfo("No Changes", "No changes were detected.", parent=self.win)
            return

        if general_settings_changed:
            save_settings()
            apply_ui_theme() # Apply theme change visually
            if tray_icon: tray_icon.update_menu() # Update tray text
            print("General settings saved.")

        if hotkeys_changed:
            HOTKEYS.update(new_hotkeys)
            save_hotkeys()
            hidden_root.after(0, register_hotkeys) # Re-register the new hotkeys
            print("Hotkeys saved.")
            
        if ai_config_changed:
            AI_CONFIG["model_name"] = self.ai_model_entry.get().strip()
            AI_CONFIG["atomic_prompt"] = self.atomic_prompt_text.get("1.0", "end").strip()
            AI_CONFIG["synthesis_prompt"] = self.synthesis_prompt_text.get("1.0", "end").strip()
            save_ai_config()
            print("AI Config saved.")

        # --- 5. Show a single, final confirmation message ---
        messagebox.showinfo("Success", "All changes have been saved successfully.", parent=self.win)
           
    def reset_defaults(self):
        # General
        self.theme_var.set("dark")
        # Capturer
        self.no_gui_var.set(True)
        for k, entry in self.entries.items():
            entry.delete(0, "end")
            entry.insert(0, DEFAULT_HOTKEYS[k])
    
        # --- Reset AI tab to defaults ---
        self.ai_model_entry.delete(0, "end")
        self.ai_model_entry.insert(0, DEFAULT_AI_CONFIG["model_name"])
        self.reset_atomic_prompt()
        self.reset_synthesis_prompt()
            
def open_settings_window():
    global settings_window
    if not (settings_window and settings_window.win.winfo_exists()):
        settings_window = SettingsWindow(hidden_root)
    settings_window.win.deiconify()
    settings_window.win.lift()
    settings_window.win.focus_force()

# -------------------------
# Tray functionality
# -------------------------
# This class is better for dynamic menus, so let's use it again.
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
            pystray.MenuItem("Exit", self.stop)
        )
    def stop(self):
        self.icon.stop()
        hidden_root.quit()

def toggle_theme_setting():
    SETTINGS["ui_theme"] = "light" if SETTINGS.get("ui_theme", "dark") == "dark" else "dark"
    save_settings()
    apply_ui_theme() # This now updates all windows
    if tray_icon: tray_icon.update_menu()

def create_tray_icon():
    global tray_icon
    if pystray is None or Image is None: return
    try:
        img = Image.open(ICON_PATH)
    except Exception:
        img = Image.new('RGB', (64, 64), color='black')
        d = ImageDraw.Draw(img)
        d.text((10, 10), "CF", fill='white')

    icon = pystray.Icon("cognitive_forge", img, "Cognitive Forge")
    tray_icon = TrayIconWrapper(icon)
    tray_icon.update_menu()
    
    # Double-click should still open the dashboard
    icon.run_detached(setup=lambda icon: setattr(icon, 'activate', lambda: hidden_root.after(0, open_dashboard)))

# We need to modify the main execution block slightly for this detached run
# Find `threading.Thread(target=icon.run, daemon=True).start()` and replace it later.

def toggle_theme_setting():
    SETTINGS["ui_theme"] = "light" if SETTINGS.get("ui_theme", "dark") == "dark" else "dark"
    apply_ui_theme()
    save_settings()
    if tray_icon: tray_icon.update_menu()

def create_tray_icon():
    global tray_icon
    if pystray is None or Image is None: return
    try:
        img = Image.open(ICON_PATH)
    except Exception:
        img = Image.new('RGB', (64, 64), color='black')
        d = ImageDraw.Draw(img)
        d.text((10, 10), "TC", fill='white')

    icon = pystray.Icon("text_capturer", img, "Text Capturer")
    tray_icon = TrayIconWrapper(icon)
    tray_icon.update_menu()
    threading.Thread(target=icon.run, daemon=True).start()
    
    
def process_pending_snippet():
    """Finds the last pending snippet and sends it to the AI."""
    global last_pending_snippet
    if last_pending_snippet['id'] is None:
        return

    snippet_id = last_pending_snippet['id']
    last_pending_snippet['id'] = None # Clear it so we don't process it again
    last_pending_snippet['timer'] = None

    # --- NEW DATABASE FUNCTION NEEDED ---
    # We need a way to get the snippet content and update its status.
    conn = database.get_db_connection()
    cursor = conn.cursor()
    
    # Get the content
    cursor.execute("SELECT content FROM snippets WHERE id = ?", (snippet_id,))
    row = cursor.fetchone()
    
    if row:
        # Mark as processed and trigger AI
        cursor.execute("UPDATE snippets SET status = 'processed' WHERE id = ?", (snippet_id,))
        conn.commit()
        conn.close()
        
        print(f"Buffer time expired. Processing snippet ID {snippet_id}...")
        context = row['content']
        processing_thread = threading.Thread(
            target=ai_processor.process_snippet,
            args=(snippet_id, context)
        )
        processing_thread.start()
    else:
        conn.close()

def headless_confirm_no_tags():
    """Creates a simple, temporary Tkinter window to ask for confirmation."""
    root = tk.Tk()
    root.withdraw() # Hide the main window
    
    # Center the messagebox on the screen
    root.geometry("1x1+"+str(root.winfo_screenwidth()//2)+"+"+str(root.winfo_screenheight()//2))
    
    confirmed = messagebox.askyesno(
        "No Tags Provided (Headless)",
        "You are about to save a snippet in headless mode without any tags.\n\nAre you sure you want to continue?",
        icon='warning',
        parent=root # Attach to our temporary root
    )
    
    root.destroy()
    return confirmed

# -------------------------
# Main
# -------------------------
if __name__ == "__main__":
    ### FIX: Use a standard tk.Tk() for the hidden root. This is more stable. ###
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    load_settings()
    load_hotkeys()
    load_ai_config()
    # ...
    register_hotkeys()

    # create_tray_icon() will now run the icon in a detached thread
    create_tray_icon()

    print("Cognitive Forge is running. Use tray icon or hotkeys.")

    # mainloop() is now the primary blocker. The tray icon runs alongside it.
    hidden_root.mainloop()

    # Cleanup
    if tray_icon:
        tray_icon.stop()
    keyboard.unhook_all()