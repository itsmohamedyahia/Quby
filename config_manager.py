# config_manager.py

import os
import json
import customtkinter as ctk
import paths
import importlib.resources  # <-- Import the necessary library
import copy # <-- Import copy module

# --- Settings ---
DEFAULT_SETTINGS = {
    "allow_multiple_instances": False,
    "no_gui_in_learned_mode": False,
    "ui_theme": "dark",
    "enable_stale_tags_check": True,
    "stale_tags_hours": "2.0",
    "review_sort_order": "Due First",
    "show_cards_after_capture": False,
    "disable_ai_thinking": False, 
    "close_viewer_hotkey": "ctrl_escape"
}

# The main SETTINGS dictionary starts as a copy of the defaults.
SETTINGS = DEFAULT_SETTINGS.copy()

# --- Hotkeys ---
DEFAULT_HOTKEYS = { "capture": "ctrl+alt+s", "manual":  "ctrl+alt+q", "toggle":  "ctrl+alt+g", "edit":    "ctrl+alt+e" }
HOTKEYS = DEFAULT_HOTKEYS.copy()

# --- NEW: Helper function to load prompts from the package data ---
def _load_prompts_from_package(category, prompt_keys):
    """
    Loads prompts from .txt files stored within the application's package data.
    - category (str): The sub-folder name (e.g., 'deconstruction').
    - prompt_keys (list): A list of prompt filenames (without extension).
    """
    prompts = {}
    for key in prompt_keys:
        try:
            # Access the data file within the 'default_prompts' package
            resource_path = importlib.resources.files('default_prompts').joinpath(category, f"{key}.txt")
            prompts[key] = resource_path.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            print(f"FATAL: Embedded prompt file not found: default_prompts/{category}/{key}.txt")
            prompts[key] = "" 
        except Exception as e:
            print(f"FATAL: Error loading embedded prompt {key}: {e}")
            prompts[key] = ""
    return prompts

# --- AI Settings (Now loaded from embedded package data) ---
DECONSTRUCTION_PROMPT_KEYS = [
    "words_no_terms", "words_with_terms", "questions_no_terms",
    "questions_with_terms", "learned_atomic"
]

SYNTHESIS_PROMPT_KEYS = [
    "default", "learned_level_2", "words_level_2"
]

FREE_MODE_PROMPT_KEYS = [
    "generate_cards_from_selection", "generate_cards_from_all", "explain_terms"
]

DEFAULT_AI_CONFIG = {
    "model_name": "gemini-2.5-flash-lite",
    "deconstruction_prompts": _load_prompts_from_package("deconstruction", DECONSTRUCTION_PROMPT_KEYS),
    "synthesis_prompts": _load_prompts_from_package("synthesis", SYNTHESIS_PROMPT_KEYS),
    "free_mode_prompts": _load_prompts_from_package("free_mode", FREE_MODE_PROMPT_KEYS), 
    "synthesis_review_delay_days": { "default": "1", "2": "4", "3": "8", "4": "16", "5": "24", "6": "32", "7": "48", "8": "72" }
}
AI_CONFIG = copy.deepcopy(DEFAULT_AI_CONFIG) # Start with a deep copy of the defaults

def load_settings():
    if not os.path.exists(paths.SETTINGS_FILE): save_settings()
    try:
        with open(paths.SETTINGS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if "=" not in line: continue
                k, v = line.strip().split("=", 1)
                if k in SETTINGS:
                    if isinstance(SETTINGS[k], bool): SETTINGS[k] = (v.lower() == "true")
                    else: SETTINGS[k] = v
    except Exception as e: print(f"Error loading settings: {e}")
    apply_ui_theme()

def save_settings():
    try:
        with open(paths.SETTINGS_FILE, "w", encoding="utf-8") as f:
            for k, v in SETTINGS.items(): f.write(f"{k}={v}\n")
    except Exception as e: print(f"Error saving settings: {e}")

def load_hotkeys():
    if not os.path.exists(paths.HOTKEYS_FILE): save_hotkeys()
    try:
        with open(paths.HOTKEYS_FILE, "r", encoding="utf-8") as f: HOTKEYS.update(json.load(f))
    except Exception as e: print(f"Error loading hotkeys: {e}")

def save_hotkeys():
    try:
        with open(paths.HOTKEYS_FILE, "w", encoding="utf-8") as f: json.dump(HOTKEYS, f, indent=2)
    except Exception as e: print(f"Error saving hotkeys: {e}")

def _deep_update(source, overrides):
    """Recursively update a dictionary."""
    for key, value in overrides.items():
        if isinstance(value, dict) and key in source:
            source[key] = _deep_update(source.get(key, {}), value)
        else:
            source[key] = value
    return source

def _create_user_config_diff(defaults, current):
    """
    Recursively compares the current config to the defaults and returns a
    dictionary containing only the user's changes or additions.
    """
    diff = {}
    for key, current_value in current.items():
        default_value = defaults.get(key)
        
        if default_value is None:
            diff[key] = current_value
            continue

        if isinstance(current_value, dict) and isinstance(default_value, dict):
            nested_diff = _create_user_config_diff(default_value, current_value)
            if nested_diff:
                diff[key] = nested_diff
        elif current_value != default_value:
            # The logic in settings_ui now prevents current_value from being an empty string,
            # so this comparison is now safe and sufficient.
            diff[key] = current_value
            
    return diff

def load_ai_config():
    """
    Loads the user's AI config from disk, overriding the defaults.
    """
    global AI_CONFIG
    # Start with a fresh copy of the defaults. This is the key.
    AI_CONFIG = copy.deepcopy(DEFAULT_AI_CONFIG)
    
    if os.path.exists(paths.AI_CONFIG_FILE):
        try:
            with open(paths.AI_CONFIG_FILE, "r", encoding="utf-8") as f:
                user_config = json.load(f)
            # Apply the user's saved overrides on top of the fresh defaults.
            AI_CONFIG = _deep_update(AI_CONFIG, user_config)
        except (json.JSONDecodeError, TypeError) as e:
            print(f"Error loading AI config file, it might be corrupted. Using defaults. Error: {e}")
            # Saving will now create a clean (likely empty) config file.
            save_ai_config()
    else:
        # If no user config exists, create one.
        save_ai_config()

def save_ai_config():
    """
    Saves only the user's modifications to the AI config.
    """
    try:
        user_overrides = _create_user_config_diff(DEFAULT_AI_CONFIG, AI_CONFIG)
        with open(paths.AI_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(user_overrides, f, indent=4)
        print("User AI config overrides saved successfully.")
    except Exception as e:
        print(f"Error saving AI config: {e}")

def apply_ui_theme():
    # Import here to avoid circular dependencies at top level
    import app_state
    theme = SETTINGS.get("ui_theme", "dark").lower()
    ctk.set_appearance_mode("Light" if theme == "light" else "Dark")
    for window_instance in [app_state.app_instance, app_state.dashboard_instance, app_state.settings_window, app_state.browser_instance]:
        if window_instance:
            window_widget = getattr(window_instance, 'root', getattr(window_instance, 'win', None))
            if window_widget and window_widget.winfo_exists() and hasattr(window_instance, 'update_theme_dependent_styles'):
                window_instance.update_theme_dependent_styles()

def load_all_configs():
    load_settings()
    load_hotkeys()
    load_ai_config()