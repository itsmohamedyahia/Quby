# import sys
# import os
# import ctypes
# import threading
# import tkinter as tk
# from tkinter import messagebox
# import keyboard
# import pyperclip
# import time
# import win32gui
# import win32con
# import win32clipboard
# import string
# import json
# import database
# import ai_processor
# import dashboard_ui
# import browser_ui
# import review_ui
# import paths
# import datetime
# from tkinter import ttk

# CAPTURE_FAILED_TEXT = "**Either you haven't captured any text or capturing has failed. Press the 'escape' key to close the window and try again.**"

# # --- Global Window Instances ---
# dashboard_instance = None
# app_instance = None
# settings_window = None
# browser_instance = None
# tray_icon = None

# # --- UI and Tray Libraries ---
# try:
#     import customtkinter as ctk
# except ImportError:
#     print("FATAL ERROR: customtkinter library not found.")
#     sys.exit(1)
# try:
#     from PIL import Image, ImageDraw
#     import pystray
# except ImportError:
#     print("WARNING: pystray or Pillow library not found. Tray icon will not be available.")
#     Image = None
#     pystray = None

# class AppRoot:
#     def __init__(self):
#         self.root = None
#     def initialize(self):
#         if self.root is None:
#             self.root = tk.Tk()
#             self.root.withdraw()
#     def get(self):
#         return self.root

# app_root_manager = AppRoot()
# hidden_root = app_root_manager.get() # Initially None

# # --- App Setup ---
# ctk.set_appearance_mode("Dark")
# ctk.set_default_color_theme("blue")

# if sys.platform == "win32":
#     try:
#         ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(u"com.yourname.learningapp.refactored.installer")
#     except Exception:
#         pass

# # --- CHANGE: All path definitions are now handled by the 'paths' module ---
# # The old path logic here has been removed. We just use the imported constants.
# ICON_PATH = paths.ICON_PATH
# BASE_NOTES_PATH = paths.BASE_NOTES_PATH
# # --- END CHANGE ---

# SETTINGS = {
#     "allow_multiple_instances": False,
#     "no_gui_in_learned_mode": True,
#     "ui_theme": "dark",
#     # --- NEW: Stale Tags Feature Settings ---
#     "enable_stale_tags_check": True,
#     "stale_tags_hours": "2.0"
# }
# # --- File path for the new timestamp tracker ---
# LAST_CAPTURE_TIME_FILE = os.path.join(paths.USER_DATA_DIR, "last_capture_time.txt")

# # --- Hotkeys ---
# # CHANGE: Use path from the paths module
# HOTKEYS_FILE = paths.HOTKEYS_FILE
# DEFAULT_HOTKEYS = { "capture": "ctrl+alt+s", "manual":  "ctrl+alt+q", "toggle":  "ctrl+alt+g", "edit":    "ctrl+alt+e" }
# HOTKEYS = DEFAULT_HOTKEYS.copy()
# hotkey_handles = []

# last_pending_snippet = {'id': None, 'timer': None}


# # --- AI Settings ---
# AI_CONFIG_FILE = paths.AI_CONFIG_FILE
# DEFAULT_AI_CONFIG = {
#     "model_name": "gemini-2.5-flash-lite",
#     "deconstruction_prompts": {
#         "words_no_terms": "what does the word or expression \"{context}\" mean in arabic? provide one or more clear definitions. For each definition, provide at least one real-world english sentence example that uses the word/expression. Present the output as a single JSON object with a \"question\" key and an \"answer\" key. The question should be the word/expression itself.",
#         "words_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this sentence: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.",
#         "questions_no_terms": "Take the following question and provide a concise, accurate answer. Rephrase the original question if necessary for clarity. Present the output as a single JSON object with a \"question\" key and an \"answer\" key. The question is: \"{context}\"",
#         "questions_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this question: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.",
#         "learned_atomic": "Extract atomic facts from the text below. Each fact should be a distinct question-answer pair. Present the output as a JSON array of objects, where each object has a \"question\" key and an \"answer\" key.\n\nHere's the text:\n\n{context}"
#     },
#     "synthesis_prompts": {
#         "default": "These two facts are related. Create a higher-level question that requires understanding both facts to answer correctly. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.",
#         "learned_level_2": "These two level 2 facts are related. Create a 'compare and contrast' question based on them. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.",
#         "words_level_2": "Combine these two level 2 vocabulary words into a single complex sentence and ask for the definition of both. Present the output as a single JSON object with a \"question\" key and an \"answer\" key."
#     },
#     "synthesis_review_delay_days": {
#         "default": "1",
#         "2": "4",
#         "3": "8",
#         "4": "16",
#         "5": "24",
#         "6": "32",
#         "7": "48",
#         "8": "72"
#     }
# }
# AI_CONFIG = DEFAULT_AI_CONFIG.copy()

