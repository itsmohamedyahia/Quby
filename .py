import tkinter as tk
import keyboard
import pyperclip
import time
import os
import win32gui
import win32con
import win32clipboard
import string   # <- added for punctuation stripping

# --- SETTINGS ---
SETTINGS = {
    'allow_multiple_instances': False
}

app_instance = None

class TextProcessorApp:
    def __init__(self, master, on_close_callback):
        self.root = tk.Toplevel(master)
        self.root.title("Text Processor")
        self.root.attributes('-topmost', True)
        self.on_close_callback = on_close_callback
        self.root.protocol("WM_DELETE_WINDOW", self.close_window)

        self.term_label = tk.Label(self.root, text="Term(s) (comma-separated):")
        self.term_label.pack(pady=5)
        self.term_entry = tk.Entry(self.root, width=50)
        self.term_entry.pack(pady=5, padx=10)

        self.context_label = tk.Label(self.root, text="Context:")
        self.context_label.pack(pady=5)
        self.context_text = tk.Text(self.root, height=8, width=50, wrap="word")
        self.context_text.pack(pady=5, padx=10)

        # --- New: tag to highlight hovered word ---
        self.context_text.tag_configure("hover", background="#fff3b0")  # subtle highlight
        self._last_hover_range = None

        # Bindings for hover & click behavior
        self.context_text.bind("<Motion>", self._on_motion)      # mouse move => detect word
        self.context_text.bind("<Leave>", self._on_leave)        # mouse left widget => clear hover
        self.context_text.bind("<Button-1>", self._on_click)    # click => add word to terms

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
        self.root.bind("<Escape>", lambda e: self.close_window())

    def set_captured_text(self, text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, text if text else "--- CAPTURE FAILED ---")
        self.term_entry.focus_set()

    def update_content(self, new_text):
        self.context_text.delete("1.0", tk.END)
        self.context_text.insert(tk.END, new_text if new_text else "--- CAPTURE FAILED ---")
        self.term_entry.delete(0, tk.END)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self.term_entry.focus_set()
        # clear any hover tag state after updating
        self._clear_hover_tag()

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
        mode = self.current_mode.get()
        terms_raw = self.term_entry.get().strip()
        terms = [term.strip() for term in terms_raw.split(';') if term.strip()]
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

        self.close_window()

    def close_window(self):
        self.on_close_callback()
        self.root.destroy()

    # -------------------------
    # New helper methods below
    # -------------------------
    def _get_word_at_mouse(self, event):
        """
        Return (cleaned_word, start_index, end_index) under mouse, or (None, None, None)
        """
        try:
            index = self.context_text.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return None, None, None

        # get word boundaries using Text widget's wordstart/wordend modifiers
        start = self.context_text.index(f"{index} wordstart")
        end = self.context_text.index(f"{index} wordend")
        raw = self.context_text.get(start, end)
        # strip surrounding punctuation but keep inner punctuation (e.g., "don't" stays)
        cleaned = raw.strip(string.punctuation + " \t\n\r")
        if cleaned == "":
            return None, None, None
        return cleaned, start, end

    def _on_motion(self, event):
        word, start, end = self._get_word_at_mouse(event)
        if word:
            # change cursor to hand and highlight this word
            self.context_text.config(cursor="hand2")
            # remove previous hover tag
            self._clear_hover_tag()
            # add new tag range
            self.context_text.tag_add("hover", start, end)
            self._last_hover_range = (start, end)
        else:
            self.context_text.config(cursor="")
            self._clear_hover_tag()

    def _on_leave(self, event):
        self.context_text.config(cursor="")
        self._clear_hover_tag()

    def _clear_hover_tag(self):
        if self._last_hover_range:
            try:
                self.context_text.tag_remove("hover", self._last_hover_range[0], self._last_hover_range[1])
            except tk.TclError:
                pass
            self._last_hover_range = None

    def _on_click(self, event):
        """When user clicks a word, append it to the term_entry (comma-separated)."""
        word, start, end = self._get_word_at_mouse(event)
        if not word:
            return  # clicked whitespace/punctuation
        # get current terms as a list, avoid duplicates
        existing = [t.strip() for t in self.term_entry.get().split(';') if t.strip()]
        if word not in existing:
            existing.append(word)
            self.term_entry.delete(0, tk.END)
            self.term_entry.insert(0, "; ".join(existing))
        # optionally give visual feedback: briefly flash the word's hover tag
        # (left as hover highlight since tag is already applied by _on_motion)

# --- Text Capture and Hotkey Logic ---

def get_clipboard_text():
    try:
        win32clipboard.OpenClipboard()
        data = win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT)
        win32clipboard.CloseClipboard()
        return data
    except (TypeError, win32clipboard.error):
        try:
            win32clipboard.CloseClipboard()
            win32clipboard.OpenClipboard()
            data = win32clipboard.GetClipboardData(win32clipboard.CF_TEXT)
            win32clipboard.CloseClipboard()
            return data.decode('utf-8')
        except Exception as e:
            print(f"Error reading clipboard: {e}")
            try:
                win32clipboard.CloseClipboard()
            except:
                pass
            return ""

def capture_selected_text():
    original_clipboard = get_clipboard_text()
    pyperclip.copy("") 
    time.sleep(0.05)
    keyboard.press_and_release('ctrl+c')
    time.sleep(0.1)
    selected_text = get_clipboard_text()
    pyperclip.copy(original_clipboard)
    return selected_text.strip()

def on_app_closed():
    global app_instance
    app_instance = None
    print("Window closed. Ready for next capture.")

def trigger_capture(is_manual_open=False):
    global app_instance
    if not SETTINGS['allow_multiple_instances'] and app_instance and app_instance.root.winfo_exists():
        if is_manual_open:
            app_instance.update_content(app_instance.context_text.get("1.0", tk.END))
        else:
            selected_text = capture_selected_text()
            app_instance.update_content(selected_text)
    else:
        selected_text = "" if is_manual_open else capture_selected_text()
        new_app = TextProcessorApp(hidden_root, on_app_closed)
        new_app.set_captured_text(selected_text)
        if not SETTINGS['allow_multiple_instances']:
            app_instance = new_app

# --- MAIN EXECUTION ---
if __name__ == "__main__":
    hidden_root = tk.Tk()
    hidden_root.withdraw()

    keyboard.add_hotkey('ctrl+alt+s', lambda: trigger_capture(is_manual_open=False), suppress=True)
    keyboard.add_hotkey('ctrl+alt+q', lambda: trigger_capture(is_manual_open=True), suppress=True)

    print("Hotkeys are ACTIVE. (Running in stable, single-threaded mode)")
    print(f"Allow multiple instances: {SETTINGS['allow_multiple_instances']}")
    print("- Press 'ctrl+alt+s' to capture selected text.")
    print("- Press 'ctrl+alt+q' for a blank entry.")
    print(">>> Close this terminal window to stop the script. <<<")

    hidden_root.mainloop()
