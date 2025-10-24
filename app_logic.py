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
import win32process

import app_state
from config_manager import SETTINGS, HOTKEYS, save_settings
import paths
import ai_processor
from capture_ui import TextProcessorApp
import database
import fleeting_message_ui # <-- ADD THIS IMPORT

hotkey_handles = []

def unregister_hotkeys():
    """Removes all currently registered global hotkeys."""
    global hotkey_handles
    for handle in hotkey_handles:
        try: keyboard.remove_hotkey(handle)
        except: pass
    hotkey_handles = []

def register_hotkeys():
    """Registers all global hotkeys for the application."""
    global hotkey_handles
    unregister_hotkeys()
    try:
        # --- FIX: Use `trigger_on_release=True` to prevent stuck modifier keys AND fix capture. ---
        # This combination is the most stable. It waits for you to release the hotkey
        # before running the code, preventing key conflicts during the capture simulation.
        # We also need `suppress=True` for the capture simulation to work reliably without
        # the foreground app also trying to interpret the hotkey.
        callback = lambda: app_state.hidden_root.after(50, trigger_capture, False)
        h1 = keyboard.add_hotkey(HOTKEYS["capture"], callback, suppress=True, trigger_on_release=True)

        manual_callback = lambda: app_state.hidden_root.after(50, trigger_capture, True)
        h2 = keyboard.add_hotkey(HOTKEYS["manual"], manual_callback, suppress=True, trigger_on_release=True)

        toggle_callback = lambda: app_state.hidden_root.after(50, toggle_no_gui_setting)
        h3 = keyboard.add_hotkey(HOTKEYS["toggle"], toggle_callback, suppress=True, trigger_on_release=True)

        edit_callback = lambda: app_state.hidden_root.after(50, trigger_edit)
        h4 = keyboard.add_hotkey(HOTKEYS["edit"], edit_callback, suppress=True, trigger_on_release=True)
        # --- END FIX ---

        hotkey_handles.extend([h1, h2, h3, h4])
        print("Hotkeys registered successfully.")
    except Exception as e:
        print(f"Failed to register one or more hotkeys: {e}")

def toggle_no_gui_setting():
    """Toggles the headless mode setting and shows a confirmation."""
    SETTINGS["no_gui_in_learned_mode"] = not SETTINGS["no_gui_in_learned_mode"]
    save_settings()
    status = "ENABLED" if SETTINGS["no_gui_in_learned_mode"] else "DISABLED"
    
    # --- SHOW FLEETING MESSAGE ---
    message = f"Headless Mode: {status}"
    fleeting_message_ui.show_fleeting_message(message, app_state.hidden_root)
    
    print(f"No GUI / Headless Mode is now: {status}")
    if app_state.tray_icon:
        app_state.tray_icon.update_menu()

def get_clipboard_text():
    """Safely retrieves text from the system clipboard."""
    for _ in range(5):
        try:
            win32clipboard.OpenClipboard()
            data = ""
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT): data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_TEXT): data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT).decode("utf-8", errors="ignore")
            win32clipboard.CloseClipboard()
            return data
        except Exception: time.sleep(0.05)
        finally:
            try: win32clipboard.CloseClipboard()
            except Exception: pass
    return ""

def capture_selected_text():
    """
    Captures selected text using the best method based on whether the
    focused window belongs to this application or an external one.
    """
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd: return ""

        # Get the process ID of the foreground window
        _, remote_pid = win32process.GetWindowThreadProcessId(hwnd)
        current_pid = os.getpid()

        # --- HYBRID LOGIC ---
        # Check if the focused window belongs to our own application
        if remote_pid == current_pid:
            print("Capturing from own app window. Using direct widget text extraction.")
            focused_widget = app_state.hidden_root.focus_get()
            # --- FIX: Check if the focused widget is a text-like widget before calling .get() ---
            if focused_widget and hasattr(focused_widget, 'get'):
                try:
                    # Direct extraction is faster and doesn't touch the clipboard
                    selected_text = focused_widget.get("sel.first", "sel.last")
                    return selected_text.strip()
                except tk.TclError:
                    # This happens if no text is selected or widget doesn't support it
                    return ""
            return "" # Return empty if focus is on a non-text widget (like the window itself)
        else:
            # For external applications, use the reliable keyboard simulation method
            print("Capturing from external app. Simulating Ctrl+C.")
            original_clipboard = get_clipboard_text()
            pyperclip.copy("")
            selected_text = ""
            try:
                keyboard.send("ctrl+c")
                time.sleep(0.1) # Give the OS a moment to update the clipboard
                selected_text = get_clipboard_text()
            except Exception as e:
                print(f"An unexpected capture error occurred: {e}")
            finally:
                # Restore the original clipboard content
                try:
                    win32clipboard.OpenClipboard()
                    win32clipboard.EmptyClipboard()
                    if original_clipboard:
                        win32clipboard.SetClipboardText(original_clipboard, win32clipboard.CF_UNICODETEXT)
                    win32clipboard.CloseClipboard()
                except Exception as e_restore:
                    print(f"Failed to restore original clipboard: {e_restore}")
                    try: pyperclip.copy(original_clipboard)
                    except: pass
            
            return selected_text.strip()
            
    except Exception as e:
        print(f"A general error occurred in capture_selected_text: {e}")
        return ""

