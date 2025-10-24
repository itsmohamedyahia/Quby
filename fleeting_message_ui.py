# fleeting_message_ui.py

import customtkinter as ctk
import ui_utils

def show_fleeting_message(message, master, duration_ms=1500):
    """
    Creates and displays a simple, borderless window with a message
    that automatically disappears after a set duration.
    """
    win = ctk.CTkToplevel(master)
    win.overrideredirect(True) # Removes title bar and border

    label = ctk.CTkLabel(win, text=message, font=ctk.CTkFont(size=16, weight="bold"), padx=25, pady=15)
    label.pack()

    # Center the fleeting window on the screen
    win.update_idletasks()
    width = win.winfo_reqwidth()
    height = win.winfo_reqheight()
    
    screen_width = win.winfo_screenwidth()
    screen_height = win.winfo_screenheight()
    x = (screen_width // 2) - (width // 2)
    y = (screen_height // 2) - (height // 2)
    
    win.geometry(f'{width}x{height}+{x}+{y}')
    
    win.attributes("-topmost", True)
    
    # Schedule the window to be destroyed
    win.after(duration_ms, win.destroy)