# # -------------------------
# # Settings load/save (Now with Self-Healing)
# # -------------------------
# def load_settings():
#     if not os.path.exists(paths.SETTINGS_FILE): save_settings()
#     try:
#         with open(paths.SETTINGS_FILE, "r", encoding="utf-8") as f:
#             for line in f:
#                 if "=" not in line: continue
#                 k, v = line.strip().split("=", 1)
#                 if k in SETTINGS:
#                     if isinstance(SETTINGS[k], bool): SETTINGS[k] = (v.lower() == "true")
#                     else: SETTINGS[k] = v
#     except Exception as e: print(f"Error loading settings: {e}")
#     apply_ui_theme()

# def save_settings():
#     try:
#         with open(paths.SETTINGS_FILE, "w", encoding="utf-8") as f:
#             for k, v in SETTINGS.items(): f.write(f"{k}={v}\n")
#     except Exception as e: print(f"Error saving settings: {e}")

# def load_hotkeys():
#     global HOTKEYS
#     if not os.path.exists(paths.HOTKEYS_FILE): save_hotkeys()
#     try:
#         with open(paths.HOTKEYS_FILE, "r", encoding="utf-8") as f: HOTKEYS.update(json.load(f))
#     except Exception as e: print(f"Error loading hotkeys: {e}")

# def save_hotkeys():
#     try:
#         with open(paths.HOTKEYS_FILE, "w", encoding="utf-8") as f: json.dump(HOTKEYS, f, indent=2)
#     except Exception as e: print(f"Error saving hotkeys: {e}")

# def load_ai_config():
#     global AI_CONFIG
#     if not os.path.exists(paths.AI_CONFIG_FILE): save_ai_config()
#     try:
#         with open(paths.AI_CONFIG_FILE, "r", encoding="utf-8") as f: data = json.load(f)
#         for main_key, main_value in DEFAULT_AI_CONFIG.items():
#             if isinstance(main_value, dict):
#                 if main_key not in data: data[main_key] = {}
#                 for sub_key, sub_value in main_value.items():
#                     if sub_key not in data[main_key]: data[main_key][sub_key] = sub_value
#             else:
#                 if main_key not in data: data[main_key] = main_value
#         AI_CONFIG = data
#     except Exception as e: print(f"Error loading AI config: {e}")

# def save_ai_config():
#     try:
#         with open(paths.AI_CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(AI_CONFIG, f, indent=4)
#     except Exception as e: print(f"Error saving AI config: {e}")

# def apply_ui_theme():
#     theme = SETTINGS.get("ui_theme", "dark").lower()
#     ctk.set_appearance_mode("Light" if theme == "light" else "Dark")

#     # IMPROVEMENT: Notify all potentially open windows to update theme-dependent styles.
#     for window_instance in [app_instance, dashboard_instance, settings_window, browser_instance]:
#         if window_instance:
#             # Handle both CTkToplevel (root) and regular windows (win)
#             window_widget = getattr(window_instance, 'root', getattr(window_instance, 'win', None))
#             if window_widget and window_widget.winfo_exists() and hasattr(window_instance, 'update_theme_dependent_styles'):
#                 window_instance.update_theme_dependent_styles()

# def toggle_no_gui_setting():
#     SETTINGS["no_gui_in_learned_mode"] = not SETTINGS["no_gui_in_learned_mode"]
#     save_settings()
#     status = "ENABLED" if SETTINGS["no_gui_in_learned_mode"] else "DISABLED"
#     print(f"No GUI in Learned Mode is now: {status}")
#     if tray_icon:
#         tray_icon.update_menu()

# def load_ai_config():
#     global AI_CONFIG
#     try:
#         with open(AI_CONFIG_FILE, "r", encoding="utf-8") as f:
#             data = json.load(f)
#             if isinstance(data, dict):
#                 for key in DEFAULT_AI_CONFIG:
#                     AI_CONFIG[key] = data.get(key, DEFAULT_AI_CONFIG[key])
#     except (FileNotFoundError, json.JSONDecodeError):
#         save_ai_config()
#     except Exception as e:
#         print(f"Error loading AI config: {e}")
        
