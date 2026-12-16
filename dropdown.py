# -*- coding: utf-8 -*-
"""RTL-friendly option menu used by the product form."""

import customtkinter as ctk


class AnimatedOptionMenu(ctk.CTkOptionMenu):
    """Thin wrapper around CTkOptionMenu.

    The original cashier project animated the dropdown; the behaviour that
    prot actually uses (values/set/get/command) is fully provided by
    CustomTkinter, so keeping this class simple also makes it reliable on
    Linux Mint with different Tk versions.
    """

    def __init__(self, master, values=None, font=None, dropdown_font=None,
                 command=None, **kwargs):
        super().__init__(
            master,
            values=values or [],
            font=font,
            dropdown_font=dropdown_font,
            command=command,
            **kwargs,
        )
