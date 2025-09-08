# ui_utils.py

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