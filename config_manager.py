# config_manager.py

import os
import json
import customtkinter as ctk
import paths

# --- Settings ---
DEFAULT_SETTINGS = {
    "allow_multiple_instances": False,
    "no_gui_in_learned_mode": False,
    "ui_theme": "dark",
    "enable_stale_tags_check": True,
    "stale_tags_hours": "2.0",
    "review_sort_order": "Due First"
}

# The main SETTINGS dictionary starts as a copy of the defaults.
SETTINGS = DEFAULT_SETTINGS.copy()

# --- Hotkeys ---
DEFAULT_HOTKEYS = { "capture": "ctrl+alt+s", "manual":  "ctrl+alt+q", "toggle":  "ctrl+alt+g", "edit":    "ctrl+alt+e" }
HOTKEYS = DEFAULT_HOTKEYS.copy()

# --- AI Settings ---
DEFAULT_AI_CONFIG = { 
                     "model_name": "gemini-2.5-flash-lite", 
                     "deconstruction_prompts": 
                         { "words_no_terms": "I want to know firstly 2 or 3 translations of this word: \"{context}\" in Arabic, its definition(s), and 4 sentence examples (preferably 2 for each meaning of the word, and with their Arabic translations). Present the output strictly as a single JSON object with a \"question\" key and an \"answer\" key. The \"answer\" key value must be one continuous formatted string (not a list, not nested objects). The string should contain: The Arabic translations The definition(s) Four example sentences (two for each meaning) with their Arabic translations The format inside \"answer\" should look like this (everything inside one string): \"answer\": \"Translations: ...\\n\\nDefinition 1: ...\\nTranslation: ...\\n- Example 1: ... → ...\\n- Example 2: ... → ...\\n\\nDefinition 2: ...\\nTranslation: ...\\n- Example 1: ... → ...\\n- Example 2: ... → ...\" Example (only to show format, not actual content): {{ \"question\": \"dappled\", \"answer\": \"Translations: منقّط، مبقّع، مرقّش\\n\\nDefinition 1: Marked with spots or rounded patches of color.\\nTranslation: منقّط أو مبقّع ببقع مستديرة.\\n- Example 1: The sunlight filtered through the leaves, creating a dappled pattern on the forest floor. → تسلل ضوء الشمس عبر الأوراق، خالقًا نمطًا منقّطًا على أرضية الغابة.\\n- Example 2: Her skin had a naturally dappled appearance from the sun. → كان لبشرتها مظهر طبيعي منقط بفعل الشمس.\\n\\nDefinition 2: Having irregular patches of contrasting color or shades.\\nTranslation: ذو بقع غير منتظمة من لون أو درجات متباينة.\\n- Example 1: The dappled coat of the fawn was perfect camouflage in the undergrowth. → كان معطف المها الصغير المرقط مموهًا مثاليًا في الشجيرات.\\n- Example 2: The sky was dappled with clouds, obscuring the sun intermittently. → كانت السماء مبقعة بالغيوم، محجبة الشمس بشكل متقطع.\" }}", 
                          
                          "words_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this sentence: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.", "questions_no_terms": "Take the following question and provide a concise, accurate answer. Rephrase the original question if necessary for clarity. Present the output as a single JSON object with a \"question\" key and an \"answer\" key. The question is: \"{context}\"", "questions_with_terms": "For each of the following terms: <{terms}>, what do they mean in the context of this question: \"{context}\"? For each term, give me the reply as a separate object in a JSON array, where each object has a 'question' and 'answer' key.", "learned_atomic": "Extract atomic facts from the text below. Each fact should be a distinct question-answer pair. Present the output as a JSON array of objects, where each object has a \"question\" key and an \"answer\" key.\n\nHere's the text:\n\n{context}" }, 
                         
                         "synthesis_prompts": { "default": "These two facts are related. Create a higher-level question that requires understanding both facts to answer correctly. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.", "learned_level_2": "These two level 2 facts are related. Create a 'compare and contrast' question based on them. Present the output as a single JSON object with a \"question\" key and an \"answer\" key.", "words_level_2": "Combine these two level 2 vocabulary words into a single complex sentence and ask for the definition of both. Present the output as a single JSON object with a \"question\" key and an \"answer\" key." }, "synthesis_review_delay_days": { "default": "1", "2": "4", "3": "8", "4": "16", "5": "24", "6": "32", "7": "48", "8": "72" } }
AI_CONFIG = DEFAULT_AI_CONFIG.copy()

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

def load_ai_config():
    if not os.path.exists(paths.AI_CONFIG_FILE): save_ai_config()
    try:
        with open(paths.AI_CONFIG_FILE, "r", encoding="utf-8") as f: data = json.load(f)
        for main_key, main_value in DEFAULT_AI_CONFIG.items():
            if isinstance(main_value, dict):
                if main_key not in data: data[main_key] = {}
                for sub_key, sub_value in main_value.items():
                    if sub_key not in data[main_key]: data[main_key][sub_key] = sub_value
            else:
                if main_key not in data: data[main_key] = main_value
        # Use global keyword to modify the actual global dictionary
        global AI_CONFIG
        AI_CONFIG = data
    except Exception as e: print(f"Error loading AI config: {e}")

def save_ai_config():
    try:
        with open(paths.AI_CONFIG_FILE, "w", encoding="utf-8") as f: json.dump(AI_CONFIG, f, indent=4)
    except Exception as e: print(f"Error saving AI config: {e}")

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