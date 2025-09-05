# app_logic.py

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
import win32con
import win32process
import win32api
import string

import app_state
from config_manager import SETTINGS, HOTKEYS, save_settings
import paths
import ai_processor
from capture_ui import TextProcessorApp
import database


import ctypes
from ctypes import wintypes

# constants
SMTO_ABORTIFHUNG = 0x0002
SEND_TIMEOUT_MS = 500
WM_COPY = win32con.WM_COPY

# ctypes prototypes
user32 = ctypes.windll.user32
SendMessageTimeoutW = user32.SendMessageTimeoutW
AttachThreadInput = user32.AttachThreadInput
GetWindowThreadProcessId = win32process.GetWindowThreadProcessId
GetForegroundWindow = win32gui.GetForegroundWindow
GetFocus = win32gui.GetFocus
SetForegroundWindow = win32gui.SetForegroundWindow
EnumChildWindows = win32gui.EnumChildWindows
GetClassName = win32gui.GetClassName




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
        h1 = keyboard.add_hotkey(HOTKEYS["capture"], lambda: app_state.hidden_root.after(50, trigger_capture, False), suppress=True)
        h2 = keyboard.add_hotkey(HOTKEYS["manual"], lambda: app_state.hidden_root.after(50, trigger_capture, True), suppress=True)
        h3 = keyboard.add_hotkey(HOTKEYS["toggle"], lambda: app_state.hidden_root.after(50, toggle_no_gui_setting), suppress=True)
        h4 = keyboard.add_hotkey(HOTKEYS["edit"], lambda: app_state.hidden_root.after(50, trigger_edit), suppress=True)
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
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_UNICODETEXT): data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
            elif win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_TEXT): data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT).decode("utf-8", errors="ignore")
            win32clipboard.CloseClipboard()
            return data
        except Exception: time.sleep(0.05)
        finally:
            try: win32clipboard.CloseClipboard()
            except Exception: pass
    return ""

def _send_wm_copy_timeout(hwnd, timeout_ms=SEND_TIMEOUT_MS):
    """Send WM_COPY using SendMessageTimeout. Returns True if succeeded."""
    try:
        result = wintypes.DWORD()
        # SMTO_ABORTIFHUNG ensures we don't hang forever
        res = SendMessageTimeoutW(wintypes.HWND(hwnd),
                                  wintypes.UINT(WM_COPY),
                                  wintypes.WPARAM(0),
                                  wintypes.LPARAM(0),
                                  wintypes.UINT(SMTO_ABORTIFHUNG),
                                  wintypes.UINT(timeout_ms),
                                  ctypes.byref(result))
        return bool(res)
    except Exception as e:
        print(f"_send_wm_copy_timeout failed: {e}")
        return False

def _find_edit_child(hwnd):
    """
    Try to find a child Edit/RichEdit control. Returns hwnd of child or None.
    """
    found = {"hwnd": None}
    def _cb(child_hwnd, lparam):
        try:
            cls = GetClassName(child_hwnd).lower()
            # common class names for editable text controls
            if any(k in cls for k in ("edit", "richedit", "rich_edit", "richedit20", "richtextbox")):
                found["hwnd"] = child_hwnd
                return False  # stop enumeration
        except Exception:
            pass
        return True  # continue
    try:
        EnumChildWindows(hwnd, _cb, None)
    except Exception:
        pass
    return found["hwnd"]

