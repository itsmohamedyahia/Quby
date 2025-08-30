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
        self._save_last_mode()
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
                snippet_id = database.add_snippet(context)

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
        is_learned = self.get_current_mode() == "learned"
        was_disabled = self.term_entry.cget("state") == "disabled"

        self.term_label.configure(
            text="Term(s) (not used in this mode)" if is_learned else "Term(s) (semicolon-separated):"
        )

        if is_learned:
            # We are in learned mode.
            if not was_disabled:  # Check if we JUST switched INTO learned mode.
                self._saved_terms = self.term_entry.get() # Save the terms before clearing.
            self.term_entry.delete(0, tk.END)
            self.term_entry.configure(
                state="disabled",
                fg_color=self._locked_term_entry_color
            )
        else:
            # We are NOT in learned mode (words or questions).
            self.term_entry.configure(
                state="normal",
                fg_color=self._default_term_entry_color
            )
            if was_disabled: # Check if we JUST switched OUT OF learned mode.
                self.term_entry.insert(0, self._saved_terms) # Restore the saved terms.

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
                try:
                    os.makedirs(BASE_NOTES_PATH, exist_ok=True)
                    with open(os.path.join(BASE_NOTES_PATH, "learnt.txt"), "a", encoding="utf-8") as f:
                        f.write(selected_text + "\n\n---\n\n")
                    print("Headless append successful.")
                except Exception as e: print("Headless append failed:", e)
            else: print("Capture for headless append failed (no text).")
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

        self.scroll_frame = ctk.CTkScrollableFrame(self.win, label_text="Options")
        self.scroll_frame.grid(row=0, column=0, padx=10, pady=(10, 0), sticky="nsew")
        self.scroll_frame.grid_columnconfigure(1, weight=1)

        self.entries = {}
        row = 0

        ctk.CTkLabel(self.scroll_frame, text="UI Theme:", anchor="w").grid(row=row, column=0, padx=10, pady=(10, 5), sticky="w")
        self.theme_var = ctk.StringVar(value=SETTINGS["ui_theme"])
        theme_frame = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        theme_frame.grid(row=row, column=1, columnspan=2, padx=6, sticky="ew")
        ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
        ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)
        row += 1
        ctk.CTkLabel(self.scroll_frame, text="", anchor="w").grid(row=row, column=0, pady=(5, 8))
        row += 1
        ctk.CTkLabel(self.scroll_frame, text="Edit hotkeys (e.g., 'ctrl+alt+s'):", anchor="w").grid(row=row, column=0, columnspan=3, padx=10, pady=(0, 8), sticky="w")
        row += 1

        hotkey_labels = {
            "capture": "Capture selected text", "manual": "Open blank editor",
            "toggle": "Toggle No-GUI Mode", "edit": "Edit context / Focus"
        }
        for key, label in hotkey_labels.items():
            ctk.CTkLabel(self.scroll_frame, text=label, anchor="w").grid(row=row, column=0, padx=10, pady=5, sticky="w")
            e = ctk.CTkEntry(self.scroll_frame)
            e.grid(row=row, column=1, padx=6, sticky="ew")
            e.insert(0, HOTKEYS.get(key, DEFAULT_HOTKEYS[key]))
            self.entries[key] = e
            btn = ctk.CTkButton(self.scroll_frame, text="Default", width=80, command=lambda k=key, entry=e: (entry.delete(0, "end"), entry.insert(0, DEFAULT_HOTKEYS[k])))
            btn.grid(row=row, column=2, padx=(0, 10))
            row += 1

        ctk.CTkLabel(self.scroll_frame, text="", anchor="w").grid(row=row, column=0, pady=(5, 5))
        row += 1
        self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
        ctk.CTkCheckBox(self.scroll_frame, text="No GUI in Learned Mode", variable=self.no_gui_var).grid(row=row, column=0, columnspan=2, padx=10, sticky="w")
        row += 1

        btn_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        btn_frame.grid(row=1, column=0, pady=15)
        ctk.CTkButton(btn_frame, text="Apply", command=self.apply).pack(side="left", padx=6)
        ctk.CTkButton(btn_frame, text="Reset to Defaults", command=self.reset_defaults).pack(side="left", padx=6)
        ctk.CTkButton(btn_frame, text="Close", command=self.close, fg_color="#5A5A5A").pack(side="left", padx=6)

        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.transient(master)
        self.win.grab_set()

    def close(self):
        global settings_window
        settings_window = None
        self.win.destroy()

    def apply(self):
        if self.theme_var.get() != SETTINGS["ui_theme"]:
            SETTINGS["ui_theme"] = self.theme_var.get()
            apply_ui_theme()
        SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get()
        save_settings()

        new_hotkeys = {k: e.get().strip().lower() for k, e in self.entries.items()}
        if any(not v for v in new_hotkeys.values()):
            messagebox.showerror("Invalid hotkey", "Hotkeys cannot be empty.", parent=self.win)
            return

        if any(new_hotkeys[k] != HOTKEYS.get(k) for k in new_hotkeys):
            HOTKEYS.update(new_hotkeys)
            save_hotkeys()
            hidden_root.after(0, register_hotkeys)
            messagebox.showinfo("Saved", "Settings and Hotkeys updated.", parent=self.win)
        else:
            messagebox.showinfo("Saved", "Settings saved.", parent=self.win)

    def reset_defaults(self):
        self.theme_var.set("dark")
        self.no_gui_var.set(True)
        for k, entry in self.entries.items():
            entry.delete(0, "end")
            entry.insert(0, DEFAULT_HOTKEYS[k])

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
class TrayIconWrapper:
    def __init__(self, icon_obj): self.icon = icon_obj
    def update_menu(self):
        no_gui_text = "Disable No-GUI Mode" if SETTINGS["no_gui_in_learned_mode"] else "Enable No-GUI Mode"
        theme_text = "Switch to Light Theme" if SETTINGS.get("ui_theme", "dark") == "dark" else "Switch to Dark Theme"
        self.icon.menu = pystray.Menu(
            pystray.MenuItem("Show Editor", lambda: hidden_root.after(0, trigger_capture, True)),
            pystray.MenuItem(theme_text, lambda: hidden_root.after(0, toggle_theme_setting)),
            pystray.MenuItem(no_gui_text, lambda: hidden_root.after(0, toggle_no_gui_setting)),
            pystray.MenuItem("Settings...", lambda: hidden_root.after(0, open_settings_window)),
            pystray.MenuItem("Exit", self.stop)
        )
    def stop(self):
        self.icon.stop()
        hidden_root.quit()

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

# -------------------------
# Main
# -------------------------
if __name__ == "__main__":
    ### FIX: Use a standard tk.Tk() for the hidden root. This is more stable. ###
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    load_settings()
    load_hotkeys()
    register_hotkeys()
    create_tray_icon()

    print("Hotkeys ACTIVE. Use tray icon or close this terminal to stop.")
    hidden_root.mainloop()

    # Cleanup
    keyboard.unhook_all()