# browser_ui.py

import customtkinter as ctk
from tkinter import ttk
import database
import datetime
from tkinter import messagebox
import card_viewer_ui
import paths
import ui_utils
import app_state

class Browser_UI:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title(f"{paths.APP_NAME} - Knowledge Browser")
        ui_utils.center_window(self.win, 1000, 600)

        # Bring window to focus when opened
        self.win.lift()
        self.win.focus_force()
        self.win.attributes("-topmost", True)
        self.win.after(100, lambda: self.win.attributes("-topmost", False))

        # Handle window close event
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self._sort_reverse = False 

        # --- Main Frame ---
        main_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_rowconfigure(1, weight=1)

        # --- TreeView Table Styling ---
        style = ttk.Style()
        style.theme_use("default") 
        
        fg_color, text_color = ("#DbDbDb", "black") if ctk.get_appearance_mode() == "Light" else ("#2B2B2B", "white")
        style.configure("Treeview", background=fg_color, foreground=text_color, fieldbackground=fg_color, borderwidth=0, rowheight=25)
        style.map('Treeview', background=[('selected', ctk.ThemeManager.theme["CTkButton"]["fg_color"][1])])
        style.configure("Treeview.Heading", background=ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1], foreground="white", relief="flat", font=('calibri', 10, 'bold'))
        style.map("Treeview.Heading", background=[('active', ctk.ThemeManager.theme["CTkButton"]["hover_color"][1])])

        # --- Table Frame with "Select All" Checkbox ---
        table_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        table_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(1, weight=1)

        self.select_all_var = ctk.BooleanVar()
        self.select_all_checkbox = ctk.CTkCheckBox(table_frame, text="Select All", variable=self.select_all_var, command=self.toggle_select_all)
        self.select_all_checkbox.grid(row=0, column=0, padx=5, pady=5, sticky="w")

        # --- Treeview Definition ---
        # Columns now include 'Answer' for the viewer, but it's hidden by default.
        self.tree = ttk.Treeview(table_frame, columns=("ID", "Question", "Answer", "Level", "Status", "Due", "Interval", "Tags"), show="headings", selectmode="extended")
        
        # Define headings
        self.tree.heading("ID", text="ID", command=lambda: self.sort_column("ID", True))
        self.tree.heading("Question", text="Question", command=lambda: self.sort_column("Question", False))
        self.tree.heading("Answer", text="Answer") # Not sortable, as it's hidden
        self.tree.heading("Level", text="Level", command=lambda: self.sort_column("Level", True))
        self.tree.heading("Status", text="Status", command=lambda: self.sort_column("Status", False))
        self.tree.heading("Due", text="Due Date", command=lambda: self.sort_column("Due", False))
        self.tree.heading("Interval", text="Interval (d)", command=lambda: self.sort_column("Interval", True))
        self.tree.heading("Tags", text="Tags", command=lambda: self.sort_column("Tags", False))
        
        # Hide the 'Answer' column from the main view
        self.tree["displaycolumns"] = ("ID", "Question", "Level", "Status", "Due", "Interval", "Tags")

        # Define column widths
        self.tree.column("ID", width=50, stretch=False, anchor="center")
        self.tree.column("Question", width=400)
        self.tree.column("Level", width=50, stretch=False, anchor="center")
        self.tree.column("Status", width=80, stretch=False, anchor="center")
        self.tree.column("Due", width=120, stretch=False, anchor="center")
        self.tree.column("Interval", width=80, stretch=False, anchor="center")
        self.tree.column("Tags", width=150)
        
        self.tree.grid(row=1, column=0, sticky="nsew")

        # --- Scrollbar ---
        scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # --- Bottom Frame ---
        bottom_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        bottom_frame.pack(pady=10)
        bottom_frame.grid_columnconfigure((0, 1), weight=1)

        refresh_button = ctk.CTkButton(bottom_frame, text="Refresh", command=self.populate_table)
        refresh_button.grid(row=0, column=0, padx=(0, 5))

        add_tags_button = ctk.CTkButton(bottom_frame, text="Add Common Tag(s)", command=self.add_common_tags)
        add_tags_button.grid(row=0, column=1, padx=(5, 0))

        # --- Initial Population and Event Binding ---
        self.populate_table()
        
        self.tree.bind("<Delete>", self.on_delete_pressed)
        self.tree.bind("<Double-1>", self.on_double_click)

    def populate_table(self):
        """Fetches all items from the DB and populates the treeview."""
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        db_items = database.get_all_learning_items_for_browser()
        for item in db_items:
            raw_date = item['srs_due_date']
            try:
                dt_obj = datetime.datetime.fromisoformat(raw_date)
                due_date_str = dt_obj.strftime("%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                due_date_str = "N/A"

            # The order here MUST match the full 'columns' tuple in the constructor
            values_tuple = (
                item['id'],
                item['question'],
                item['answer'],
                item['learning_level'],
                item['status'],
                due_date_str,
                item['srs_interval'],
                item['tags'] if item['tags'] else "---"
            )
            self.tree.insert("", "end", values=values_tuple)
            
        self.select_all_var.set(False)

    def on_double_click(self, event):
        """Handles the double-click event to open the card viewer."""
        selected_iid = self.tree.focus()
        if not selected_iid: return

        ordered_iids = self.tree.get_children()
        ordered_cards_data = [self.tree.item(iid)['values'] for iid in ordered_iids]
        
        try:
            start_index = ordered_iids.index(selected_iid)
        except ValueError: return

        card_viewer_ui.CardViewerWindow(self.win, ordered_cards_data, start_index)
        
    def sort_column(self, col, is_numeric):
        """Sorts the treeview by a column when the header is clicked."""
        items = [(self.tree.set(k, col), k) for k in self.tree.get_children('')]
        
        try:
            if is_numeric: items.sort(key=lambda t: int(t[0]), reverse=self._sort_reverse)
            else: items.sort(key=lambda t: str(t[0]).lower(), reverse=self._sort_reverse)
        except (ValueError, TypeError):
            items.sort(key=lambda t: str(t[0]), reverse=self._sort_reverse)

        for index, (val, k) in enumerate(items):
            self.tree.move(k, '', index)
            
        self._sort_reverse = not self._sort_reverse

    def get_selected_item_ids(self):
        """Returns a list of database IDs for the selected items in the tree."""
        selected_iids = self.tree.selection()
        if not selected_iids: return []
        # The first value in each row is the database ID (column 0)
        return [int(self.tree.item(iid, 'values')[0]) for iid in selected_iids]

    def on_delete_pressed(self, event=None):
        """Handles the delete key press event."""
        selected_db_ids = self.get_selected_item_ids()
        if not selected_db_ids: return

        count = len(selected_db_ids)
        item_word = "item" if count == 1 else "items"
        msg = f"Are you sure you want to permanently delete {count} {item_word}?"
        
        user_confirmed = messagebox.askyesno("Confirm Deletion", msg, parent=self.win)

        if user_confirmed:
            database.delete_learning_items_by_ids(selected_db_ids)
            self.populate_table()

    def toggle_select_all(self):
        """Selects or deselects all visible items in the treeview."""
        all_visible_iids = self.tree.get_children('')

        if self.select_all_var.get():
            self.tree.selection_set(all_visible_iids)
        else:
            self.tree.selection_remove(all_visible_iids)

    def add_common_tags(self):
        """Opens a dialog to add common tags to selected cards."""
        selected_db_ids = self.get_selected_item_ids()
        if not selected_db_ids:
            messagebox.showinfo("No Selection", "Please select one or more cards to add tags to.", parent=self.win)
            return

        # Create dialog window
        dialog = ctk.CTkToplevel(self.win)
        dialog.title("Add Common Tags")
        dialog.geometry("400x200")
        dialog.transient(self.win)
        dialog.grab_set()
        ui_utils.center_window(dialog)

        # Dialog content
        label = ctk.CTkLabel(dialog, text="Enter tags to add (comma-separated):", font=ctk.CTkFont(size=14))
        label.pack(pady=(20, 10))

        tags_entry = ctk.CTkEntry(dialog, placeholder_text="e.g., python, important, review")
        tags_entry.pack(pady=10, padx=20, fill="x")
        tags_entry.focus()

        def add_tags():
            new_tags_text = tags_entry.get().strip()
            if not new_tags_text:
                messagebox.showwarning("No Tags", "Please enter at least one tag.", parent=dialog)
                return

            # Parse new tags
            new_tags = [tag.strip() for tag in new_tags_text.split(',') if tag.strip()]
            if not new_tags:
                messagebox.showwarning("Invalid Tags", "Please enter valid tags separated by commas.", parent=dialog)
                return

            # Add tags to selected cards
            for card_id in selected_db_ids:
                # Get the snippet_id for this learning item
                snippet_id = database.get_snippet_id_for_learning_item(card_id)
                if snippet_id:
                    # Get current tags for this snippet
                    current_tags_list = database.get_tags_for_snippet(snippet_id)

                    # Add new tags if they don't already exist
                    for new_tag in new_tags:
                        if new_tag not in current_tags_list:
                            current_tags_list.append(new_tag)

                    # Update the snippet with new tags
                    updated_tags = ", ".join(current_tags_list)
                    database.update_snippet_tags(snippet_id, updated_tags)

            dialog.destroy()
            self.populate_table()
            messagebox.showinfo("Success", f"Tags added to {len(selected_db_ids)} card(s).", parent=self.win)

        def cancel():
            dialog.destroy()

        # Buttons
        button_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        button_frame.pack(pady=20)

        cancel_btn = ctk.CTkButton(button_frame, text="Cancel", command=cancel)
        cancel_btn.pack(side="left", padx=10)

        add_btn = ctk.CTkButton(button_frame, text="Add Tags", command=add_tags)
        add_btn.pack(side="right", padx=10)

        # Bind Enter key to add tags
        dialog.bind("<Return>", lambda e: add_tags())
        dialog.bind("<Escape>", lambda e: cancel())

    def close(self):
        """Handle window close event."""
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
        if app_state.app_instance and hasattr(app_state.app_instance, 'root') and app_state.app_instance.root.winfo_exists():
            windows_open = True

        # If no windows are open, the app will remain running in the system tray
        # The tray icon is already created and running
        if not windows_open:
            print(f"{paths.APP_NAME} minimized to system tray.")
