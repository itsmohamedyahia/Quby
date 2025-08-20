import tkinter as tk
import keyboard
import pyperclip
import time
import os
import sys  # Added to reliably get script path
import win32gui
import win32con
import win32clipboard
import string

# --- SCRIPT & DATA PATHS ---
# The script's directory for storing configuration files
SCRIPT_DIR = os.path.abspath(os.path.dirname(sys.argv[0]))
# The base path for storing the notes ('words.txt', 'questions.txt', 'learnt.txt')
BASE_NOTES_PATH = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Classified", "backlog_for_ai")

# --- SETTINGS ---
SETTINGS = {
    'allow_multiple_instances': False,
    'no_gui_in_learned_mode': True  # Default value, will be loaded from file
}
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.conf")
LAST_MODE_FILE = os.path.join(SCRIPT_DIR, "last_mode.txt")

app_instance = None

# --- SETTINGS MANAGEMENT ---
def load_settings():
    """Loads settings from the config file into the global SETTINGS dict."""
    try:
        with open(SETTINGS_FILE, "r") as f:
            for line in f:
                key, value = line.strip().split('=')
                if key in SETTINGS:
                    if isinstance(SETTINGS[key], bool):
                        SETTINGS[key] = (value.lower() == 'true')
                    else:
                        SETTINGS[key] = value
    except FileNotFoundError:
        save_settings()  # Create the file with default values if it doesn't exist
    except Exception as e:
        print(f"Error loading settings, using defaults: {e}")


def save_settings():
    """Saves the current SETTINGS dict to the config file."""
    try:
        with open(SETTINGS_FILE, "w") as f:
            for key, value in SETTINGS.items():
                f.write(f"{key}={value}\n")
    except Exception as e:
        print(f"Error saving settings: {e}")


def toggle_no_gui_setting():
    """Toggles the 'no_gui_in_learned_mode' setting and saves it."""
    SETTINGS['no_gui_in_learned_mode'] = not SETTINGS['no_gui_in_learned_mode']
    save_settings()
    status = "ENABLED" if SETTINGS['no_gui_in_learned_mode'] else "DISABLED"
    print(f"\n>>> Setting Changed: 'No GUI in Learned Mode' is now {status} <<<")


