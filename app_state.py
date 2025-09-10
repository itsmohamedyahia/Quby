# app_state.py

# Global state variables for the application

# Main application root (hidden)
hidden_root = None

# UI instances
dashboard_instance = None
settings_window = None
browser_instance = None  # Added for tracking browser UI instance
app_instance = None
manual_add_instance = None # <-- ADD THIS LINE

# Tray icon
tray_icon = None

# Last pending snippet for editing
last_pending_snippet = {
    'id': None,
    'timer': None
}