# # -------------------------
# # Register/Unregister hotkeys
# # -------------------------
# def unregister_hotkeys():
#     global hotkey_handles
#     for handle in hotkey_handles:
#         try:
#             keyboard.remove_hotkey(handle)
#         except Exception:
#             pass
#     hotkey_handles = []

# def register_hotkeys():
#     global hotkey_handles
#     unregister_hotkeys()
#     print("Attempting to register hotkeys...") # <-- ADD THIS

#     try:
#         # Add a print statement to each lambda
#         h1 = keyboard.add_hotkey(HOTKEYS["capture"], lambda: (print("Capture hotkey triggered!"), hidden_root.after(0, trigger_capture, False)), suppress=True)
#         h2 = keyboard.add_hotkey(HOTKEYS["manual"], lambda: (print("Manual hotkey triggered!"), hidden_root.after(0, trigger_capture, True)), suppress=True)
#         h3 = keyboard.add_hotkey(HOTKEYS["toggle"], lambda: (print("Toggle hotkey triggered!"), hidden_root.after(0, toggle_no_gui_setting)), suppress=True)
#         h4 = keyboard.add_hotkey(HOTKEYS["edit"], lambda: (print("Edit hotkey triggered!"), hidden_root.after(0, trigger_edit)), suppress=True)
#         hotkey_handles.extend([h1, h2, h3, h4])
#         print("Hotkeys registered successfully.") # <-- ADD THIS
#     except Exception as e:
#         print(f"FATAL: Failed to register one or more hotkeys: {e}") # <-- ADD THIS

# # -------------------------
# # UI class
# # -------------------------
# def open_dashboard():
#     global dashboard_instance, hidden_root
#     if not (dashboard_instance and dashboard_instance.root.winfo_exists()):
#         dashboard_ui.ICON_PATH = paths.ICON_PATH
#         dashboard_instance = dashboard_ui.DashboardWindow(hidden_root.get())
#         # --- CHANGE: Removed the initial "Dashboard loaded" status message ---
#         # The status bar now starts clean.
#     else:
#         dashboard_instance.show()

# def update_status_bar(message):
#     """Global callback to update the dashboard status bar if it's open."""
#     if dashboard_instance and dashboard_instance.root.winfo_exists():
#         dashboard_instance.update_status(message)
#     print(f"[Status] {message}")
        


# def on_app_closed():
#     global app_instance
#     app_instance = None
#     print("Window closed. Ready for next capture.")

# def trigger_capture(is_manual_open=False):
#     global app_instance
#     print(f"--- trigger_capture called (is_manual_open={is_manual_open}) ---") # <-- ADD THIS
    
#     if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
#         # Check for stale tags before proceeding with headless capture
#         try:
#             if SETTINGS["enable_stale_tags_check"]:
#                 with open(LAST_CAPTURE_TIME_FILE, "r") as f:
#                     last_time = datetime.datetime.fromisoformat(f.read())
                
#                 hours_limit = float(SETTINGS["stale_tags_hours"])
#                 if datetime.datetime.now() - last_time > datetime.timedelta(hours=hours_limit):
#                     with open(paths.LAST_TAGS_FILE, "r") as f:
#                         stale_tags = f.read().strip()
                    
#                     if not headless_confirm_stale_tags(stale_tags):
#                         # User wants to edit, so we open the GUI instead
#                         is_manual_open = True # Force GUI open
#                         print("User chose to edit stale tags. Opening GUI editor.")
#         except (FileNotFoundError, ValueError):
#             # If files don't exist or are invalid, proceed normally
#             pass

#     with open(LAST_CAPTURE_TIME_FILE, "w") as f:
#         f.write(datetime.datetime.now().isoformat())
            
#     if not is_manual_open and SETTINGS["no_gui_in_learned_mode"]:
#         last_mode = ""
#         try:
#             with open(LAST_MODE_FILE, "r", encoding="utf-8") as f:
#                 last_mode = f.read().strip()
#         except Exception:
#             # If the file doesn't exist, we can't do headless mode.
#             pass
        
