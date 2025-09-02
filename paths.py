import os
import sys

def get_app_dir():
    """Gets the directory of the running application (or script)."""
    if getattr(sys, "frozen", False):
        # The application is frozen (e.g., packaged by PyInstaller)
        return os.path.dirname(sys.executable)
    else:
        # The application is running as a normal script
        return os.path.abspath(os.path.dirname(__file__))

def get_user_data_dir():
    """
    Gets the appropriate user-specific data directory for the application.
    This is the correct place to store databases, configs, and logs.
    Example on Windows: C:/Users/<user>/AppData/Roaming/CognitiveForge
    """
    app_name = "CognitiveForge"
    
    if sys.platform == "win32":
        # Windows: %APPDATA%
        base_dir = os.getenv('APPDATA')
    elif sys.platform == "darwin":
        # macOS: ~/Library/Application Support/
        base_dir = os.path.join(os.path.expanduser('~'), 'Library', 'Application Support')
    else:
        # Linux: ~/.config/
        base_dir = os.path.join(os.path.expanduser('~'), '.config')
        
    # If for some reason the standard directory isn't found, fall back to the app directory
    if base_dir is None or not os.path.isdir(base_dir):
        base_dir = get_app_dir()

    user_data_dir = os.path.join(base_dir, app_name)
    
    # Ensure the directory exists
    os.makedirs(user_data_dir, exist_ok=True)
    
    return user_data_dir

# --- Define constants for easy access throughout the application ---

# Directory where the application executable or script is located
APP_DIR = get_app_dir()

# Directory where user-modifiable data (DB, configs) is stored
USER_DATA_DIR = get_user_data_dir()

# Specific file paths
DATABASE_PATH = os.path.join(USER_DATA_DIR, 'cognitive_forge.db')
SETTINGS_FILE = os.path.join(USER_DATA_DIR, "settings.conf")
HOTKEYS_FILE = os.path.join(USER_DATA_DIR, "hotkeys.conf")
AI_CONFIG_FILE = os.path.join(USER_DATA_DIR, "ai_config.json")
LAST_MODE_FILE = os.path.join(USER_DATA_DIR, "last_mode.txt")
LAST_TAGS_FILE = os.path.join(USER_DATA_DIR, "last_tags.txt")

# Path for the icon (this is part of the application, not user data)
# Note: BUNDLE_DIR is a special PyInstaller variable
BUNDLE_DIR = getattr(sys, "_MEIPASS", APP_DIR)
ICON_PATH = os.path.join(BUNDLE_DIR, "learning.ico")

# Path for legacy text files (now also in user data)
BASE_NOTES_PATH = os.path.join(USER_DATA_DIR, "notes")
os.makedirs(BASE_NOTES_PATH, exist_ok=True) # Ensure this sub-directory also exists

print(f"[*] Application Directory: {APP_DIR}")
print(f"[*] User Data Directory:   {USER_DATA_DIR}")