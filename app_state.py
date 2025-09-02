# app_state.py

# --- Application-wide Globals ---
# These variables are imported and modified by other modules.

# The hidden master window that drives the application's event loop
hidden_root = None

# Instances of currently open windows
dashboard_instance = None
app_instance = None
settings_window = None
browser_instance = None
tray_icon = None

# A flag for the last snippet that can be edited
last_pending_snippet = {'id': None, 'timer': None}