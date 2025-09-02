import customtkinter as ctk
from tkinter import ttk, messagebox
import tkinter as tk # <-- FIX: Import tkinter
import json
import os
import app_state
import paths
from config_manager import SETTINGS, HOTKEYS, AI_CONFIG, DEFAULT_AI_CONFIG, DEFAULT_HOTKEYS, save_settings, save_hotkeys, save_ai_config, apply_ui_theme
import app_logic

class SettingsWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Settings")
        self.win.geometry("850x650")
        if os.path.exists(paths.ICON_PATH):
            try: self.win.iconbitmap(paths.ICON_PATH)
            except Exception: pass
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.transient(master)
        self.win.grab_set()

        # --- Initialize all instance variables at the top ---
        self.edit_widget = None
        self.selected_decon_button = None # Fixes AttributeError
        self.selected_synth_button = None # Fixes AttributeError
        self.decon_prompts_data = {}
        self.synth_prompts_data = {}
        self.delays_data = {}
        
        # --- Main layout ---
        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        self.tab_view = ctk.CTkTabview(self.win)
        self.tab_view.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.tab_view.add("General")
        self.tab_view.add("Prompts")
        self.tab_view.add("Review")
        
        self.populate_general_tab(self.tab_view.tab("General"))
        self.populate_prompts_tab(self.tab_view.tab("Prompts"))
        self.populate_review_tab(self.tab_view.tab("Review"))
        
        btn_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        btn_frame.grid(row=1, column=0, pady=(5, 10), padx=10, sticky="e")
        ctk.CTkButton(btn_frame, text="Save", command=self.save).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Reset All Defaults", command=self.reset_defaults).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="Close", command=self.close, fg_color="#5A5A5A").pack(side="left", padx=5)
        
        self.update_theme_dependent_styles() # Set initial colors

    def update_theme_dependent_styles(self):
        """Updates colors for non-CTk widgets to match the current theme."""
        is_light_mode = ctk.get_appearance_mode() == "Light"
        
        # --- FIX: CTkThemeManager returns a tuple (dark_color, light_color) ---
        # We must select the correct one based on the current mode.
        listbox_bg_color = ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1 if is_light_mode else 0]
        listbox_fg_color = ctk.ThemeManager.theme["CTkLabel"]["text_color"][1 if is_light_mode else 0]
        listbox_select_bg_color = ctk.ThemeManager.theme["CTkButton"]["fg_color"][0] # This one is often a single color

        # Configure the listboxes in the Prompts tab
        if hasattr(self, 'decon_listbox'):
            self.decon_listbox.configure(
                bg=listbox_bg_color, fg=listbox_fg_color,
                selectbackground=listbox_select_bg_color, selectforeground=listbox_fg_color,
                borderwidth=0, highlightthickness=0
            )
        
        if hasattr(self, 'synth_listbox'):
            self.synth_listbox.configure(
                bg=listbox_bg_color, fg=listbox_fg_color,
                selectbackground=listbox_select_bg_color, selectforeground=listbox_fg_color,
                borderwidth=0, highlightthickness=0
            )

    def populate_general_tab(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        
        # --- UI Theme ---
        ctk.CTkLabel(tab, text="UI Theme:", anchor="w").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.theme_var = ctk.StringVar(value=SETTINGS.get("ui_theme", "dark"))
        theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
        theme_frame.grid(row=0, column=1, padx=6, sticky="ew")
        ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
        ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)

        # --- No-GUI Mode ---
        self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
        ctk.CTkCheckBox(tab, text="Enable No-GUI mode for captures", variable=self.no_gui_var).grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        
        # --- AI Model ---
        ctk.CTkLabel(tab, text="AI Model Name:", anchor="w").grid(row=2, column=0, padx=10, pady=10, sticky="w")
        self.ai_model_entry = ctk.CTkEntry(tab)
        self.ai_model_entry.grid(row=2, column=1, padx=6, sticky="ew")
        self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))
        
        # --- Stale Tags Check Section (CORRECTED LAYOUT) ---
        stale_frame = ctk.CTkFrame(tab)
        stale_frame.grid(row=3, column=0, columnspan=2, padx=10, pady=(20, 5), sticky="ew")
        stale_frame.grid_columnconfigure(1, weight=1)

        self.stale_check_var = ctk.BooleanVar(value=SETTINGS["enable_stale_tags_check"])
        # Create the checkbox with no text
        stale_checkbox = ctk.CTkCheckBox(stale_frame, text="", variable=self.stale_check_var)
        stale_checkbox.grid(row=0, column=0, padx=5, pady=10, sticky="n")
        
        # Create a separate label that supports wraplength
        stale_label = ctk.CTkLabel(stale_frame, text="Prompt to confirm tags in headless mode after a period of inactivity", 
                                   wraplength=400, justify="left")
        stale_label.grid(row=0, column=1, padx=(0, 5), pady=10, sticky="w")

        ctk.CTkLabel(stale_frame, text="Inactivity Period (hours):").grid(row=1, column=0, columnspan=1, padx=5, pady=5, sticky="w")
        self.stale_hours_entry = ctk.CTkEntry(stale_frame)
        self.stale_hours_entry.insert(0, SETTINGS["stale_tags_hours"])
        self.stale_hours_entry.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        
        # --- Hotkeys Section (row numbers updated) ---
        ctk.CTkLabel(tab, text="Hotkeys:", font=ctk.CTkFont(weight="bold")).grid(row=4, column=0, columnspan=2, padx=10, pady=(20, 5), sticky="w")
        self.hotkey_entries = {}
        hotkey_labels = {"capture": "Capture text", "manual": "Open blank editor", "toggle": "Toggle No-GUI Mode", "edit": "Edit last snippet"}
        for i, (key, label) in enumerate(hotkey_labels.items()):
            ctk.CTkLabel(tab, text=label).grid(row=5 + i, column=0, padx=10, pady=5, sticky="w")
            entry = ctk.CTkEntry(tab)
            entry.insert(0, HOTKEYS.get(key, ""))
            entry.grid(row=5 + i, column=1, padx=6, sticky="ew")
            self.hotkey_entries[key] = entry
            

    def populate_prompts_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)

        prompts_notebook = ctk.CTkTabview(tab)
        prompts_notebook.pack(fill="both", expand=True, padx=5, pady=5)
        decon_tab = prompts_notebook.add("Deconstruction Prompts")
        synth_tab = prompts_notebook.add("Synthesis Prompts")

        # --- Deconstruction Tab ---
        decon_tab.grid_columnconfigure(1, weight=3); decon_tab.grid_rowconfigure(1, weight=1)
        self.decon_prompts_data = AI_CONFIG.get("deconstruction_prompts", {}).copy()
        ctk.CTkLabel(decon_tab, text="Prompts for initial text capture:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        self.decon_listbox = tk.Listbox(decon_tab, width=30, exportselection=False)
        for key in self.decon_prompts_data.keys(): self.decon_listbox.insert("end", key)
        self.decon_listbox.grid(row=1, column=0, padx=(10,5), pady=5, sticky="ns")
        self.decon_listbox.bind("<<ListboxSelect>>", self.on_decon_prompt_select)
        self.decon_prompt_editor = ctk.CTkTextbox(decon_tab, wrap="word")
        self.decon_prompt_editor.grid(row=1, column=1, padx=(5,10), pady=5, sticky="nsew")
        self.decon_prompt_editor.bind("<KeyRelease>", self.on_decon_prompt_edit)
        
        # --- Synthesis Tab ---
        synth_tab.grid_columnconfigure(1, weight=3); synth_tab.grid_rowconfigure(1, weight=1)
        self.synth_prompts_data = AI_CONFIG.get("synthesis_prompts", {}).copy()
        ctk.CTkLabel(synth_tab, text="Prompts for merging mature cards:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        synth_list_frame = ctk.CTkFrame(synth_tab, fg_color="transparent")
        synth_list_frame.grid(row=1, column=0, padx=(10,5), pady=5, sticky="ns")
        synth_list_frame.grid_rowconfigure(0, weight=1)
        self.synth_listbox = tk.Listbox(synth_list_frame, width=30, exportselection=False)
        for key in self.synth_prompts_data.keys(): self.synth_listbox.insert("end", key)
        self.synth_listbox.grid(row=0, column=0, columnspan=2, sticky="ns")
        self.synth_listbox.bind("<<ListboxSelect>>", self.on_synth_prompt_select)
        btn_bar = ctk.CTkFrame(synth_list_frame, fg_color="transparent")
        btn_bar.grid(row=1, column=0, columnspan=2, pady=(5,0))
        ctk.CTkButton(btn_bar, text="+ Add", width=80, command=self.add_synth_rule).pack(side="left", padx=2)
        ctk.CTkButton(btn_bar, text="- Remove", width=80, command=self.remove_synth_rule).pack(side="left", padx=2)
        self.synth_prompt_editor = ctk.CTkTextbox(synth_tab, wrap="word")
        self.synth_prompt_editor.grid(row=1, column=1, padx=(5,10), pady=5, sticky="nsew")
        self.synth_prompt_editor.bind("<KeyRelease>", self.on_synth_prompt_edit)
        
        # Select first item by default
        if self.decon_listbox.size() > 0: self.decon_listbox.selection_set(0); self.decon_listbox.event_generate("<<ListboxSelect>>")
        else: self.decon_prompt_editor.configure(state="disabled")
        if self.synth_listbox.size() > 0: self.synth_listbox.selection_set(0); self.synth_listbox.event_generate("<<ListboxSelect>>")
        else: self.synth_prompt_editor.configure(state="disabled")

        def select_initial_items():
            if self.decon_listbox.size() > 0:
                self.decon_listbox.selection_set(0)
                self.decon_listbox.event_generate("<<ListboxSelect>>")
            else: self.decon_prompt_editor.configure(state="disabled")
            
            if self.synth_listbox.size() > 0:
                self.synth_listbox.selection_set(0)
                self.synth_listbox.event_generate("<<ListboxSelect>>")
        
        # Schedule the selection to run after the main UI loop is idle
        self.win.after(100, select_initial_items)

    def on_decon_prompt_select(self, event):
        selection = self.decon_listbox.curselection()
        if not selection: return
        key = self.decon_listbox.get(selection[0])
        self.decon_prompt_editor.delete("1.0", "end")
        self.decon_prompt_editor.insert("1.0", self.decon_prompts_data.get(key, ""))
        self.decon_prompt_editor.configure(state="normal")

    def on_decon_prompt_edit(self, event):
        selection = self.decon_listbox.curselection()
        if not selection: return
        key = self.decon_listbox.get(selection[0])
        self.decon_prompts_data[key] = self.decon_prompt_editor.get("1.0", "end-1c")

    def on_synth_prompt_select(self, event):
        selection = self.synth_listbox.curselection()
        if not selection: return
        key = self.synth_listbox.get(selection[0])
        self.synth_prompt_editor.delete("1.0", "end")
        self.synth_prompt_editor.insert("1.0", self.synth_prompts_data.get(key, ""))
        self.synth_prompt_editor.configure(state="normal")
    
    def on_synth_prompt_edit(self, event):
        selection = self.synth_listbox.curselection()
        if not selection: return
        key = self.synth_listbox.get(selection[0])
        self.synth_prompts_data[key] = self.synth_prompt_editor.get("1.0", "end-1c")

    def add_synth_rule(self):
        dialog = ctk.CTkInputDialog(text="Enter new rule key (e.g., words_level_3):", title="Add Synthesis Rule")
        new_key = dialog.get_input()
        if new_key:
            if new_key in self.synth_prompts_data: messagebox.showwarning("Duplicate", f"The key '{new_key}' already exists.", parent=self.win); return
            self.synth_prompts_data[new_key] = "Your new prompt here."
            self.synth_listbox.insert("end", new_key)
            self.synth_listbox.selection_clear(0, "end"); self.synth_listbox.selection_set("end")
            self.synth_listbox.event_generate("<<ListboxSelect>>")

    def remove_synth_rule(self):
        selection = self.synth_listbox.curselection()
        if not selection: return
        key_to_remove = self.synth_listbox.get(selection[0])
        if key_to_remove == "default": messagebox.showerror("Error", "Cannot remove the 'default' prompt.", parent=self.win); return
        if key_to_remove in self.synth_prompts_data:
            del self.synth_prompts_data[key_to_remove]
            self.synth_listbox.delete(selection[0])
            self.synth_prompt_editor.delete("1.0", "end")
            if self.synth_listbox.size() > 0: self.synth_listbox.selection_set(0); self.synth_listbox.event_generate("<<ListboxSelect>>")
            else: self.synth_prompt_editor.configure(state="disabled")

    def populate_review_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1); tab.grid_rowconfigure(1, weight=1)
        explanation = ("Set the initial 'cooldown' period for newly synthesized cards. When a new card is created by merging two mature cards, "
                       "it will wait this many days before appearing in your review queue for the first time.")
        ctk.CTkLabel(tab, text=explanation, justify="left", wraplength=700).grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        table_frame = ctk.CTkFrame(tab)
        table_frame.grid(row=1, column=0, padx=10, pady=5, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1); table_frame.grid_rowconfigure(0, weight=1)
        self.delays_data = AI_CONFIG.get("synthesis_review_delay_days", {}).copy()
        self.delay_tree = ttk.Treeview(table_frame, columns=("Level", "Delay"), show="headings", selectmode="browse")
        self.delay_tree.heading("Level", text="New Card Level"); self.delay_tree.heading("Delay", text="Initial Delay (Days)")
        self.delay_tree.column("Level", width=150, stretch=False, anchor="center"); self.delay_tree.column("Delay", anchor="center")
        self.delay_tree.grid(row=0, column=0, sticky="nsew")
        self.rebuild_delay_tree()
        self.delay_tree.bind("<Double-1>", self.on_delay_tree_double_click)
        btn_bar = ctk.CTkFrame(tab)
        btn_bar.grid(row=2, column=0, padx=10, pady=10, sticky="e")
        ctk.CTkButton(btn_bar, text="Add New Rule", command=self.add_delay_rule).pack(side="left", padx=5)
        ctk.CTkButton(btn_bar, text="Remove Selected", command=self.remove_delay_rule).pack(side="left", padx=5)

    def rebuild_delay_tree(self):
        if self.edit_widget: self.edit_widget.destroy(); self.edit_widget = None
        for item in self.delay_tree.get_children(): self.delay_tree.delete(item)
        sorted_keys = sorted(self.delays_data.keys(), key=lambda x: (x != 'default', int(x) if x.isdigit() else float('inf')))
        for key in sorted_keys: self.delay_tree.insert("", "end", iid=key, values=(key, self.delays_data[key]))
    
    def on_delay_tree_double_click(self, event):
        if self.edit_widget: self.edit_widget.destroy(); self.edit_widget = None
        
        region = self.delay_tree.identify_region(event.x, event.y)
        if region != "cell": return

        item_id = self.delay_tree.focus()
        column_id = self.delay_tree.identify_column(event.x)
        
        # --- BUG FIX: Check for empty bbox return value ---
        bbox = self.delay_tree.bbox(item_id, column_id)
        if not bbox:
            return # Widget is not ready, ignore this click
        x, y, width, height = bbox
        # --- END BUG FIX ---
        
        value = self.delay_tree.item(item_id, "values")[int(column_id.replace('#', '')) - 1]

        self.edit_widget = ctk.CTkEntry(self.delay_tree, width=width, height=height)
        self.edit_widget.place(x=x, y=y)
        self.edit_widget.insert(0, value)
        self.edit_widget.select_range(0, 'end')
        self.edit_widget.focus_set()

        def save_edit(event=None):
            if not self.edit_widget: return
            new_value = self.edit_widget.get().strip()
            key_to_update = item_id
            
            if column_id == "#1":
                if new_value and new_value != key_to_update:
                    if new_value in self.delays_data:
                        messagebox.showwarning("Error", f"Level '{new_value}' already exists.", parent=self.win)
                    else:
                        self.delays_data[new_value] = self.delays_data.pop(key_to_update)
            elif column_id == "#2":
                if new_value.isdigit():
                    self.delays_data[key_to_update] = new_value
                else:
                    messagebox.showwarning("Error", "Delay must be a whole number.", parent=self.win)
            self.rebuild_delay_tree()

        def on_escape(event=None):
            self.rebuild_delay_tree()

        self.edit_widget.bind("<Return>", save_edit)
        self.edit_widget.bind("<FocusOut>", save_edit)
        self.edit_widget.bind("<Escape>", on_escape)

    def add_delay_rule(self):
        max_level = 0
        for key in self.delays_data.keys():
            if key.isdigit() and int(key) > max_level: max_level = int(key)
        new_level = str(max_level + 1)
        if new_level in self.delays_data: messagebox.showwarning("Info", f"Level {new_level} already exists.", parent=self.win); return
        self.delays_data[new_level] = "0"
        self.rebuild_delay_tree()

    def remove_delay_rule(self):
        selected_item_id = self.delay_tree.focus()
        if not selected_item_id: messagebox.showwarning("Selection Error", "Please select a rule to remove.", parent=self.win); return
        if selected_item_id == "default": messagebox.showerror("Error", "Cannot remove the 'default' delay rule.", parent=self.win); return
        if selected_item_id in self.delays_data:
            del self.delays_data[selected_item_id]
            self.rebuild_delay_tree()

    def save(self):
        # General Tab
        SETTINGS["ui_theme"] = self.theme_var.get()
        SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get()
        SETTINGS["enable_stale_tags_check"] = self.stale_check_var.get()
        try:
            float(self.stale_hours_entry.get())
            SETTINGS["stale_tags_hours"] = self.stale_hours_entry.get()
        except ValueError:
            messagebox.showwarning("Input Error", "Inactivity period must be a number (e.g., 2.5).", parent=self.win)
            return
        save_settings()
        apply_ui_theme()

        for key, entry in self.hotkey_entries.items(): HOTKEYS[key] = entry.get()
        save_hotkeys()
        app_logic.register_hotkeys()

        AI_CONFIG["model_name"] = self.ai_model_entry.get()
        AI_CONFIG["deconstruction_prompts"] = self.decon_prompts_data
        AI_CONFIG["synthesis_prompts"] = self.synth_prompts_data
        AI_CONFIG["synthesis_review_delay_days"] = self.delays_data
        save_ai_config()
        
        # --- CHANGE: Show a confirmation message instead of closing ---
        messagebox.showinfo("Success", "All settings have been saved.", parent=self.win)

    def reset_defaults(self):
        confirmed = messagebox.askyesno("Confirm Reset", 
            "Are you sure you want to reset ALL settings, including prompts and hotkeys, to their original defaults?",
            parent=self.win)
        if not confirmed: return

        global SETTINGS, HOTKEYS, AI_CONFIG
        SETTINGS = { "allow_multiple_instances": False, "no_gui_in_learned_mode": True, "ui_theme": "dark" }
        HOTKEYS = DEFAULT_HOTKEYS.copy()
        AI_CONFIG = json.loads(json.dumps(DEFAULT_AI_CONFIG)) 

        self.populate_general_tab(self.tab_view.tab("General"))
        self.populate_prompts_tab(self.tab_view.tab("Prompts"))
        self.populate_review_tab(self.tab_view.tab("Review"))
        print("Settings have been reset to defaults in the UI. Click 'Save & Close' to apply.")

    def close(self):
        if self.edit_widget: self.edit_widget.destroy()
        app_state.settings_window = None
        self.win.destroy()

def open_settings_window(master):
    if not (app_state.settings_window and app_state.settings_window.win.winfo_exists()):
        app_state.settings_window = SettingsWindow(master)
    else:
        app_state.settings_window.win.lift()