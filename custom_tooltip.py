# custom_tooltip.py

import customtkinter as ctk

class CustomTooltip:
    def __init__(self, widget, text_dict, delay=500, follow=True):
        self.widget = widget
        self.text_dict = text_dict
        self.delay = delay
        self.follow = follow
        self.tooltip_win = None
        self._after_id = None

        self.widget.bind("<Enter>", self.schedule_show)
        self.widget.bind("<Leave>", self.hide)
        self.widget.bind("<Motion>", self.move)

    def schedule_show(self, event=None):
        self.hide() # Hide any existing tooltip
        self._after_id = self.widget.after(self.delay, self.show)

    def show(self):
        if self.tooltip_win:
            return

        # Create a borderless Toplevel window
        self.tooltip_win = ctk.CTkToplevel(self.widget)
        self.tooltip_win.overrideredirect(True)
        self.tooltip_win.attributes("-topmost", True)
        
        # Frame for styling (padding, background)
        main_frame = ctk.CTkFrame(self.tooltip_win, corner_radius=6, border_width=1)
        main_frame.pack(padx=1, pady=1)

        for title, text in self.text_dict.items():
            title_label = ctk.CTkLabel(main_frame, text=title, font=ctk.CTkFont(weight="bold"), justify="left", anchor="w")
            title_label.pack(padx=10, pady=(5, 0), fill="x")
            
            text_label = ctk.CTkLabel(main_frame, text=text, justify="left", anchor="w", wraplength=300)
            text_label.pack(padx=10, pady=(0, 5), fill="x")

        self.position_tooltip()

    def position_tooltip(self):
        if not self.tooltip_win:
            return

        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 5
        y = self.widget.winfo_rooty()

        self.tooltip_win.update_idletasks()
        win_width = self.tooltip_win.winfo_reqwidth()
        win_height = self.tooltip_win.winfo_reqheight()

        screen_width = self.widget.winfo_screenwidth()
        screen_height = self.widget.winfo_screenheight()

        # Adjust position if tooltip goes off-screen
        if x + win_width > screen_width:
            x = self.widget.winfo_rootx() - win_width - 5
        if y + win_height > screen_height:
            y = screen_height - win_height - 5

        self.tooltip_win.geometry(f"+{x}+{y}")

    def hide(self, event=None):
        if self._after_id:
            self.widget.after_cancel(self._after_id)
            self._after_id = None
        if self.tooltip_win:
            self.tooltip_win.destroy()
            self.tooltip_win = None

    def move(self, event=None):
        if self.follow and self.tooltip_win:
            self.position_tooltip()