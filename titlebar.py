# -*- coding: utf-8 -*-
"""Frameless title bar (RTL friendly) used by the prot windows."""

import customtkinter as ctk

try:
    from config import COLORS, FONT_SMALL, FONT_ARABIC_BOLD
except Exception:  # imported as part of the prot package
    from .config import COLORS, FONT_SMALL, FONT_ARABIC_BOLD

try:
    from utils import reshape_arabic
except Exception:
    from .utils import reshape_arabic


class TitleBar(ctk.CTkFrame):
    def __init__(self, master, title="", on_close=None, logo_image=None,
                 height=40, fg_color=None, **kwargs):
        if fg_color is None:
            fg_color = COLORS["bg_card"]
        super().__init__(master, height=height, corner_radius=0,
                         fg_color=fg_color, **kwargs)
        self.pack_propagate(False)
        self.grid_propagate(False)

        self._on_close = on_close
        self._logo_image = logo_image
        self._drag_offset = None
        self._restore_geometry = None
        self._maximized = False
        self._toplevel = self.winfo_toplevel()

        controls = ctk.CTkFrame(self, fg_color="transparent", height=height)
        controls.pack(side="left", fill="y", padx=(6, 2))

        self.close_button = ctk.CTkButton(
            controls, text="✕", width=34, height=max(24, height - 10),
            corner_radius=6, fg_color="transparent",
            hover_color=COLORS["danger"], text_color=COLORS["text_light"],
            font=("DejaVu Sans", 13, "bold"), command=self._close)
        self.close_button.pack(side="left", padx=1)

        self.max_button = ctk.CTkButton(
            controls, text="▢", width=34, height=max(24, height - 10),
            corner_radius=6, fg_color="transparent",
            hover_color=COLORS["bg_hover"], text_color=COLORS["text_light"],
            font=("DejaVu Sans", 13), command=self._toggle_maximize)
        self.max_button.pack(side="left", padx=1)

        self.min_button = ctk.CTkButton(
            controls, text="—", width=34, height=max(24, height - 10),
            corner_radius=6, fg_color="transparent",
            hover_color=COLORS["bg_hover"], text_color=COLORS["text_light"],
            font=("DejaVu Sans", 13, "bold"), command=self._minimize)
        self.min_button.pack(side="left", padx=1)

        self.title_label = ctk.CTkLabel(
            self, text=reshape_arabic(title), font=FONT_SMALL,
            text_color=COLORS["text_white"], anchor="center")
        self.title_label.pack(side="left", fill="both", expand=True, padx=8)

        if logo_image is not None:
            try:
                ctk.CTkLabel(self, text="", image=logo_image,
                             width=32).pack(side="right", padx=(4, 10))
            except Exception:
                pass

        for widget in (self, self.title_label):
            widget.bind("<ButtonPress-1>", self._start_drag, add="+")
            widget.bind("<B1-Motion>", self._on_drag, add="+")
            widget.bind("<Double-Button-1>", lambda _e: self._toggle_maximize(),
                        add="+")

        self.bind("<Destroy>", self._on_destroy, add="+")

    # -- window actions -----------------------------------------------------
    def _close(self):
        if callable(self._on_close):
            try:
                self._on_close()
                return
            except Exception:
                pass
        try:
            self._toplevel.destroy()
        except Exception:
            pass

    def _minimize(self):
        try:
            self._toplevel.iconify()
        except Exception:
            pass

    def _toggle_maximize(self):
        win = self._toplevel
        try:
            if self._maximized and self._restore_geometry:
                win.geometry(self._restore_geometry)
                self._maximized = False
                return
            self._restore_geometry = win.geometry()
            width = win.winfo_screenwidth()
            height = win.winfo_screenheight()
            win.geometry(f"{width}x{height}+0+0")
            self._maximized = True
        except Exception:
            pass

    # -- dragging -----------------------------------------------------------
    def _start_drag(self, event):
        try:
            self._drag_offset = (
                event.x_root - self._toplevel.winfo_x(),
                event.y_root - self._toplevel.winfo_y(),
            )
        except Exception:
            self._drag_offset = None

    def _on_drag(self, event):
        if not self._drag_offset:
            return
        if self._maximized:
            return
        dx, dy = self._drag_offset
        try:
            self._toplevel.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")
        except Exception:
            pass

    def _on_destroy(self, event):
        if event.widget is self:
            try:
                self._drag_offset = None
            except Exception:
                pass

    def set_title(self, text):
        try:
            self.title_label.configure(text=reshape_arabic(text))
        except Exception:
            pass