#         # If we successfully read a mode, proceed with headless capture
#         if last_mode:
#             selected_text = capture_selected_text()
#             if selected_text:
#                 process_headless_capture(selected_text, last_mode)
#             else:
#                 print("Capture for headless append failed (no text).")
#             return # IMPORTANT: Exit the function after headless processing
#     else: # Show the GUI
#         selected_text = "" if is_manual_open else capture_selected_text()
#         if app_instance and app_instance.root.winfo_exists():
#             app_instance.update_content(selected_text)
#         else:
#             app_instance = TextProcessorApp(hidden_root, on_app_closed)
#             app_instance.set_captured_text(selected_text)
            
#     # If not in headless mode, or if it was a manual open, show the GUI
#     if app_instance and app_instance.root.winfo_exists():
#         selected_text = "" if is_manual_open else capture_selected_text()
#         app_instance.update_content(selected_text)
#     else:
#         selected_text = "" if is_manual_open else capture_selected_text()
#         app_instance = TextProcessorApp(hidden_root, on_app_closed)
#         app_instance.set_captured_text(selected_text)


# # -------------------------
# # Tray functionality
# # -------------------------
# def toggle_theme_setting():
#     SETTINGS["ui_theme"] = "light" if SETTINGS.get("ui_theme", "dark") == "dark" else "dark"
#     save_settings()
#     apply_ui_theme()
#     if tray_icon: tray_icon.update_menu()

# def process_pending_snippet():
#     global last_pending_snippet
#     if last_pending_snippet['id'] is None:
#         return

#     snippet_id = last_pending_snippet['id']
#     last_pending_snippet['id'] = None
#     last_pending_snippet['timer'] = None

#     conn = database.get_db_connection()
#     cursor = conn.cursor()
    
#     cursor.execute("SELECT content FROM snippets WHERE id = ?", (snippet_id,))
#     row = cursor.fetchone()
    
#     if row:
#         cursor.execute("UPDATE snippets SET status = 'processed' WHERE id = ?", (snippet_id,))
#         conn.commit()
#         conn.close()
        
#         print(f"Buffer time expired. Processing snippet ID {snippet_id}...")
#         context = row['content']
#         threading.Thread(target=ai_processor.process_snippet, args=(snippet_id, context)).start()
#     else:
#         conn.close()

# def headless_confirm_no_tags():
#     root = tk.Tk()
#     root.withdraw()
#     root.geometry("1x1+"+str(root.winfo_screenwidth()//2)+"+"+str(root.winfo_screenheight()//2))
#     confirmed = messagebox.askyesno(
#         "No Tags Provided (Headless)",
#         "You are about to save a snippet in headless mode without any tags.\n\nAre you sure you want to continue?",
#         icon='warning',
#         parent=root
#     )
#     root.destroy()
#     return confirmed


# # -------------------------
# # Main
# # -------------------------
# if __name__ == "__main__":
#     # --- Initialize the hidden root window ---
#     app_root_manager.initialize()
#     hidden_root = app_root_manager.get() # Now it's a real Tk object

#     # --- Load all configurations ---
#     load_settings()
#     load_hotkeys()
#     load_ai_config()
    
#     # --- Initialize database ---
#     database.create_tables()

#     # --- Start background services ---
#     register_hotkeys()
#     create_tray_icon()

#     print("Cognitive Forge is running. Use tray icon or hotkeys.")
    
#     # Start the main UI loop
#     hidden_root.mainloop()

#     # --- Cleanup ---

# main_app.py
import tkinter as tk
import keyboard
import app_state
import config_manager
import database
import paths
import app_logic
import tray_icon_manager
import ai_processor

def update_status_bar(message):
    """Global callback to update the dashboard status bar if it's open."""
    if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
        app_state.dashboard_instance.update_status(message)
    print(f"[Status] {message}")

def initialize_app():
    """Create the main window and connect all the modules."""
    app_state.hidden_root = tk.Tk()
    app_state.hidden_root.withdraw()
    
    ai_processor.status_callback = update_status_bar
    config_manager.load_all_configs()
    database.create_tables()
    app_logic.register_hotkeys()
    tray_icon_manager.create_tray_icon()

def main():
    """Main execution block."""
    initialize_app()
    # --- CHANGE: Use the constant for the startup message ---
    print(f"{paths.APP_NAME} is running. Use tray icon or hotkeys.")
    app_state.hidden_root.mainloop()
    # --- Cleanup ---
    if app_state.tray_icon:
        app_state.tray_icon.stop()
    keyboard.unhook_all()
    # --- CHANGE: Use the constant for the shutdown message ---
    print(f"{paths.APP_NAME} has shut down.")

if __name__ == "__main__":
    main()