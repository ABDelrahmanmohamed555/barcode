# -*- coding: utf-8 -*-
"""Install the bundled Arabic fonts for the current Linux user.

Tk cannot load a TTF from a path; it asks fontconfig.  On a fresh Linux Mint
install the Cairo/Tajawal fonts are not present, so every label silently falls
back to a font that may not render Arabic nicely.  This module copies the
bundled fonts to ``~/.local/share/fonts`` once and refreshes the font cache.
"""

import os
import platform
import shutil
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FONTS_SRC = os.path.join(BASE_DIR, "assets", "fonts")
FONT_FILES = (
    "Cairo.ttf",
    "Tajawal-Regular.ttf",
    "Tajawal-Bold.ttf",
    # DejaVu يغطي أشكال العرض العربية عند غياب libraqm في Pillow.
    "DejaVuSans.ttf",
    "DejaVuSans-Bold.ttf",
)


def _dest_dirs():
    home = os.path.expanduser("~")
    dirs = [
        os.path.join(home, ".local", "share", "fonts", "prot-barcode"),
        os.path.join(home, ".fonts", "prot-barcode"),
    ]
    return dirs


def ensure_fonts(quiet=True):
    """Copy bundled fonts to the user font folder. Returns True if available."""
    if platform.system().lower().startswith("win"):
        return True
    if not os.path.isdir(FONTS_SRC):
        return False

    copied = False
    dest = None
    for candidate in _dest_dirs():
        try:
            os.makedirs(candidate, exist_ok=True)
            # Verify we can write there before choosing it.
            probe = os.path.join(candidate, ".write_test")
            with open(probe, "w", encoding="utf-8") as fh:
                fh.write("ok")
            os.remove(probe)
            dest = candidate
            break
        except Exception:
            continue

    if dest is None:
        return False

    for name in FONT_FILES:
        src = os.path.join(FONTS_SRC, name)
        dst = os.path.join(dest, name)
        if not os.path.isfile(src):
            continue
        try:
            if (not os.path.isfile(dst)
                    or os.path.getsize(dst) != os.path.getsize(src)):
                shutil.copy2(src, dst)
                copied = True
        except Exception:
            continue

    if copied:
        try:
            subprocess.run(
                ["fc-cache", "-f", dest],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        except Exception:
            pass
    return True
