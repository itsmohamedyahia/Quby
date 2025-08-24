# text capturer.py
import sys
import os
import ctypes
import threading
import tkinter as tk
import keyboard
import pyperclip
import time
import win32gui
import win32con
import win32clipboard
import string
import json

# optional tray libs (Pillow + pystray)
try:
    from PIL import Image
    import pystray
except Exception:
    Image = None
    pystray = None

# --- Windows AppID: must be set early for correct taskbar grouping ---
if sys.platform == "win32":
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(u"com.yourname.learningapp")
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
    "no_gui_in_learned_mode": True
}
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "settings.conf")
LAST_MODE_FILE = os.path.join(SCRIPT_DIR, "last_mode.txt")

# Hotkeys persistence
HOTKEYS_FILE = os.path.join(SCRIPT_DIR, "hotkeys.conf")
DEFAULT_HOTKEYS = {
    "capture": "ctrl+alt+s",    # capture selected text
    "manual":  "ctrl+alt+q",    # open blank editor
    "toggle":  "ctrl+alt+g",    # toggle headless learned mode
    "edit":    "ctrl+alt+e",    # edit context (open editor & focus text)
}

HOTKEYS = DEFAULT_HOTKEYS.copy()
hotkey_handles = []  # ids returned by keyboard.add_hotkey

app_instance = None
tray_icon = None  # pystray.Icon instance wrapper or object

# -------------------------
# Settings load/save
# -------------------------
def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if "=" not in line:
                    continue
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
                # update only known keys, fallback to defaults for unknown
                for k in DEFAULT_HOTKEYS:
                    HOTKEYS[k] = data.get(k, DEFAULT_HOTKEYS[k])
    except FileNotFoundError:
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
    # update tray menu to reflect state (rebuilt on next menu display in pystray backends)
    try:
        if tray_icon and hasattr(tray_icon, "update_menu"):
            tray_icon.update_menu()
    except Exception:
        pass

# -------------------------
# Register/Unregister hotkeys
# -------------------------
def unregister_hotkeys():
    global hotkey_handles
    for handle in list(hotkey_handles):
        try:
            keyboard.remove_hotkey(handle)
        except Exception:
            try:
                # fallback: remove by hotkey string if handle not valid
                keyboard.remove_hotkey(handle)
            except Exception:
                pass
    hotkey_handles = []

def register_hotkeys():
    """Register hotkeys defined in HOTKEYS dict. Unregister first."""
    unregister_hotkeys()
    handlers = []
    try:
        # capture selected text (headless or GUI depending on settings)
        h = keyboard.add_hotkey(HOTKEYS["capture"], lambda: trigger_capture(is_manual_open=False), suppress=True)
        handlers.append(h)
        # manual blank editor
        h = keyboard.add_hotkey(HOTKEYS["manual"], lambda: trigger_capture(is_manual_open=True), suppress=True)
        handlers.append(h)
        # toggle
        h = keyboard.add_hotkey(HOTKEYS["toggle"], toggle_no_gui_setting, suppress=True)
        handlers.append(h)
        # edit context
        h = keyboard.add_hotkey(HOTKEYS["edit"], lambda: trigger_edit(), suppress=True)
        handlers.append(h)
    except Exception as e:
        print("Failed to register one or more hotkeys:", e)
    hotkey_handles.extend(handlers)

# -------------------------
# UI class
# -------------------------
class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = tk.Toplevel(master)
        self.root.title("Text Processor")
        if os.path.exists(ICON_PATH):
            try:
                self.root.iconbitmap(ICON_PATH)
            except Exception:
                pass

        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)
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
        self.root.bind("<Return>", self._on_return_pressed)
        self.root.bind("<Escape>", lambda e: self.close_window())

    def _force_foreground(self):
        try:
            hwnd = int(self.root.winfo_id())
            try:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNORMAL)
            except Exception:
                pass
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass
            try:
                win32gui.SetActiveWindow(hwnd)
            except Exception:
                pass
            # briefly toggle topmost (helps on some Windows)
            try:
                self.root.attributes("-topmost", True)
                self.root.update_idletasks()
                self.root.attributes("-topmost", False)
            except Exception:
                pass
        except Exception as e:
            print("Could not force foreground:", e)

    def set_captured_text(self, text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, text if text else "--- CAPTURE FAILED ---")
        self.term_entry.focus_set()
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
        self.term_entry.focus_set()
        self._clear_hover_tag()

    def edit_context(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._force_foreground()
        try:
            self.context_text.focus_set()
            self.context_text.mark_set("insert", "1.0")
            self.context_text.see("1.0")
            self.context_text.tag_remove(tk.SEL, "1.0", tk.END)
        except tk.TclError:
            pass
        self._clear_hover_tag()

    def switch_mode(self, event=None):
        if event and getattr(event, "keysym", "") == "Prior":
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
                    terms = [t.strip() for t in terms_raw.split(";") if t.strip()]
                    processed_context = context
                    if terms:
                        for term in terms:
                            processed_context = processed_context.replace(term, f"**{term}**")
                    f.write(f"- [ ] {processed_context}\n")
                elif mode == "questions":
                    terms_raw = self.term_entry.get().strip()
                    terms = [t.strip() for t in terms_raw.split(";") if t.strip()]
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
            print("Error writing to file:", e)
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
        except Exception:
            self.current_mode_index = 0

    def _save_last_mode(self):
        try:
            with open(LAST_MODE_FILE, "w", encoding="utf-8") as f:
                f.write(self.current_mode.get())
        except Exception as e:
            print("Error saving last mode:", e)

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
        if self.term_entry.cget("state") == "disabled":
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
        if self.term_entry.cget("state") == "disabled":
            return
        word, _, _ = self._get_word_at_mouse(event)
        if not word:
            return
        existing = [t.strip() for t in self.term_entry.get().split(";") if t.strip()]
        if word not in existing:
            existing.append(word)
            self.term_entry.delete(0, tk.END)
            self.term_entry.insert(0, "; ".join(existing))

    def _on_return_pressed(self, event):
        focused_widget = self.root.focus_get()
        if focused_widget == self.context_text:
            return None
        self.append_data(event)
        return "break"

    def _on_ctrl_return_in_text(self, event):
        self.append_data(event)
        return "break"

# -------------------------
# Clipboard helpers
# -------------------------
def get_clipboard_text():
    for _ in range(3):
        try:
            win32clipboard.OpenClipboard()
            data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            win32clipboard.CloseClipboard()
            return data
        except Exception:
            try:
                data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT)
                win32clipboard.CloseClipboard()
                return data.decode("utf-8", errors="ignore")
            except Exception:
                pass
        finally:
            try:
                win32clipboard.CloseClipboard()
            except Exception:
                pass
        time.sleep(0.05)
    return ""

