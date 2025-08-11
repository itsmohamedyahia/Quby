import tkinter as tk
import keyboard
import pyperclip
import time
import os
import win32gui
import win32con
import win32clipboard

# --- SETTINGS ---
# This dictionary controls the application's behavior.
# allow_multiple_instances:
#   False = (Default) Reuse the same window if it's already open.
#   True  = Create a new, separate window each time the hotkey is pressed.
SETTINGS = {
    'allow_multiple_instances': False
}

# This global variable will hold the single instance of our app window
app_instance = None

class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        # The window is a Toplevel, which is the correct type for secondary windows.
        self.root = tk.Toplevel(master)
        self.root.title("Text Processor")
        self.root.attributes('-topmost', True)
        
        # This callback function will tell the main script when this window is closed.
        self.on_close_callback = on_close_callback
        # We now intercept the window's close button ("X") to run our cleanup function.
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)

        self.term_label = tk.Label(self.root, text="Term(s) (comma-separated):")
        self.term_label.pack(pady=5)
        self.term_entry = tk.Entry(self.root, width=50)
        self.term_entry.pack(pady=5, padx=10)
        
        self.context_label = tk.Label(self.root, text="Context:")
        self.context_label.pack(pady=5)
        self.context_text = tk.Text(self.root, height=8, width=50, wrap="word")
        self.context_text.pack(pady=5, padx=10)

        self.modes = ["words", "questions"]
        self.current_mode_index = 0
        self.current_mode = tk.StringVar(value=self.modes[self.current_mode_index])
        self.mode_label = tk.Label(self.root, font=("Arial", 10, "bold"))
        self.mode_label.pack(pady=5)
        self.update_mode_label()

        self.append_button = tk.Button(self.root, text="Append", command=self.append_data)
        self.append_button.pack(pady=10)

        self.root.bind("<Prior>", self.switch_mode)
        self.root.bind("<Next>", self.switch_mode)
        self.root.bind("<Return>", self.append_data)
        # We now use our custom close function for the Escape key as well.
        self.root.bind("<Escape>", lambda e: self.close_window())

    def set_captured_text(self, text):
        """Sets the initial text when the window is first created."""
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, text if text else "--- CAPTURE FAILED ---")
        self.term_entry.focus_set()

    def update_content(self, new_text):
        """Updates the content of an already-existing window."""
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, new_text if new_text else "--- CAPTURE FAILED ---")
        # Clear the old terms and bring the window to the front.
        self.term_entry.delete(0, tk.END)
        self.root.deiconify() # Un-hides the window if it was minimized.
        self.root.lift() # Brings the window to the top.
        self.root.focus_force() # Grabs focus.
        self.term_entry.focus_set()

    def switch_mode(self, event=None):
        if event.keysym == 'Prior':
            self.current_mode_index = (self.current_mode_index - 1) % len(self.modes)
        else:
            self.current_mode_index = (self.current_mode_index + 1) % len(self.modes)
        self.current_mode.set(self.modes[self.current_mode_index])
        self.update_mode_label()

    def update_mode_label(self):
        self.mode_label.config(text=f"Mode: {self.current_mode.get().capitalize()}")

    def append_data(self, event=None):
        # ... file writing logic is the same ...
        mode = self.current_mode.get()
        terms_raw = self.term_entry.get().strip()
        terms = [term.strip() for term in terms_raw.split(',') if term.strip()]
        context = self.context_text.get("1.0", tk.END).strip()
        if "--- CAPTURE FAILED ---" in context:
            self.close_window()
            return
        base_path = os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Classified", "backlog_for_ai")
        os.makedirs(base_path, exist_ok=True)
        file_path = os.path.join(base_path, f"{mode}.txt")
        try:
            with open(file_path, "a", encoding="utf-8") as f:
                if mode == "words":
                    processed_context = context
                    if terms:
                        for term in terms:
                            processed_context = processed_context.replace(term, f"**{term}**")
                    f.write(f"- [ ] {processed_context}\n")
                elif mode == "questions":
                    if terms:
                        term_string = ", ".join([f"<{t}>" for t in terms])
                        question = f"what does {term_string} mean in this context: {context}"
                        f.write(f"- [ ] {question}\n")
                    else:
                        f.write(f"- [ ] {context}\n")
        except Exception as e:
            print(f"Error writing to file: {e}")
        
        # After appending, close the window properly.
        self.close_window()

    def close_window(self):
        """Handles all window-closing events."""
        # This tells the main script that this instance is gone.
        self.on_close_callback()
        # This destroys the Tkinter window.
        self.root.destroy()

# --- Text Capture and Hotkey Logic ---

def get_clipboard_text():
    """Gets text from clipboard using win32clipboard for reliability."""
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except (TypeError, win32clipboard.error):
        try: # Fallback for non-unicode text
            win32clipboard.CloseClipboard() # Ensure it's closed before retrying
            win32clipboard.OpenClipboard()
            data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT)
            win32clipboard.CloseClipboard()
            return data.decode('utf-8')
        except Exception as e:
            print(f"Error reading clipboard: {e}")
            # Ensure clipboard is closed in case of error
            try:
                win32clipboard.CloseClipboard()
            except:
                pass
            return ""

def capture_selected_text():
    """The robust text capture function."""
    original_clipboard = get_clipboard_text()
    pyperclip.copy("") # Use pyperclip to clear, it's simple
    time.sleep(0.05)
    
    # Send Ctrl+C to the active window
    keyboard.press_and_release('ctrl+c')
    time.sleep(0.1)
    
    selected_text = get_clipboard_text()
    
    # Restore clipboard immediately
    pyperclip.copy(original_clipboard)
    
    return selected_text.strip()

def on_app_closed():
    """Callback function to reset the global instance tracker."""
    global app_instance
    app_instance = None
    print("Window closed. Ready for next capture.")

def trigger_capture(is_manual_open=False):
    """The main function called by the hotkey."""
    global app_instance

    # If the window exists and we are in singleton mode, just update it.
    if not SETTINGS['allow_multiple_instances'] and app_instance and app_instance.root.winfo_exists():
        if is_manual_open: # If triggered manually, just bring to front
             app_instance.update_content(app_instance.context_text.get("1.0", tk.END))
        else:
            selected_text = capture_selected_text()
            app_instance.update_content(selected_text)
    else:
        # Otherwise, create a new window.
        selected_text = "" if is_manual_open else capture_selected_text()
        
        # This creates the new window instance
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text(selected_text)

        # In singleton mode, we track this new instance.
        if not SETTINGS['allow_multiple_instances']:
            app_instance = new_app

# --- MAIN EXECUTION ---
if __name__ == "__main__":
    # Create a hidden root window. The app will run until this is closed.
    # This window is the parent of our pop-ups and holds the main event loop.
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    # Set up hotkeys. The `suppress=True` argument can help prevent the hotkey
    # from triggering other actions in the underlying application.
    keyboard.add_hotkey('ctrl+alt+s', lambda: trigger_capture(is_manual_open=False), suppress=True)
    keyboard.add_hotkey('ctrl+alt+q', lambda: trigger_capture(is_manual_open=True), suppress=True)

    print("Hotkeys are ACTIVE. (Running in stable, single-threaded mode)")
    print(f"Allow multiple instances: {SETTINGS['allow_multiple_instances']}")
    print("- Press 'ctrl+alt+s' to capture selected text.")
    print("- Press 'ctrl+alt+q' for a blank entry.")
    print(">>> Close this terminal window to stop the script. <<<")

    # This starts the Tkinter event loop. It will listen for events and
    # keep the program running without needing `keyboard.wait()`.
    hidden_root.mainloop()