def capture_selected_text():
    """
    Robust capture: own-widget -> WM_COPY to focused child via SendMessageTimeout ->
    fallback to simulating Ctrl+C after attaching threads and bringing window to foreground.
    """
    original_clipboard = get_clipboard_text()
    pyperclip.copy("")  # clear clipboard so we can detect capture
    time.sleep(0.05)

    selected_text = ""

    try:
        hwnd = GetForegroundWindow()
        if not hwnd:
            return ""

        _, remote_pid = GetWindowThreadProcessId(hwnd)
        current_pid = os.getpid()

        if remote_pid == current_pid:
            # own window -> use widget selection
            print("Capturing from own app window. Using direct widget text extraction.")
            focused_widget = app_state.hidden_root.focus_get()
            if focused_widget:
                try:
                    selected_text = focused_widget.get("sel.first", "sel.last")
                except tk.TclError:
                    selected_text = ""
            selected_text = selected_text or ""
            pyperclip.copy(original_clipboard)
            return selected_text.strip()

        # external window branch
        print("Capturing from external app. Trying robust methods.")

        # 1) Attach thread input to be able to get focus control in remote thread
        remote_thread_id = win32process.GetWindowThreadProcessId(hwnd)[0]
        current_thread_id = win32api.GetCurrentThreadId()
        attached = False
        try:
            attached = bool(AttachThreadInput(current_thread_id, remote_thread_id, True))
        except Exception as e:
            print(f"AttachThreadInput failed: {e}")
            attached = False

        try:
            # attempt to get the control that actually has the focus
            hwnd_focus = GetFocus()
            target_hwnd = hwnd_focus if hwnd_focus else hwnd

            # if focus is top-level, try to find an edit child
            if target_hwnd == hwnd:
                child_edit = _find_edit_child(hwnd)
                if child_edit:
                    target_hwnd = child_edit

            # 2) Try SendMessageTimeout(WM_COPY) to target control
            wm_ok = _send_wm_copy_timeout(target_hwnd)
            if wm_ok:
                # immediately read clipboard
                selected_text = get_clipboard_text()
                if selected_text:
                    print("Captured via SendMessageTimeout(WM_COPY).")
            else:
                print("WM_COPY via SendMessageTimeout did not succeed or timed out.")

            # 3) If clipboard empty, fallback to making window foreground and simulating Ctrl+C
            if not selected_text:
                try:
                    # bring window to foreground, set focus, then send Ctrl+C
                    SetForegroundWindow(hwnd)
                    # Small pause to ensure window gets activation
                    time.sleep(0.05)
                    # try focusing the target control if possible
                    try:
                        win32gui.SetFocus(target_hwnd)
                    except Exception:
                        pass

                    # use keyboard module to send a global Ctrl+C (works across many apps)
                    keyboard.send('ctrl+c')
                    time.sleep(0.05)
                    selected_text = get_clipboard_text()
                    if selected_text:
                        print("Captured via simulated Ctrl+C.")
                except Exception as e:
                    print(f"Ctrl+C fallback failed: {e}")

        finally:
            # detach if we attached earlier
            if attached:
                try:
                    AttachThreadInput(current_thread_id, remote_thread_id, False)
                except Exception:
                    pass

    except Exception as e:
        print(f"An unexpected capture error occurred: {e}")

    # Restore clipboard
    pyperclip.copy(original_clipboard)
    return (selected_text or "").strip()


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
            else: print("Capture for headless append failed (no text).")
            return

    selected_text = "" if is_manual_open else capture_selected_text()
    if app_state.app_instance and app_state.app_instance.root.winfo_exists():
        app_state.app_instance.update_content(selected_text)
    else:
        app_state.app_instance = TextProcessorApp(app_state.hidden_root, on_app_closed)
        app_state.app_instance.set_captured_text(selected_text)

def trigger_edit():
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
    print(f"Processing headless capture for mode: '{mode}'...")
    try:
        final_tags_str = ""
        if mode == "words":
            last_tags_str = ""
            try:
                with open(paths.LAST_TAGS_FILE, "r") as f: last_tags_str = f.read().strip()
            except FileNotFoundError: pass
            last_tags_list = [tag.strip() for tag in last_tags_str.split(',') if tag.strip()]
            if "vocabulary" in last_tags_list: final_tags_str = last_tags_str
            else: final_tags_str = "vocabulary"
        else:
            last_tags_str = ""
            try:
                with open(paths.LAST_TAGS_FILE, "r") as f: last_tags_str = f.read().strip()
            except FileNotFoundError: pass
            tags_list = [tag.strip() for tag in last_tags_str.split(',') if tag.strip()]
            if "vocabulary" in last_tags_list: tags_list.remove("vocabulary")
            final_tags_str = ", ".join(tags_list)
        
        threading.Thread(
            target=ai_processor.main_process_capture,
            args=(mode, text, "", final_tags_str),
            daemon=True
        ).start()
    except Exception as e:
        print(f" -> Error during headless processing: {e}")