class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = tk.Toplevel(master)
        self.root.title("Text Processor")
        # keep topmost briefly to help with focus, we'll toggle later
        self.root.attributes('-topmost', True)
        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)

        # Ensure notes directory exists
        os.makedirs(BASE_NOTES_PATH, exist_ok=True)

        self.term_label = tk.Label(self.root, text="Term(s) (semicolon-separated):")
        self.term_label.pack(pady=5)
        self.term_entry = tk.Entry(self.root, width=50)
        self.term_entry.pack(pady=5, padx=10)

        self.context_label = tk.Label(self.root, text="Context:")
        self.context_label.pack(pady=5)
        self.context_text = tk.Text(self.root, height=8, width=50, wrap="word")
        self.context_text.pack(pady=5, padx=10)

        self.context_text.tag_configure("hover", background="#fff3b0")
        self._last_hover_range = None

        self.context_text.bind("<Motion>", self._on_motion)
        self.context_text.bind("<Leave>", self._on_leave)
        self.context_text.bind("<Button-1>", self._on_click)

        # Bind Ctrl+Enter in the Text widget to append (and prevent newline)
        self.context_text.bind("<Control-Return>", self._on_ctrl_return_in_text)

        self.modes = ["words", "questions", "learned"]
        self.current_mode_index = 0
        self._load_last_mode()

        self.current_mode = tk.StringVar(value=self.modes[self.current_mode_index])
        self.mode_label = tk.Label(self.root, font=("Arial", 10, "bold"))
        self.mode_label.pack(pady=5)

        self.update_mode_label()
        self._update_ui_for_mode()

        self.append_button = tk.Button(self.root, text="Append", command=self.append_data)
        self.append_button.pack(pady=10)

        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        # Global Return handler checks focus: if focus is inside context_text -> ignore (let Text insert newline),
        # otherwise trigger append.
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())

    def _force_foreground(self):
        """Force the window to foreground/active on Windows."""
        try:
            hwnd = int(self.root.winfo_id())
            try:
                # Ensure window is shown (restored) and then foreground it.
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNORMAL)
            except Exception:
                pass
            try:
                # Bring to foreground and activate
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            try:
                win32gui.SetActiveWindow(hwnd)
            except Exception:
                pass
            # Toggle topmost to ensure focus on some Windows builds
            try:
                self.root.attributes('-topmost', True)
                self.root.update_idletasks()
                self.root.attributes('-topmost', False)
            except Exception:
                pass
        except Exception as e:
            print(f"Could not force foreground: {e}")

    def set_captured_text(self, text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, text if text else "--- CAPTURE FAILED ---")
        self.term_entry.focus_set()
        # ensure window is visible and active
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        self._clear_hover_tag()

    def update_content(self, new_text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, new_text if new_text else "--- CAPTURE FAILED ---")
        self.term_entry.delete(0, tk.END)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        # keep focus in term entry by default (same as original)
        self.term_entry.focus_set()
        self._clear_hover_tag()

    def edit_context(self):
        """
        Open / raise the window and put the insertion cursor at the beginning
        of the context_text so the user can start typing immediately.
        """
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        # Force foreground on Windows
        self._force_foreground()
        # Move insertion cursor to the start and set focus on the Text widget
        try:
            self.context_text.focus_set()
            self.context_text.mark_set("insert", "1.0")
            self.context_text.see("1.0")
            # Also clear any selection so cursor is visible at the start
            self.context_text.tag_remove(tk.SEL, "1.0", tk.END)
        except tk.TclError:
            pass
        self._clear_hover_tag()

    def switch_mode(self, event=None):
        if event and hasattr(event, 'keysym') and event.keysym == 'Prior':
            self.current_mode_index = (self.current_mode_index - 1) % len(self.modes)
        else:
            self.current_mode_index = (self.current_mode_index + 1) % len(self.modes)
        self.current_mode.set(self.modes[self.current_mode_index])
        self.update_mode_label()
        self._update_ui_for_mode()

    def update_mode_label(self):
        self.mode_label.config(text=f"Mode: {self.current_mode.get().capitalize()}")

    def append_data(self, event=None):
        mode = self.current_mode.get()
        context = self.context_text.get("1.0", tk.END).strip()

        if "--- CAPTURE FAILED ---" in context or not context:
            self.close_window()
            return

        self._save_last_mode()

        file_path = os.path.join(BASE_NOTES_PATH, f"{mode}.txt")

        try:
            with open(file_path, "a", encoding="utf-8") as f:
                if mode == "words":
                    terms_raw = self.term_entry.get().strip()
                    terms = [term.strip() for term in terms_raw.split(';') if term.strip()]
                    processed_context = context
                    if terms:
                        for term in terms:
                            processed_context = processed_context.replace(term, f"**{term}**")
                    f.write(f"- [ ] {processed_context}\n")
                elif mode == "questions":
                    terms_raw = self.term_entry.get().strip()
                    terms = [term.strip() for term in terms_raw.split(';') if term.strip()]
                    if terms:
                        term_string = ", ".join([f"<{t}>" for t in terms])
                        question = f"what does {term_string} mean in this context: {context}"
                        f.write(f"- [ ] {question}\n")
                    else:
                        f.write(f"- [ ] {context}\n")
                elif mode == "learned":
                    learnt_file_path = os.path.join(BASE_NOTES_PATH, "learnt.txt")
                    with open(learnt_file_path, "a", encoding="utf-8") as learnt_f:
                        learnt_f.write(context + "\n\n---\n\n")

        except Exception as e:
            print(f"Error writing to file: {e}")

        self.close_window()

    def close_window(self):
        self.on_close_callback()
        try:
            self.root.destroy()
        except Exception:
            pass

    def _load_last_mode(self):
        try:
            with open(LAST_MODE_FILE, "r", encoding="utf-8") as f:
                last_mode = f.read().strip()
                if last_mode in self.modes:
                    self.current_mode_index = self.modes.index(last_mode)
        except (FileNotFoundError, ValueError):
            self.current_mode_index = 0

    def _save_last_mode(self):
        try:
            with open(LAST_MODE_FILE, "w", encoding="utf-8") as f:
                f.write(self.current_mode.get())
        except Exception as e:
            print(f"Error saving last mode: {e}")

    def _update_ui_for_mode(self):
        if self.current_mode.get() == "learned":
            self.term_entry.delete(0, tk.END)
            self.term_entry.config(state="disabled")
            self.term_label.config(text="Term(s) (not used in this mode)")
        else:
            self.term_entry.config(state="normal")
            self.term_label.config(text="Term(s) (semicolon-separated):")

    def _get_word_at_mouse(self, event):
        try:
            index = self.context_text.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return None, None, None
        start = self.context_text.index(f"{index} wordstart")
        end = self.context_text.index(f"{index} wordend")
        raw = self.context_text.get(start, end)
        cleaned = raw.strip(string.punctuation + " \t\n\r")
        return (cleaned, start, end) if cleaned else (None, None, None)

    def _on_motion(self, event):
        if self.term_entry.cget('state') == 'disabled':
            self.context_text.config(cursor="")
            self._clear_hover_tag()
            return
        word, start, end = self._get_word_at_mouse(event)
        if word:
            self.context_text.config(cursor="hand2")
            self._clear_hover_tag()
            self.context_text.tag_add("hover", start, end)
            self._last_hover_range = (start, end)
        else:
            self.context_text.config(cursor="")
            self._clear_hover_tag()

    def _on_leave(self, event):
        self.context_text.config(cursor="")
        self._clear_hover_tag()

    def _clear_hover_tag(self):
        if self._last_hover_range:
            try:
                self.context_text.tag_remove("hover", self._last_hover_range[0], self._last_hover_range[1])
            except tk.TclError:
                pass
            self._last_hover_range = None

    def _on_click(self, event):
        if self.term_entry.cget('state') == 'disabled':
            return
        word, start, end = self._get_word_at_mouse(event)
        if not word:
            return
        existing = [t.strip() for t in self.term_entry.get().split(';') if t.strip()]
        if word not in existing:
            existing.append(word)
            self.term_entry.delete(0, tk.END)
            self.term_entry.insert(0, "; ".join(existing))

    # --------------------------
    # Key handling helpers
    # --------------------------
    def _on_return_pressed(self, event):
        """Called when Return is pressed anywhere in the toplevel.
           If focus is inside context_text -> let Text widget handle Enter (newline).
           Otherwise -> append.
        """
        focused_widget = self.root.focus_get()
        if focused_widget == self.context_text:
            # Let the Text widget insert newline as normal
            return None
        # Otherwise, trigger append and prevent further propagation
        self.append_data(event)
        return "break"

    def _on_ctrl_return_in_text(self, event):
        """Called when Ctrl+Enter inside the Text widget: append instead of newline."""
        self.append_data(event)
        # Return "break" to prevent Text widget from inserting newline
        return "break"


