import tkinter as tk
from tkinter import messagebox
import keyboard
import pyperclip
import time
import datetime
import threading
import os
import win32clipboard
import win32gui
import string
import app_state
from config_manager import SETTINGS, HOTKEYS, save_settings
import paths
import ai_processor
from capture_ui import TextProcessorApp
import database

hotkey_handles = []


def unregister_hotkeys():
    global hotkey_handles
    for handle in hotkey_handles:
        try: keyboard.remove_hotkey(handle)
        except: pass
    hotkey_handles = []

def register_hotkeys():
    global hotkey_handles
    unregister_hotkeys()
    try:
        h1 = keyboard.add_hotkey(HOTKEYS["capture"], lambda: app_state.hidden_root.after(0, trigger_capture, False), suppress=True)
        h2 = keyboard.add_hotkey(HOTKEYS["manual"], lambda: app_state.hidden_root.after(0, trigger_capture, True), suppress=True)
        h3 = keyboard.add_hotkey(HOTKEYS["toggle"], lambda: app_state.hidden_root.after(0, toggle_no_gui_setting), suppress=True)
        h4 = keyboard.add_hotkey(HOTKEYS["edit"], lambda: app_state.hidden_root.after(0, trigger_edit), suppress=True)
        hotkey_handles.extend([h1, h2, h3, h4])
        print("Hotkeys registered successfully.")
    except Exception as e:
        print(f"Failed to register one or more hotkeys: {e}")

def toggle_no_gui_setting():
    SETTINGS["no_gui_in_learned_mode"] = not SETTINGS["no_gui_in_learned_mode"]
    save_settings()
    status = "ENABLED" if SETTINGS["no_gui_in_learned_mode"] else "DISABLED"
    print(f"No GUI in Learned Mode is now: {status}")
    if app_state.tray_icon:
        app_state.tray_icon.update_menu()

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
    app_state.app_instance = None

def trigger_capture(is_manual_open=False):
    LAST_CAPTURE_TIME_FILE = os.path.join(paths.USER_DATA_DIR, "last_capture_time.txt")
    if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
        try:
            if SETTINGS["enable_stale_tags_check"]:
                with open(LAST_CAPTURE_TIME_FILE, "r") as f: last_time = datetime.datetime.fromisoformat(f.read())
                hours_limit = float(SETTINGS["stale_tags_hours"])
                if datetime.datetime.now() - last_time > datetime.timedelta(hours=hours_limit):
                    with open(paths.LAST_TAGS_FILE, "r") as f: stale_tags = f.read().strip()
                    user_wants_to_edit = headless_confirm_stale_tags(stale_tags)
                    if user_wants_to_edit is None: return
                    if user_wants_to_edit: is_manual_open = True
        except (FileNotFoundError, ValueError): pass

    with open(LAST_CAPTURE_TIME_FILE, "w") as f: f.write(datetime.datetime.now().isoformat())

    if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
        last_mode = ""
        try:
            with open(paths.LAST_MODE_FILE, "r") as f: last_mode = f.read().strip()
        except Exception: pass
        if last_mode:
            selected_text = capture_selected_text()
            if selected_text: process_headless_capture(selected_text, last_mode)
            return

    selected_text = "" if is_manual_open else capture_selected_text()
    if app_state.app_instance and app_state.app_instance.root.winfo_exists():
        app_state.app_instance.update_content(selected_text)
    else:
        app_state.app_instance = TextProcessorApp(app_state.hidden_root, on_app_closed)
        app_state.app_instance.set_captured_text(selected_text)

def headless_confirm_stale_tags(tags):
    root = tk.Tk()
    root.withdraw()
    root.geometry(f"1x1+{root.winfo_screenwidth()//2}+{root.winfo_screenheight()//2}")
    
    msg = (f"It's been a while! Your last used tags were:\n\n'{tags}'\n\n"
           "Do you want to continue with these tags?")
    
    # tk.messagebox with custom buttons is complex. Using customtkinter's dialog is cleaner.
    dialog = ctk.CTkInputDialog(text=msg, title="Confirm Stale Tags")
    # This is a workaround as CTkInputDialog doesn't directly support custom buttons.
    # A custom Toplevel would be better, but this is a simpler implementation.
    # For now, we will use a standard messagebox.
    
    confirmed = messagebox.askyesnocancel(
        "Confirm Stale Tags",
        msg,
        icon='question',
        parent=root,
        # In a real app, you might create a custom dialog for "Yes", "No, Edit" buttons.
        # For now, Yes/No maps to Continue/Open Editor. Cancel stops the action.
    )
    root.destroy()
    
    if confirmed is None: # User pressed Cancel
        return False # This will effectively stop the capture
        
    if not confirmed: # User pressed No
        is_manual_open = True # This is the flag that will be checked
        return False

    return True # User pressed Yes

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
        