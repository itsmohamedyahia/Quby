# free_history_ui.py

import customtkinter as ctk
from tkinter import ttk, messagebox
import database
import datetime
import ui_utils
import paths
import app_state
import response_viewer_ui

class FreeHistoryWindow:
    def __init__(self, master):
        self.win = ctk.CTkToplevel(master)
        app_state.free_history_instance = self
        self.master = master

        self.win.title(f"{paths.APP_NAME} - Conversation History")
        ui_utils.center_window(self.win, 800, 500)
        self.win.transient(master)
        self.win.grab_set()
        self.win.protocol("WM_DELETE_WINDOW", self.close)

        self.win.grid_columnconfigure(0, weight=1)
        self.win.grid_rowconfigure(0, weight=1)

        # --- TreeView Table Styling ---
        style = ttk.Style()
        style.theme_use("default") 
        fg_color, text_color = ("#DbDbDb", "black") if ctk.get_appearance_mode() == "Light" else ("#2B2B2B", "white")
        style.configure("Treeview", background=fg_color, foreground=text_color, fieldbackground=fg_color, borderwidth=0, rowheight=25)
        style.map('Treeview', background=[('selected', ctk.ThemeManager.theme["CTkButton"]["fg_color"][1])])
        style.configure("Treeview.Heading", background=ctk.ThemeManager.theme["CTkFrame"]["fg_color"][1], foreground="white", relief="flat", font=('calibri', 10, 'bold'))
        style.map("Treeview.Heading", background=[('active', ctk.ThemeManager.theme["CTkButton"]["hover_color"][1])])

        # --- Table Frame ---
        table_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        table_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        table_frame.grid_columnconfigure(0, weight=1)
        table_frame.grid_rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(table_frame, columns=("ID", "Title", "Date"), show="headings", selectmode="extended")
        self.tree.heading("ID", text="ID")
        self.tree.heading("Title", text="Title")
        self.tree.heading("Date", text="Created At")

        self.tree.column("ID", width=50, stretch=False, anchor="center")
        self.tree.column("Title", width=500)
        self.tree.column("Date", width=150, stretch=False, anchor="center")
        self.tree.grid(row=0, column=0, sticky="nsew")

        scrollbar = ctk.CTkScrollbar(table_frame, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        # --- Bottom Frame ---
        bottom_frame = ctk.CTkFrame(self.win, fg_color="transparent")
        bottom_frame.grid(row=1, column=0, padx=10, pady=10, sticky="e")

        ctk.CTkButton(bottom_frame, text="Refresh", command=self.populate_table).pack(side="left", padx=5)
        ctk.CTkButton(bottom_frame, text="Delete Selected", command=self.delete_selected).pack(side="left", padx=5)
        ctk.CTkButton(bottom_frame, text="Open Conversation", command=self.open_selected).pack(side="left", padx=5)

        self.populate_table()
        self.tree.bind("<Double-1>", lambda e: self.open_selected())
        self.tree.bind("<Delete>", lambda e: self.delete_selected())

    def populate_table(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        conversations = database.get_all_conversations()
        for convo in conversations:
            raw_date = convo['created_at']
            try:
                dt_obj = datetime.datetime.fromisoformat(raw_date)
                date_str = dt_obj.strftime("%Y-%m-%d %H:%M")
            except (ValueError, TypeError):
                date_str = "N/A"
            self.tree.insert("", "end", values=(convo['id'], convo['title'], date_str))

    def get_selected_ids(self):
        selected_iids = self.tree.selection()
        if not selected_iids: return []
        return [int(self.tree.item(iid, 'values')[0]) for iid in selected_iids]

    def delete_selected(self):
        selected_ids = self.get_selected_ids()
        if not selected_ids: return

        count = len(selected_ids)
        item_word = "conversation" if count == 1 else "conversations"
        msg = f"Are you sure you want to permanently delete {count} {item_word} and all associated messages?"
        
        if messagebox.askyesno("Confirm Deletion", msg, parent=self.win):
            for convo_id in selected_ids:
                database.delete_conversation(convo_id)
            self.populate_table()

    def open_selected(self):
        selected_iids = self.tree.selection()
        if not selected_iids: return
        if len(selected_iids) > 1:
            messagebox.showinfo("Info", "Please select only one conversation to open.", parent=self.win)
            return
            
        item_values = self.tree.item(selected_iids[0], 'values')
        convo_id = int(item_values[0])
        convo_title = item_values[1]

        messages = database.get_conversation_messages(convo_id)
        
        viewer = response_viewer_ui.ResponseViewerWindow(self.master, convo_id, convo_title)
        for msg in messages:
            viewer.add_message_to_display(msg['prompt'], msg['response'])
        
    def close(self):
        app_state.free_history_instance = None
        self.win.destroy()