def capture_selected_text():
    original_clipboard = get_clipboard_text()
    pyperclip.copy("")
    time.sleep(0.05)
    keyboard.press_and_release("ctrl+c")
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
    # headless learned mode behavior
    if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
        last_mode = ""
        try:
            with open(LAST_MODE_FILE, "r", encoding="utf-8") as f:
                last_mode = f.read().strip()
        except Exception:
            pass
        if last_mode == "learned":
            selected_text = capture_selected_text()
            if selected_text:
                try:
                    os.makedirs(BASE_NOTES_PATH, exist_ok=True)
                    learnt_file_path = os.path.join(BASE_NOTES_PATH, "learnt.txt")
                    with open(learnt_file_path, "a", encoding="utf-8") as f:
                        f.write(selected_text + "\n\n---\n\n")
                    print("Headless append to learnt.txt successful.")
                except Exception as e:
                    print("Headless append failed:", e)
            else:
                print("Capture for headless append failed (no text selected).")
            return

    # GUI mode
    if not SETTINGS["allow_multiple_instances"] and app_instance and app_instance.root.winfo_exists():
        if is_manual_open:
            app_instance.update_content(app_instance.context_text.get("1.0", tk.END))
        else:
            selected_text = capture_selected_text()
            app_instance.update_content(selected_text)
    else:
        selected_text = "" if is_manual_open else capture_selected_text()
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text(selected_text)
        if not SETTINGS["allow_multiple_instances"]:
            globals()["app_instance"] = new_app

def trigger_edit():
    global app_instance
    if not SETTINGS["allow_multiple_instances"] and app_instance and app_instance.root.winfo_exists():
        try:
            app_instance.edit_context()
        except Exception as e:
            print("Error while focusing existing window:", e)
    else:
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text("")
        new_app.edit_context()
        if not SETTINGS["allow_multiple_instances"]:
            globals()["app_instance"] = new_app

# -------------------------
# Settings window (Tk) for changing hotkeys
# -------------------------
settings_window = None