# --- Text Capture and Hotkey Logic ---

def get_clipboard_text():
    for _ in range(3):
        try:
            win32clipboard.OpenClipboard()
            data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            win32clipboard.CloseClipboard()
            return data
        except (TypeError, win32clipboard.error):
            try:
                data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT)
                win32clipboard.CloseClipboard()
                return data.decode('utf-8', errors='ignore')
            except Exception:
                pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
        time.sleep(0.05)
    print("Error reading clipboard.")
    return ""


def capture_selected_text():
    original_clipboard = get_clipboard_text()
    pyperclip.copy("")
    time.sleep(0.05)
    keyboard.press_and_release('ctrl+c')
    time.sleep(0.1)
    selected_text = get_clipboard_text()
    if original_clipboard:
        pyperclip.copy(original_clipboard)
    return selected_text.strip()


def on_app_closed():
    global app_instance
    app_instance = None
    print("Window closed. Ready for next capture.")


def trigger_capture(is_manual_open=False):
    global app_instance

    # --- Headless "Learned" Mode Logic ---
    if not is_manual_open and SETTINGS['no_gui_in_learned_mode']:
        last_mode = ""
        try:
            with open(LAST_MODE_FILE, "r") as f:
                last_mode = f.read().strip()
        except FileNotFoundError:
            pass  # No mode file yet, proceed to open GUI

        if last_mode == 'learned':
            selected_text = capture_selected_text()
            if selected_text:
                try:
                    os.makedirs(BASE_NOTES_PATH, exist_ok=True)
                    learnt_file_path = os.path.join(BASE_NOTES_PATH, "learnt.txt")
                    with open(learnt_file_path, "a", encoding="utf-8") as f:
                        f.write(selected_text + "\n\n---\n\n")
                    print(f"Headless append to learnt.txt successful.")
                except Exception as e:
                    print(f"Headless append failed: {e}")
            else:
                print("Capture for headless append failed (no text selected).")
            return  # IMPORTANT: Stop execution here for headless mode

    # --- GUI Mode Logic ---
    if not SETTINGS['allow_multiple_instances'] and app_instance and app_instance.root.winfo_exists():
        if is_manual_open:
            app_instance.update_content(app_instance.context_text.get("1.0", tk.END))
        else:
            selected_text = capture_selected_text()
            app_instance.update_content(selected_text)
    else:
        selected_text = "" if is_manual_open else capture_selected_text()
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text(selected_text)
        if not SETTINGS['allow_multiple_instances']:
            app_instance = new_app


