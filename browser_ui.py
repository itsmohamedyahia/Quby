import customtkinter as ctk
from tkinter import ttk
import database
import datetime
from tkinter import messagebox

class Browser_UI:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        self.win.title("Cognitive Forge - Knowledge Browser")
        self.win.geometry("1000x600")
        self.win.grab_set()

        # --- Main Frame ---
        main_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=10, pady=10)
        main_frame.grid_columnconfigure(0, weight=1)
        main_frame.grid_rowconfigure(1, weight=1)

        # --- TreeView Table ---
        style = ttk.Style()
        # You can choose themes like 'default', 'clam', 'alt'
        style.theme_use("default") 
        
        # Configure Treeview colors to match the CustomTkinter theme
        fg_color, text_color = ("#DbDbDb", "black") if ctk.get_appearance_mode() == "Light" else ("#2B2B2B", "white")
        style.configure("Treeview", background=fg_color, foreground=text_color, fieldbackground=fg_color, borderwidth=0)
        style.map('Treeview', background=[('selected', ctk.ThemeManager.theme["CTkButton"]["fg_color"][1])])
        style.configure("Treeview.Heading", background=ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1], foreground="white", relief="flat")
        style.map("Treeview.Heading", background=[('active', ctk.ThemeManager.theme["CTkButton"]["hover_color"][1])])

        # Add a frame to hold the "select all" checkbox and the treeview
        table_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        table_frame.grid(row=1, column=0, columnspan=2, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(1, weight=1)

        self.select_all_var = ctk.BooleanVar()
        self.select_all_checkbox = ctk.CTkCheckBox(table_frame, text="Select All", variable=self.select_all_var, command=self.toggle_select_all)
        self.select_all_checkbox.grid(row=0, column=0, padx=5, pady=5, sticky="w")

        # The Treeview now has a "Select" column and allows extended selection
        self.tree = ttk.Treeview(table_frame, columns=("ID", "Question", "Level", "Status", "Due", "Interval", "Tags"), show="headings", selectmode="extended")
        
        # Define headings
        self.tree.heading("ID", text="ID", command=lambda: self.sort_column("ID", True))
        self.tree.heading("Question", text="Question", command=lambda: self.sort_column("Question", False))
        self.tree.heading("Level", text="Level", command=lambda: self.sort_column("Level", True))
        self.tree.heading("Status", text="Status", command=lambda: self.sort_column("Status", False))
        self.tree.heading("Due", text="Due Date", command=lambda: self.sort_column("Due", False))
        self.tree.heading("Interval", text="Interval (d)", command=lambda: self.sort_column("Interval", True))
        self.tree.heading("Tags", text="Tags", command=lambda: self.sort_column("Tags", False))
        self.tree.heading("#0", text="")

        # Define column widths
        self.tree.column("ID", width=50, stretch=False, anchor="center")
        self.tree.column("Question", width=400)
        self.tree.column("Level", width=50, stretch=False, anchor="center")
        self.tree.column("Status", width=80, stretch=False, anchor="center")
        self.tree.column("Due", width=120, stretch=False, anchor="center")
        self.tree.column("Interval", width=80, stretch=False, anchor="center")
        self.tree.column("Tags", width=150)
        self.tree.column("#0", width=40, stretch=False, anchor="center")

        self.tree.grid(row=1, column=0, sticky="nsew")

        # --- Scrollbar ---
        scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # --- Bottom Frame ---
        bottom_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        bottom_frame.pack(pady=10)
        refresh_button = ctk.CTkButton(bottom_frame, text="Refresh", command=self.populate_table)
        refresh_button.pack()

        self.populate_table()
        
        self.tree.bind("<Delete>", self.on_delete_pressed)


    def populate_table(self):
        # Clear existing data
        for item in self.tree.get_children():
            self.tree.delete(item)
            
        # Fetch and insert new data
        self.all_items = database.get_all_learning_items_for_browser()
        for item in self.all_items:
            # Format the due date for better readability
            raw_date = item['srs_due_date']
            try:
                dt_obj = datetime.datetime.fromisoformat(raw_date)
                due_date_str = dt_obj.strftime("%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                due_date_str = "N/A"

            self.tree.insert("", "end", values=(
                item['id'],
                item['question'],
                item['learning_level'],
                item['status'],
                due_date_str,
                item['srs_interval'],
                item['tags'] if item['tags'] else "---"
            ))
            
        self.select_all_var.set(False)



    def sort_column(self, col, is_numeric):
        """Sorts the treeview by a column when the header is clicked."""
        items = [(self.tree.set(k, col), k) for k in self.tree.get_children('')]
        
        # Handle numeric vs. string sorting
        if is_numeric:
            items.sort(key=lambda t: int(t[0]), reverse=self._sort_reverse)
        else:
            items.sort(reverse=self._sort_reverse)

        for index, (val, k) in enumerate(items):
            self.tree.move(k, '', index)
            
        # Toggle sort direction for next click
        self._sort_reverse = not self._sort_reverse

    def get_selected_item_ids(self):
        """Returns a list of database IDs for the selected items in the tree."""
        selected_iids = self.tree.selection()
        if not selected_iids:
            return []
        
        # The first value in each row is the database ID
        return [int(self.tree.item(iid, 'values')[0]) for iid in selected_iids]

    def on_delete_pressed(self, event=None):
        """Handles the delete key press event."""
        selected_ids = self.get_selected_item_ids()
        
        if not selected_ids:
            print("No items selected for deletion.")
            return

        # --- Confirmation Dialog ---
        count = len(selected_ids)
        item_word = "item" if count == 1 else "items"
        msg = f"Are you sure you want to permanently delete {count} {item_word}?"
        
        # The 'parent=self.win' part makes the messagebox appear over our browser
        user_confirmed = messagebox.askyesno("Confirm Deletion", msg, parent=self.win)

        if user_confirmed:
            print(f"User confirmed deletion of {count} items.")
            database.delete_learning_items_by_ids(selected_ids)
            # Refresh the table to show the items are gone
            self.populate_table()
        else:
            print("User cancelled deletion.")

    def toggle_select_all(self):
        """Selects or deselects all visible items in the treeview."""
        # self.tree.get_children('') gets all top-level items.
        # This will correctly target only visible items if filtering is added later.
        all_visible_iids = self.tree.get_children('')
        
        if self.select_all_var.get():
            # When the box is checked, add all items to the selection.
            self.tree.selection_set(all_visible_iids)
        else:
            # When the box is unchecked, explicitly remove all items from the selection.
            self.tree.selection_remove(all_visible_iids)