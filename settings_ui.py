# settings_ui.py

import customtkinter as ctk
from tkinter import ttk, messagebox
import tkinter as tk
import json
import os
import copy

import app_state
import paths
# IMPORTANT: Import the master default config to compare against
from config_manager import SETTINGS, HOTKEYS, AI_CONFIG, DEFAULT_SETTINGS, DEFAULT_HOTKEYS, DEFAULT_AI_CONFIG, save_settings, save_hotkeys, save_ai_config, apply_ui_theme
import app_logic
import ui_utils

class SettingsWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Settings")
        ui_utils.center_window(self.win, 850, 650)

        if os.path.exists(paths.ICON_PATH):
            try: self.win.iconbitmap(paths.ICON_PATH)
            except Exception: pass
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.transient(master)
        self.win.grab_set()

        # --- Initialize all instance variables at the top ---
        self.edit_widget = None
        self.selected_decon_button = None
        self.selected_synth_button = None
        self.decon_prompts_data = {}
        self.synth_prompts_data = {}
        self.free_prompts_data = {} # <-- ADD THIS        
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
        
        listbox_bg_color = ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1 if is_light_mode else 0]
        listbox_fg_color = ctk.ThemeManager.theme["CTkLabel"]["text_color"][1 if is_light_mode else 0]
        listbox_select_bg_color = ctk.ThemeManager.theme["CTkButton"]["fg_color"][0]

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
        if hasattr(self, 'free_listbox'):
            self.free_listbox.configure(
                bg=listbox_bg_color, fg=listbox_fg_color,
                selectbackground=listbox_select_bg_color, selectforeground=listbox_fg_color,
                borderwidth=0, highlightthickness=0
            )
            
    def populate_general_tab(self, tab):
        tab.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(tab, text="UI Theme:", anchor="w").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.theme_var = ctk.StringVar(value=SETTINGS.get("ui_theme", "dark"))
        theme_frame = ctk.CTkFrame(tab, fg_color="transparent")
        theme_frame.grid(row=0, column=1, padx=6, sticky="ew")
        ctk.CTkRadioButton(theme_frame, text="Dark", variable=self.theme_var, value="dark").pack(side="left", padx=5)
        ctk.CTkRadioButton(theme_frame, text="Light", variable=self.theme_var, value="light").pack(side="left", padx=5)

        self.no_gui_var = ctk.BooleanVar(value=SETTINGS["no_gui_in_learned_mode"])
        ctk.CTkCheckBox(tab, text="Enable No-GUI mode for captures", variable=self.no_gui_var).grid(row=1, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        
        # --- NEW WIDGET ---
        self.disable_thinking_var = ctk.BooleanVar(value=SETTINGS.get("disable_ai_thinking", False))
        ctk.CTkCheckBox(tab, text="Disable AI 'thinking' animation (may speed up simple queries)", variable=self.disable_thinking_var).grid(row=2, column=0, columnspan=2, padx=10, pady=10, sticky="w")

        # --- NEW: Close Viewer Hotkey ---
        ctk.CTkLabel(tab, text="Close Viewer Hotkey:", anchor="w").grid(row=3, column=0, padx=10, pady=10, sticky="w")
        self.close_viewer_hotkey_var = ctk.StringVar(value=SETTINGS.get("close_viewer_hotkey", "ctrl_escape"))
        hotkey_frame = ctk.CTkFrame(tab, fg_color="transparent")
        hotkey_frame.grid(row=3, column=1, padx=6, sticky="ew")
        ctk.CTkRadioButton(hotkey_frame, text="Escape", variable=self.close_viewer_hotkey_var, value="escape").pack(side="left", padx=5)
        ctk.CTkRadioButton(hotkey_frame, text="Ctrl + Escape", variable=self.close_viewer_hotkey_var, value="ctrl_escape").pack(side="left", padx=5)
        
        # --- Adjust row numbers for subsequent widgets ---
        ctk.CTkLabel(tab, text="AI Model Name:", anchor="w").grid(row=3, column=0, padx=10, pady=10, sticky="w")
        self.ai_model_entry = ctk.CTkEntry(tab)
        self.ai_model_entry.grid(row=3, column=1, padx=6, sticky="ew")
        self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))
        
        stale_frame = ctk.CTkFrame(tab)
        stale_frame.grid(row=4, column=0, columnspan=2, padx=10, pady=(20, 5), sticky="ew")
        stale_frame.grid_columnconfigure(1, weight=1)
        self.stale_check_var = ctk.BooleanVar(value=SETTINGS["enable_stale_tags_check"])
        stale_checkbox = ctk.CTkCheckBox(stale_frame, text="", variable=self.stale_check_var)
        stale_checkbox.grid(row=0, column=0, padx=5, pady=10, sticky="n")
        stale_label = ctk.CTkLabel(stale_frame, text="Prompt to confirm tags in headless mode after a period of inactivity", wraplength=400, justify="left")
        stale_label.grid(row=0, column=1, padx=(0, 5), pady=10, sticky="w")
        ctk.CTkLabel(stale_frame, text="Inactivity Period (hours):").grid(row=1, column=0, columnspan=1, padx=5, pady=5, sticky="w")
        self.stale_hours_entry = ctk.CTkEntry(stale_frame)
        self.stale_hours_entry.insert(0, SETTINGS["stale_tags_hours"])
        self.stale_hours_entry.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        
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
        free_tab = prompts_notebook.add("Free Mode") # <-- ADD THIS


        # --- Deconstruction ---
        decon_tab.grid_columnconfigure(1, weight=3); decon_tab.grid_rowconfigure(1, weight=1)
        self.decon_prompts_data = AI_CONFIG.get("deconstruction_prompts", {}).copy()
        ctk.CTkLabel(decon_tab, text="Prompts for initial text capture:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        
        # Frame to hold the listbox and its reset button
        decon_list_frame = ctk.CTkFrame(decon_tab, fg_color="transparent")
        decon_list_frame.grid(row=1, column=0, padx=(10,5), pady=5, sticky="ns")
        decon_list_frame.grid_rowconfigure(0, weight=1) # Make listbox expand
        
        self.decon_listbox = tk.Listbox(decon_list_frame, width=30, exportselection=False)
        for key in self.decon_prompts_data.keys(): self.decon_listbox.insert("end", key)
        self.decon_listbox.grid(row=0, column=0, sticky="ns")
        self.decon_listbox.bind("<<ListboxSelect>>", self.on_decon_prompt_select)

        # NEW: Button to reset the selected prompt to its default value
        ctk.CTkButton(decon_list_frame, text="Reset Selected Prompt", command=self.reset_selected_decon_prompt).grid(row=1, column=0, pady=(5,0))

        self.decon_prompt_editor = ctk.CTkTextbox(decon_tab, wrap="word")
        self.decon_prompt_editor.grid(row=1, column=1, padx=(5,10), pady=5, sticky="nsew")
        self.decon_prompt_editor.bind("<KeyRelease>", self.on_decon_prompt_edit)
        
        # --- Synthesis ---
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
        # NEW: Button to reset the selected synthesis prompt
        ctk.CTkButton(btn_bar, text="Reset Selected", width=120, command=self.reset_selected_synth_prompt).pack(side="left", padx=2)

        self.synth_prompt_editor = ctk.CTkTextbox(synth_tab, wrap="word")
        self.synth_prompt_editor.grid(row=1, column=1, padx=(5,10), pady=5, sticky="nsew")
        self.synth_prompt_editor.bind("<KeyRelease>", self.on_synth_prompt_edit)

        # --- NEW: Free Mode ---
        free_tab.grid_columnconfigure(1, weight=3); free_tab.grid_rowconfigure(1, weight=1)
        self.free_prompts_data = AI_CONFIG.get("free_mode_prompts", {}).copy()
        ctk.CTkLabel(free_tab, text="Prompts for Free Mode actions:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, columnspan=2, padx=10, pady=10, sticky="w")
        
        free_list_frame = ctk.CTkFrame(free_tab, fg_color="transparent")
        free_list_frame.grid(row=1, column=0, padx=(10,5), pady=5, sticky="ns")
        free_list_frame.grid_rowconfigure(0, weight=1)
        
        self.free_listbox = tk.Listbox(free_list_frame, width=30, exportselection=False)
        for key in self.free_prompts_data.keys(): self.free_listbox.insert("end", key)
        self.free_listbox.grid(row=0, column=0, sticky="ns")
        self.free_listbox.bind("<<ListboxSelect>>", self.on_free_prompt_select)

        ctk.CTkButton(free_list_frame, text="Reset Selected Prompt", command=self.reset_selected_free_prompt).grid(row=1, column=0, pady=(5,0))

        self.free_prompt_editor = ctk.CTkTextbox(free_tab, wrap="word")
        self.free_prompt_editor.grid(row=1, column=1, padx=(5,10), pady=5, sticky="nsew")
        self.free_prompt_editor.bind("<KeyRelease>", self.on_free_prompt_edit)
        
        def select_initial_items():
            if self.decon_listbox.size() > 0: self.decon_listbox.selection_set(0); self.decon_listbox.event_generate("<<ListboxSelect>>")
            else: self.decon_prompt_editor.configure(state="disabled")
            if self.synth_listbox.size() > 0: self.synth_listbox.selection_set(0); self.synth_listbox.event_generate("<<ListboxSelect>>")
            else: self.synth_prompt_editor.configure(state="disabled")
            # --- ADD THIS ---
            if self.free_listbox.size() > 0: self.free_listbox.selection_set(0); self.free_listbox.event_generate("<<ListboxSelect>>")
            else: self.free_prompt_editor.configure(state="disabled")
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

    def on_free_prompt_select(self, event):
        selection = self.free_listbox.curselection()
        if not selection: return
        key = self.free_listbox.get(selection[0])
        self.free_prompt_editor.delete("1.0", "end")
        self.free_prompt_editor.insert("1.0", self.free_prompts_data.get(key, ""))
        self.free_prompt_editor.configure(state="normal")

    def on_free_prompt_edit(self, event):
        selection = self.free_listbox.curselection()
        if not selection: return
        key = self.free_listbox.get(selection[0])
        self.free_prompts_data[key] = self.free_prompt_editor.get("1.0", "end-1c")
        
    def populate_review_tab(self, tab):
        tab.grid_columnconfigure(0, weight=1); tab.grid_rowconfigure(3, weight=1)
        sort_frame = ctk.CTkFrame(tab)
        sort_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        sort_frame.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(sort_frame, text="Review Sorting Priority:", font=ctk.CTkFont(weight="bold")).grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.sort_order_var = ctk.StringVar(value=SETTINGS.get("review_sort_order", "Due First"))
        sort_options = ctk.CTkSegmentedButton(sort_frame, values=["Due First", "Due Last", "Group by Tags"], variable=self.sort_order_var)
        sort_options.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        explanation = ("Set the initial 'cooldown' period for newly synthesized cards. When a new card is created by merging two mature cards, it will wait this many days before appearing in your review queue for the first time.")
        ctk.CTkLabel(tab, text=explanation, justify="left", wraplength=700).grid(row=1, column=0, padx=10, pady=(10, 0), sticky="ew")
        ctk.CTkLabel(tab, text="Synthesis Review Delays", font=ctk.CTkFont(weight="bold")).grid(row=2, column=0, padx=10, pady=(10, 5), sticky="w")
        table_frame = ctk.CTkFrame(tab)
        table_frame.grid(row=3, column=0, padx=10, pady=5, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1); table_frame.grid_rowconfigure(0, weight=1)
        self.delays_data = AI_CONFIG.get("synthesis_review_delay_days", {}).copy()
        self.delay_tree = ttk.Treeview(table_frame, columns=("Level", "Delay"), show="headings", selectmode="browse")
        self.delay_tree.heading("Level", text="New Card Level"); self.delay_tree.heading("Delay", text="Initial Delay (Days)")
        self.delay_tree.column("Level", width=150, stretch=False, anchor="center"); self.delay_tree.column("Delay", anchor="center")
        self.delay_tree.grid(row=0, column=0, sticky="nsew")
        self.rebuild_delay_tree()
        self.delay_tree.bind("<Double-1>", self.on_delay_tree_double_click)
        btn_bar = ctk.CTkFrame(tab)
        btn_bar.grid(row=4, column=0, padx=10, pady=10, sticky="e")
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
        bbox = self.delay_tree.bbox(item_id, column_id)
        if not bbox: return
        x, y, width, height = bbox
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
                    if new_value in self.delays_data: messagebox.showwarning("Error", f"Level '{new_value}' already exists.", parent=self.win)
                    else: self.delays_data[new_value] = self.delays_data.pop(key_to_update)
            elif column_id == "#2":
                if new_value.isdigit(): self.delays_data[key_to_update] = new_value
                else: messagebox.showwarning("Error", "Delay must be a whole number.", parent=self.win)
            self.rebuild_delay_tree()
        def on_escape(event=None): self.rebuild_delay_tree()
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
        # --- NEW: Validation Step for Prompts ---
        all_prompts = {
            **self.decon_prompts_data,
            **self.synth_prompts_data,
            **self.free_prompts_data # <-- ADD THIS

        }
        for key, prompt in all_prompts.items():
            if not prompt or not prompt.strip():
                messagebox.showwarning(
                    "Input Error",
                    f"The prompt for '{key}' cannot be empty. Please provide content or reset it to its default value.",
                    parent=self.win
                )
                return # Stop the save operation

        # --- Original Save Logic (now runs only if validation passes) ---
        SETTINGS["ui_theme"] = self.theme_var.get()
        SETTINGS["no_gui_in_learned_mode"] = self.no_gui_var.get()
        SETTINGS["disable_ai_thinking"] = self.disable_thinking_var.get()
        SETTINGS["close_viewer_hotkey"] = self.close_viewer_hotkey_var.get() # <-- ADD THIS LINE
        SETTINGS["enable_stale_tags_check"] = self.stale_check_var.get()
        try:
            float(self.stale_hours_entry.get())
            SETTINGS["stale_tags_hours"] = self.stale_hours_entry.get()
        except ValueError:
            messagebox.showwarning("Input Error", "Inactivity period must be a number (e.g., 2.5).", parent=self.win)
            return
        SETTINGS["review_sort_order"] = self.sort_order_var.get()
        save_settings(); apply_ui_theme()

        for key, entry in self.hotkey_entries.items(): HOTKEYS[key] = entry.get()
        save_hotkeys(); app_logic.register_hotkeys()

        AI_CONFIG["model_name"] = self.ai_model_entry.get()
        AI_CONFIG["deconstruction_prompts"] = self.decon_prompts_data
        AI_CONFIG["synthesis_prompts"] = self.synth_prompts_data
        AI_CONFIG["free_mode_prompts"] = self.free_prompts_data # <-- ADD THIS
        AI_CONFIG["synthesis_review_delay_days"] = self.delays_data
        save_ai_config()

        messagebox.showinfo("Success", "All settings have been saved.", parent=self.win)
        
    def reset_selected_decon_prompt(self):
        selection = self.decon_listbox.curselection()
        if not selection: return
        key = self.decon_listbox.get(selection[0])
        default_prompt = DEFAULT_AI_CONFIG["deconstruction_prompts"].get(key)
        if default_prompt is None:
            messagebox.showinfo("Info", "This is a custom prompt with no default value.", parent=self.win)
            return
        self.decon_prompts_data[key] = default_prompt
        self.decon_prompt_editor.delete("1.0", "end")
        self.decon_prompt_editor.insert("1.0", default_prompt)
        messagebox.showinfo("Success", f"Prompt '{key}' has been reset to its default.", parent=self.win)

    def reset_selected_synth_prompt(self):
        selection = self.synth_listbox.curselection()
        if not selection: return
        key = self.synth_listbox.get(selection[0])
        default_prompt = DEFAULT_AI_CONFIG["synthesis_prompts"].get(key)
        if default_prompt is None:
            messagebox.showinfo("Info", "This is a custom prompt with no default value.", parent=self.win)
            return
        self.synth_prompts_data[key] = default_prompt
        self.synth_prompt_editor.delete("1.0", "end")
        self.synth_prompt_editor.insert("1.0", default_prompt)
        messagebox.showinfo("Success", f"Prompt '{key}' has been reset to its default.", parent=self.win)

    def reset_selected_free_prompt(self):
        selection = self.free_listbox.curselection()
        if not selection: return
        key = self.free_listbox.get(selection[0])
        default_prompt = DEFAULT_AI_CONFIG["free_mode_prompts"].get(key)
        if default_prompt is None:
            messagebox.showinfo("Info", "This prompt has no default value.", parent=self.win)
            return
        self.free_prompts_data[key] = default_prompt
        self.free_prompt_editor.delete("1.0", "end")
        self.free_prompt_editor.insert("1.0", default_prompt)
        messagebox.showinfo("Success", f"Prompt '{key}' has been reset to its default.", parent=self.win)
        
    def refresh_ui_from_config(self):
        """Reloads all values in the settings UI from the global config variables."""
        self.theme_var.set(SETTINGS.get("ui_theme", "dark"))
        self.no_gui_var.set(SETTINGS["no_gui_in_learned_mode"])
        self.disable_thinking_var.set(SETTINGS.get("disable_ai_thinking", False))
        self.close_viewer_hotkey_var.set(SETTINGS.get("close_viewer_hotkey", "ctrl_escape")) # <-- ADD THIS LINE
        
        self.ai_model_entry.delete(0, "end"); self.ai_model_entry.insert(0, AI_CONFIG.get("model_name", ""))
        self.stale_check_var.set(SETTINGS["enable_stale_tags_check"])
        self.stale_hours_entry.delete(0, "end"); self.stale_hours_entry.insert(0, SETTINGS["stale_tags_hours"])
        for key, entry in self.hotkey_entries.items():
            entry.delete(0, "end"); entry.insert(0, HOTKEYS.get(key, ""))
        
        self.decon_prompts_data = AI_CONFIG.get("deconstruction_prompts", {}).copy()
        self.synth_prompts_data = AI_CONFIG.get("synthesis_prompts", {}).copy()
        self.free_prompts_data = AI_CONFIG.get("free_mode_prompts", {}).copy() # <-- ADD THIS
        self.decon_listbox.delete(0, "end")
        self.synth_listbox.delete(0, "end")
        self.free_listbox.delete(0, "end") # <-- ADD THIS
        for key in sorted(self.decon_prompts_data.keys()): self.decon_listbox.insert("end", key)
        for key in sorted(self.synth_prompts_data.keys()): self.synth_listbox.insert("end", key)
        for key in sorted(self.free_prompts_data.keys()): self.free_listbox.insert("end", key) # <-- ADD THIS
        
        if self.decon_listbox.size() > 0: self.decon_listbox.selection_set(0); self.decon_listbox.event_generate("<<ListboxSelect>>")
        if self.synth_listbox.size() > 0: self.synth_listbox.selection_set(0); self.synth_listbox.event_generate("<<ListboxSelect>>")
        if self.free_listbox.size() > 0: self.free_listbox.selection_set(0); self.free_listbox.event_generate("<<ListboxSelect>>") # <-- ADD THIS

        self.sort_order_var.set(SETTINGS.get("review_sort_order", "Due First"))
        self.delays_data = AI_CONFIG.get("synthesis_review_delay_days", {}).copy()
        self.rebuild_delay_tree()

    def reset_defaults(self):
        """Resets config in memory and refreshes the UI to show the changes."""
        confirmed = messagebox.askyesno("Confirm Reset", 
            "Are you sure you want to reset ALL settings to their original defaults?\n(This will not be saved until you press 'Save'.)",
            parent=self.win)
        if not confirmed: return

        global SETTINGS, HOTKEYS, AI_CONFIG
        SETTINGS.clear(); SETTINGS.update(DEFAULT_SETTINGS)
        HOTKEYS.clear(); HOTKEYS.update(DEFAULT_HOTKEYS)
        AI_CONFIG.clear(); AI_CONFIG.update(copy.deepcopy(DEFAULT_AI_CONFIG))
        
        print("In-memory settings have been reset to defaults.")
        self.refresh_ui_from_config()
        messagebox.showinfo("Reset", "All settings have been reset. Press 'Save' to make the changes permanent.", parent=self.win)

    def close(self):
        if self.edit_widget: self.edit_widget.destroy()
        app_state.settings_window = None
        self.win.destroy()

        # Check if all windows are closed and minimize to tray if so
        self.check_and_minimize_to_tray()

    def check_and_minimize_to_tray(self):
        """Check if all windows are closed and minimize to tray if so."""
        # Check if any windows are still open
        windows_open = False

        # Check dashboard
        if app_state.dashboard_instance and app_state.dashboard_instance.root.winfo_exists():
            windows_open = True

        # Check settings window
        if app_state.settings_window and app_state.settings_window.win.winfo_exists():
            windows_open = True

        # Check browser window
        if app_state.browser_instance and app_state.browser_instance.win.winfo_exists():
            windows_open = True

        # Check app instance (capture window)
        if app_state.app_instance and hasattr(app_state.app_instance, 'win') and app_state.app_instance.win.winfo_exists():
            windows_open = True

        # If no windows are open, the app will remain running in the system tray
        # The tray icon is already created and running
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")

def open_settings_window(master):
    if not (app_state.settings_window and app_state.settings_window.win.winfo_exists()):
        app_state.settings_window = SettingsWindow(master)
    else:
        app_state.settings_window.win.lift()