class SettingsWindow:
    def __init__(self, master):
        self.master = master
        self.win = tk.Toplevel(master)
        self.win.title("Settings - Hotkeys")
        if os.path.exists(ICON_PATH):
            try:
                self.win.iconbitmap(ICON_PATH)
            except Exception:
                pass
        self.win.geometry("420x220")
        self.win.resizable(False, False)

        self.entries = {}
        row = 0
        tk.Label(self.win, text="Edit hotkeys for actions (use '+' between modifiers):", anchor="w").grid(row=row, column=0, columnspan=3, padx=10, pady=(10,6), sticky="w")
        row += 1

        # show each hotkey
        for key, label in [("capture", "Capture selected text"),
                           ("manual", "Open blank editor"),
                           ("toggle", "Toggle No-GUI Learned Mode"),
                           ("edit", "Edit context / Focus")]:
            tk.Label(self.win, text=label, anchor="w").grid(row=row, column=0, padx=10, sticky="w")
            e = tk.Entry(self.win, width=28)
            e.grid(row=row, column=1, padx=6, sticky="w")
            e.insert(0, HOTKEYS.get(key, DEFAULT_HOTKEYS[key]))
            self.entries[key] = e
            # show default hint button
            def make_default_func(k):
                return lambda: e.delete(0, tk.END) or e.insert(0, DEFAULT_HOTKEYS[k])
            btn = tk.Button(self.win, text="Default", width=7, command=make_default_func(key))
            btn.grid(row=row, column=2, padx=6, sticky="w")
            row += 1

        # action buttons
        btn_frame = tk.Frame(self.win)
        btn_frame.grid(row=row, column=0, columnspan=3, pady=12)
        apply_btn = tk.Button(btn_frame, text="Apply", width=10, command=self.apply)
        apply_btn.pack(side="left", padx=6)
        reset_btn = tk.Button(btn_frame, text="Reset to Defaults", width=15, command=self.reset_defaults)
        reset_btn.pack(side="left", padx=6)
        close_btn = tk.Button(btn_frame, text="Close", width=10, command=self.close)
        close_btn.pack(side="left", padx=6)

        # ensure only one settings window
        self.win.protocol("WM_DELETE_WINDOW", self.close)

    def apply(self):
        # read entries, validate not empty, update HOTKEYS, save and re-register
        new_hotkeys = {}
        for k, entry in self.entries.items():
            val = entry.get().strip()
            if not val:
                tk.messagebox.showerror("Invalid hotkey", f"Hotkey for '{k}' cannot be empty.")
                return
            new_hotkeys[k] = val
        # if changed, save and re-register
        changed = any(new_hotkeys[k] != HOTKEYS.get(k, "") for k in new_hotkeys)
        if changed:
            HOTKEYS.update(new_hotkeys)
            save_hotkeys()
            # re-register hotkeys on main thread
            hidden_root.after(0, register_hotkeys)
            tk.messagebox.showinfo("Saved", "Hotkeys updated and applied.")
        else:
            tk.messagebox.showinfo("No changes", "No changes detected.")
        # keep window open

    def reset_defaults(self):
        for k, entry in self.entries.items():
            entry.delete(0, tk.END)
            entry.insert(0, DEFAULT_HOTKEYS[k])

    def close(self):
        try:
            self.win.destroy()
        except Exception:
            pass
        global settings_window
        settings_window = None

def open_settings_window():
    global settings_window
    if settings_window and getattr(settings_window, "win", None):
        try:
            settings_window.win.deiconify()
            settings_window.win.lift()
            settings_window.win.focus_force()
        except Exception:
            pass
        return
    settings_window = SettingsWindow(hidden_root)

# -------------------------
# Tray functionality (pystray)
# -------------------------
def _tray_show(icon, item):
    hidden_root.after(0, lambda: trigger_capture(is_manual_open=True))

def _tray_toggle(icon, item):
    hidden_root.after(0, toggle_no_gui_setting)

def _tray_open_settings(icon, item):
    hidden_root.after(0, open_settings_window)

def _tray_exit(icon, item):
    try:
        icon.stop()
    except Exception:
        pass
    try:
        keyboard.unhook_all()
    except Exception:
        pass
    hidden_root.after(0, hidden_root.quit)

class TrayIconWrapper:
    def __init__(self, icon_obj):
        self.icon = icon_obj

    def update_menu(self):
        # rebuild menu so labels can reflect current state if needed
        try:
            no_gui_text = ("Disable No-GUI in Learned Mode" if SETTINGS["no_gui_in_learned_mode"]
                           else "Enable No-GUI in Learned Mode")
            menu = pystray.Menu(
                pystray.MenuItem("Show Editor", _tray_show),
                pystray.MenuItem(no_gui_text, _tray_toggle),
                pystray.MenuItem("Settings...", _tray_open_settings),
                pystray.MenuItem("Exit", _tray_exit)
            )
            self.icon.menu = menu
        except Exception:
            pass

def create_tray_icon():
    global tray_icon
    if pystray is None or Image is None:
        print("pystray or Pillow missing — tray icon disabled.")
        return

    try:
        img = Image.open(ICON_PATH).convert("RGBA")
        img = img.resize((64, 64), Image.LANCZOS)
    except Exception:
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))

    no_gui_text = ("Disable No-GUI in Learned Mode" if SETTINGS["no_gui_in_learned_mode"]
                   else "Enable No-GUI in Learned Mode")
    menu = pystray.Menu(
        pystray.MenuItem("Show Editor", _tray_show),
        pystray.MenuItem(no_gui_text, _tray_toggle),
        pystray.MenuItem("Settings...", _tray_open_settings),
        pystray.MenuItem("Exit", _tray_exit)
    )
    icon = pystray.Icon("text_capturer", img, "Text Capturer", menu)
    wrapper = TrayIconWrapper(icon)
    tray_icon = wrapper

    # run detached or in background thread
    try:
        if hasattr(icon, "run_detached"):
            icon.run_detached()
        else:
            t = threading.Thread(target=icon.run, daemon=True)
            t.start()
    except Exception as e:
        print("Failed to start tray icon:", e)

# -------------------------
# Main
# -------------------------
if __name__ == "__main__":
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    # set icon for Tk windows if available
    if os.path.exists(ICON_PATH):
        try:
            hidden_root.iconbitmap(ICON_PATH)
        except Exception:
            pass

    load_settings()
    load_hotkeys()
    register_hotkeys()

    create_tray_icon()

    print("Hotkeys ACTIVE. Close this terminal to stop (or use tray Exit).")
    hidden_root.mainloop()
