# test_hotkey.py
import keyboard
import time

def my_callback():
    print("Hotkey Ctrl+Alt+X was pressed!")

print("--- Hotkey Test Script ---")
print("Press Ctrl+Alt+X to see a message.")
print("Press Ctrl+C in this terminal to exit.")

try:
    # Register the hotkey
    keyboard.add_hotkey('ctrl+alt+x', my_callback)

    # Keep the script running
    while True:
        time.sleep(1)
except Exception as e:
    print(f"An error occurred: {e}")
finally:
    print("Exiting test script.")