# paths.py

import os
import sys

# --- NEW: Central Application Name Constant ---
APP_NAME = "Quby"

def get_app_dir():
    """Gets the directory of the running application (or script)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    else:
        return os.path.abspath(os.path.dirname(__file__))

def get_user_data_dir():
    """Gets the appropriate user-specific data directory for the application."""
    # --- CHANGE: App name updated to Quby ---
    
    if sys.platform == "win32":
        base_dir = os.getenv('APPDATA')
    elif sys.platform == "darwin":
        base_dir = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        base_dir = os.path.join(os.path.expanduser('~'), '.config')
        
    if base_dir is None or not os.path.isdir(base_dir):
        base_dir = get_app_dir()

    user_data_dir = os.path.join(base_dir, APP_NAME)
    os.makedirs(user_data_dir, exist_ok=True)
    return user_data_dir

# --- Define constants for easy access throughout the application ---
APP_DIR = get_app_dir()
USER_DATA_DIR = get_user_data_dir()

# Specific file paths
DATABASE_PATH = os.path.join(USER_DATA_DIR, f'{APP_NAME.lower()}.db')
SETTINGS_FILE = os.path.join(USER_DATA_DIR, "settings.conf")
HOTKEYS_FILE = os.path.join(USER_DATA_DIR, "hotkeys.conf")
AI_CONFIG_FILE = os.path.join(USER_DATA_DIR, "ai_config.json")
LAST_MODE_FILE = os.path.join(USER_DATA_DIR, "last_mode.txt")
LAST_TAGS_FILE = os.path.join(USER_DATA_DIR, "last_tags.txt")
LAST_INSTRUCTIONS_FILE = os.path.join(USER_DATA_DIR, "last_instructions.txt") # <-- ADD THIS

# Path for the icon (this is part of the application, not user data)
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
ICON_PATH = os.path.join(BUNDLE_DIR, "learning.ico") # Icon filename can remain

# Path for legacy text files (now also in user data)
BASE_NOTES_PATH = os.path.join(USER_DATA_DIR, "notes")
os.makedirs(BASE_NOTES_PATH, exist_ok=True)

print(f"[*] Application Directory: {APP_DIR}")
print(f"[*] User Data Directory:   {USER_DATA_DIR}")