# -*- coding: utf-8 -*-
"""Arabic entry widget: a CTkEntry that also exposes the names prot expects."""

import customtkinter as ctk


class ArabicEntry(ctk.CTkEntry):
    def __init__(self, master, placeholder="", **kwargs):
        if placeholder:
            kwargs.setdefault("placeholder_text", placeholder)
        super().__init__(master, **kwargs)
        # The cashier implementation wrapped an inner frame/entry.  prot binds
        # to both names, so point them at the real widgets.
        self._frame = self
