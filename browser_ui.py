import customtkinter as ctk
from tkinter import ttk
import database
import datetime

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
        main_frame.grid_rowconfigure(0, weight=1)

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

        self.tree = ttk.Treeview(main_frame, columns=("ID", "Question", "Level", "Status", "Due", "Interval", "Tags"), show="headings")
        
        # Define headings
        self.tree.heading("ID", text="ID", command=lambda: self.sort_column("ID", True))
        self.tree.heading("Question", text="Question", command=lambda: self.sort_column("Question", False))
        self.tree.heading("Level", text="Level", command=lambda: self.sort_column("Level", True))
        self.tree.heading("Status", text="Status", command=lambda: self.sort_column("Status", False))
        self.tree.heading("Due", text="Due Date", command=lambda: self.sort_column("Due", False))
        self.tree.heading("Interval", text="Interval (d)", command=lambda: self.sort_column("Interval", True))
        self.tree.heading("Tags", text="Tags", command=lambda: self.sort_column("Tags", False))

        # Define column widths
        self.tree.column("ID", width=50, stretch=False, anchor="center")
        self.tree.column("Question", width=400)
        self.tree.column("Level", width=50, stretch=False, anchor="center")
        self.tree.column("Status", width=80, stretch=False, anchor="center")
        self.tree.column("Due", width=120, stretch=False, anchor="center")
        self.tree.column("Interval", width=80, stretch=False, anchor="center")
        self.tree.column("Tags", width=150)

        self.tree.grid(row=0, column=0, sticky="nsew")

        # --- Scrollbar ---
        scrollbar = ctk.CTkScrollbar(main_frame, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # --- Bottom Frame ---
        bottom_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        bottom_frame.pack(pady=10)
        refresh_button = ctk.CTkButton(bottom_frame, text="Refresh", command=self.populate_table)
        refresh_button.pack()

        self.populate_table()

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
        
    # Attribute to track sort direction
    _sort_reverse = False