# --- NEW: Edit Context Hotkey Handler ---
def trigger_edit():
    """
    Called when the user presses Ctrl+Alt+E.
    If the app exists, raise it and put the cursor at the start of the Context text.
    If the app does not exist, create it with blank content and move the cursor to the start.
    """
    global app_instance
    if not SETTINGS['allow_multiple_instances'] and app_instance and app_instance.root.winfo_exists():
        try:
            app_instance.edit_context()
        except Exception as e:
            print(f"Error while focusing existing window for edit: {e}")
    else:
        # Create a new window with blank content and position cursor at start
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text("")  # empty context for editing
        new_app.edit_context()
        if not SETTINGS['allow_multiple_instances']:
            app_instance = new_app


# --- MAIN EXECUTION ---
if __name__ == "__main__":
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    load_settings()  # Load settings on start

    keyboard.add_hotkey('ctrl+alt+s', lambda: trigger_capture(is_manual_open=False), suppress=True)
    keyboard.add_hotkey('ctrl+alt+q', lambda: trigger_capture(is_manual_open=True), suppress=True)
    keyboard.add_hotkey('ctrl+alt+g', toggle_no_gui_setting, suppress=True)
    # New hotkey to edit context and place cursor at the beginning
    keyboard.add_hotkey('ctrl+alt+e', lambda: trigger_edit(), suppress=True)

    print("Hotkeys are ACTIVE. (Running in stable, single-threaded mode)")
    print(f"Allow multiple instances: {SETTINGS['allow_multiple_instances']}")
    no_gui_status = "ENABLED" if SETTINGS['no_gui_in_learned_mode'] else "DISABLED"
    print(f"No GUI in Learned Mode: {no_gui_status}")
    print("- Press 'ctrl+alt+s' to capture selected text.")
    print("- Press 'ctrl+alt+q' for a blank entry (always shows window).")
    print("- Press 'ctrl+alt+g' to toggle 'No GUI in Learned Mode'.")
    print("- Press 'ctrl+alt+e' to open/edit the Context (cursor at start).")
    print(">>> Close this terminal window to stop the script. <<<")

    hidden_root.mainloop()