def on_app_closed():
    """Callback function to reset the global instance tracker when the capture UI is closed."""
    app_state.app_instance = None

def trigger_capture(is_manual_open=False):
    """The main logic for handling a capture hotkey press."""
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

        if not is_manual_open: # This check prevents headless from running when stale tags forces manual open
            last_mode = ""
            try:
                with open(paths.LAST_MODE_FILE, "r") as f: last_mode = f.read().strip()
            except Exception: pass

            if last_mode:
                selected_text = capture_selected_text()
                if selected_text:
                    if last_mode == "free":
                        process_headless_free_capture(selected_text)
                    else:
                        process_headless_capture(selected_text, last_mode)
                else:
                    print("Capture for headless append failed (no text).")
                return

    # Fallback to opening the GUI
    selected_text = "" if is_manual_open else capture_selected_text()
    if app_state.app_instance and app_state.app_instance.root.winfo_exists():
        app_state.app_instance.update_content(selected_text)
    else:
        app_state.app_instance = TextProcessorApp(app_state.hidden_root, on_app_closed)
        app_state.app_instance.set_captured_text(selected_text)
def trigger_edit():
    """Handles the edit hotkey press."""
    if app_state.last_pending_snippet['timer'] is not None:
        print(f"Edit requested. Cancelling processing for snippet ID {app_state.last_pending_snippet['id']}.")
        app_state.last_pending_snippet['timer'].cancel()
        app_state.last_pending_snippet['timer'] = None
    if app_state.app_instance and app_state.app_instance.root.winfo_exists():
        app_state.app_instance.edit_context()
    else:
        app_state.app_instance = TextProcessorApp(app_state.hidden_root, on_app_closed)
        if app_state.last_pending_snippet['id'] is not None:
            conn = database.get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT content FROM snippets WHERE id = ?", (app_state.last_pending_snippet['id'],))
            row = cursor.fetchone()
            conn.close()
            if row: app_state.app_instance.set_captured_text(row['content'])
        else: app_state.app_instance.set_captured_text("")
        app_state.app_instance.edit_context()

def headless_confirm_stale_tags(tags):
    """Pops up a confirmation dialog for stale tags in headless mode."""
    root = tk.Tk()
    root.withdraw()
    root.geometry(f"1x1+{root.winfo_screenwidth()//2}+{root.winfo_screenheight()//2}")
    msg = (f"It's been a while! Your last used tags were:\n\n'{tags}'\n\n" "Continue with these tags?")
    response = messagebox.askyesnocancel("Confirm Stale Tags", msg, icon='question', parent=root)
    root.destroy()
    if response is None: return None
    if not response: return True
    return False

def process_headless_capture(text, mode):
    """Processes a capture in headless mode with mode-aware tagging."""
    print(f"Processing headless capture for mode: '{mode}'...")
    try:
        final_tags_str = ""
        if mode == "words":
            last_tags_str = ""
            try:
                with open(paths.LAST_TAGS_FILE, "r") as f: last_tags_str = f.read().strip()
            except FileNotFoundError: pass
            last_tags_list = [tag.strip() for tag in last_tags_str.split(',') if tag.strip()]
            if "vocabulary" not in last_tags_list:
                final_tags_str = "vocabulary" if not last_tags_str else last_tags_str + ", vocabulary"
            else:
                final_tags_str = last_tags_str
        else:
            last_tags_str = ""
            try:
                with open(paths.LAST_TAGS_FILE, "r") as f: last_tags_str = f.read().strip()
            except FileNotFoundError: pass
            tags_list = [tag.strip() for tag in last_tags_str.split(',') if tag.strip()]
            if "vocabulary" in tags_list: tags_list.remove("vocabulary")
            final_tags_str = ", ".join(tags_list)
        
        # We want the review window to appear for these captures too.
        threading.Thread(
            target=ai_processor.main_process_capture,
            args=(mode, text, "", final_tags_str, True),
            daemon=True
        ).start()
    except Exception as e:
        print(f" -> Error during headless processing: {e}")

def process_headless_free_capture(text):
    """Processes a capture when the last mode was 'free'."""
    print("Processing headless capture for mode: 'free'...")
    try:
        last_instructions = ""
        try:
            with open(paths.LAST_INSTRUCTIONS_FILE, "r", encoding="utf-8") as f:
                last_instructions = f.read().strip()
        except FileNotFoundError:
            pass
            
        # --- FINALIZED LOGIC ---
        if not last_instructions:
            # If no instructions, default to "explain"
            prompt = f"Explain the following text:\n\n{text}"
            instructions = "" # No system prompt
            tags = "explanation"
        else:
            prompt = text
            instructions = last_instructions
            tags = "free_mode"

        # This will get a raw response, package it as one card, and trigger the viewer.
        threading.Thread(
            target=ai_processor.process_headless_free_prompt,
            args=(instructions, prompt, tags),
            daemon=True
        ).start()

    except Exception as e:
        print(f" -> Error during headless free processing: {e}")