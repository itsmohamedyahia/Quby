# ui_utils.py
import re
# --- NEW IMPORTS for BiDi text processing ---
try:
    import arabic_reshaper
    from bidi.algorithm import get_display
    BIDI_SUPPORT = True
except ImportError:
    BIDI_SUPPORT = False
    print("WARNING: 'arabic_reshaper' and 'python-bidi' libraries not found.")
    print("         Arabic text may not render correctly.")
    print("         Install them with: pip install arabic_reshaper python-bidi")


def center_window(window, width=None, height=None):
    """Center window with optional size specification."""
    # If dimensions not provided, use reasonable defaults
    if width is None:
        width = 600
    if height is None:
        height = 400
    
    # Calculate center position
    screen_width = window.winfo_screenwidth()
    screen_height = window.winfo_screenheight()
    x = (screen_width // 2) - (width // 2)
    y = (screen_height // 2) - (height // 2)
    
    # Set geometry before showing
    window.geometry(f'{width}x{height}+{x}+{y}')

def _contains_rtl(text):
    """Check if a string contains any RTL characters (Hebrew, Arabic, etc.)."""
    return bool(re.search(r'[\u0590-\u05FF\u0600-\u06FF]', text))

def process_bidi_text(text):
    """
    Correctly reshapes and reorders Arabic text for display in Tkinter.
    If the necessary libraries are not installed, it returns the original text.
    """
    if not BIDI_SUPPORT or not text or not _contains_rtl(text):
        return text
    
    try:
        # Reshape the Arabic characters to their correct initial, medial, final forms
        reshaped_text = arabic_reshaper.reshape(text)
        # Apply the bidi algorithm to get the correct visual order
        bidi_text = get_display(reshaped_text)
        return bidi_text
    except Exception as e:
        print(f"Error processing bidi text: {e}")
        return text # Return original text on failure