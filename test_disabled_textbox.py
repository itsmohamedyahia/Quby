# Simple test for CustomTkinter read-only textbox with copy functionality
# Save as test_simple_readonly.py

import customtkinter as ctk
import tkinter as tk
import pyperclip
import time
import keyboard

def test_copy():
    """Test function to simulate what the capture system does"""
    print("\n=== Testing copy functionality ===")
    
    # Clear clipboard
    pyperclip.copy("")
    time.sleep(0.05)
    
    # Simulate the capture process
    keyboard.press_and_release("ctrl+c")
    time.sleep(0.1)
    
    # Check what was copied
    result = pyperclip.paste()
    print(f"Copied text: '{result}'")
    
    if result.strip():
        print("SUCCESS: Text was copied!")
        return True
    else:
        print("FAILED: No text was copied")
        return False

def handle_readonly_keypress(event):
    """Simple approach: allow copy/navigation, block text modification"""
    print(f"Key event: {event.keysym} (state: {event.state})")
    
    # Allow Ctrl+C, Ctrl+A, Ctrl+X (copy operations)
    if event.state & 0x4 and event.keysym.lower() in ('c', 'a', 'x'):
        print(f"  -> Allowing Ctrl+{event.keysym}")
        return  # Allow copy operations
    
    # Allow all navigation keys
    nav_keys = ('Left', 'Right', 'Up', 'Down', 'Home', 'End', 'Prior', 'Next', 
               'Control_L', 'Control_R', 'Shift_L', 'Shift_R', 'Alt_L', 'Alt_R')
    if event.keysym in nav_keys:
        print(f"  -> Allowing navigation/modifier: {event.keysym}")
        return  # Allow navigation and modifiers
    
    # Block everything else (typing, delete, paste, etc.)
    print(f"  -> BLOCKING text modification key: {event.keysym}")
    return "break"

def manual_copy():
    """Manual copy test using selected text"""
    try:
        selected = textbox.get("sel.first", "sel.last")
        pyperclip.copy(selected)
        status_label.configure(text=f"Manually copied: '{selected[:30]}{'...' if len(selected) > 30 else ''}'")
    except tk.TclError:
        status_label.configure(text="No text selected for manual copy")

# Create the test window
ctk.set_appearance_mode("system")
ctk.set_default_color_theme("blue")

root = ctk.CTk()
root.title("Simple CustomTkinter Read-Only Test")
root.geometry("600x500")

# Instructions
instructions = ctk.CTkLabel(
    root, 
    text="Instructions:\n1. Select some text in the textbox below\n2. Press Ctrl+C (should work)\n3. Try typing (should be blocked)\n4. Click 'Test Copy' to simulate capture hotkey",
    font=ctk.CTkFont(size=14),
    justify="left"
)
instructions.pack(pady=10)

# Create textbox with sample content
textbox = ctk.CTkTextbox(root, wrap="word", activate_scrollbars=True, font=ctk.CTkFont(size=14))
textbox.pack(fill="both", expand=True, padx=20, pady=10)

sample_text = """This is a CustomTkinter textbox with read-only behavior.
You should be able to:
- Select text with your mouse
- Copy text with Ctrl+C
- Navigate with arrow keys
- Select all with Ctrl+A

You should NOT be able to:
- Type new text
- Delete text
- Paste text

Select some of this text and try copying it!"""

# Set up the textbox
textbox.insert("1.0", sample_text)
textbox.bind("<KeyPress>", handle_readonly_keypress)

# Button frame
button_frame = ctk.CTkFrame(root, fg_color="transparent")
button_frame.pack(pady=10)

# Test button
test_button = ctk.CTkButton(button_frame, text="Test Copy (simulates hotkey)", command=test_copy, height=40)
test_button.pack(side="left", padx=5)

# Manual copy button
manual_button = ctk.CTkButton(button_frame, text="Manual Copy Selected", command=manual_copy, height=40)
manual_button.pack(side="left", padx=5)

# Status label
status_label = ctk.CTkLabel(root, text="Select text and test copy functionality", font=ctk.CTkFont(size=12))
status_label.pack(pady=(0, 10))

print("Simple read-only test window created.")
print("Try selecting text and pressing Ctrl+C")
print("Also try typing - it should be blocked")
print("Check console for key event details")

root.mainloop()