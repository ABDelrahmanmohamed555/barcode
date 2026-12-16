# -*- coding: utf-8 -*-
"""Small cross-platform UI helpers used by prot.

These replace the helpers that used to be imported from the separate
``cashier`` project.  They are intentionally self-contained so the app can be
copied to a fresh Linux Mint machine and run without that project.
"""

import json
import os
import re
import sys
import tkinter as tk

try:  # Arabic shaping is optional; the UI still opens without it.
    import arabic_reshaper
    from bidi.algorithm import get_display
    _HAS_ARABIC = True
except Exception:  # pragma: no cover - depends on optional packages
    _HAS_ARABIC = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
STATE_PATH = os.path.join(ASSETS_DIR, "window_state.json")

try:
    from config import COLORS as _COLORS
except Exception:
    try:
        from prot.config import COLORS as _COLORS
    except Exception:
        _COLORS = {"bg_dark": "#0d1117", "accent": "#c8943a"}


# ---------------------------------------------------------------------------
# Arabic text
# ---------------------------------------------------------------------------
def reshape_arabic(text):
    """Shape Arabic letters and apply the bidi algorithm for Tk/Pillow."""
    if text is None:
        return ""
    value = str(text)
    if not value:
        return value
    if not _HAS_ARABIC:
        return value
    try:
        return get_display(arabic_reshaper.reshape(value))
    except Exception:
        return value


def make_optionmenu_values(values):
    """Return (display_values, display_to_original) for RTL option menus."""
    values = list(values or [])
    display = [reshape_arabic(v) for v in values]
    mapping = {d: v for d, v in zip(display, values)}
    # Also accept the original value (useful when a menu is populated later).
    mapping.update({v: v for v in values})
    return display, mapping


# ---------------------------------------------------------------------------
# Window geometry persistence
# ---------------------------------------------------------------------------
_GEOMETRY_RE = re.compile(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$")


def _read_states():
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_states(states):
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(states, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_PATH)
    except Exception:
        pass


def save_window_state(key, geometry):
    if not key or not geometry:
        return
    match = _GEOMETRY_RE.match(str(geometry).strip())
    if not match:
        return
    width, height = int(match.group(1)), int(match.group(2))
    if width < 100 or height < 100:
        return
    states = _read_states()
    states[key] = str(geometry).strip()
    _write_states(states)


def restore_or_center(win, key, width, height):
    """Restore a saved size/position or center the window on screen."""
    width, height = int(width), int(height)
    screen_w = win.winfo_screenwidth()
    screen_h = win.winfo_screenheight()

    saved = _read_states().get(key)
    if saved:
        match = _GEOMETRY_RE.match(saved)
        if match:
            w, h = int(match.group(1)), int(match.group(2))
            x, y = int(match.group(3)), int(match.group(4))
            visible = (
                w >= 200 and h >= 150
                and -w + 80 <= x <= screen_w - 80
                and -h + 80 <= y <= screen_h - 80
            )
            if visible:
                win.geometry(f"{w}x{h}+{x}+{y}")
                return

    x = max(0, (screen_w - width) // 2)
    y = max(0, (screen_h - height) // 2 - 20)
    win.geometry(f"{width}x{height}+{x}+{y}")


# ---------------------------------------------------------------------------
# Cursors / fonts
# ---------------------------------------------------------------------------
def apply_gold_cursor(widget):
    """Apply the gold text caret to all entries/textboxes under *widget*."""
    color = _COLORS.get("accent", "#c8943a")
    try:
        children = widget.winfo_children()
    except Exception:
        return

    for child in children:
        for attr in ("_entry", "_textbox"):
            inner = getattr(child, attr, None)
            if inner is not None:
                try:
                    inner.configure(
                        insertbackground=color,
                        insertwidth=2,
                        selectbackground=color,
                        selectforeground="#0d1117",
                    )
                except Exception:
                    pass
        try:
            cls = child.__class__.__name__
            if cls in ("Entry", "Text"):
                child.configure(
                    insertbackground=color,
                    insertwidth=2,
                    selectbackground=color,
                    selectforeground="#0d1117",
                )
        except Exception:
            pass
        apply_gold_cursor(child)


# ---------------------------------------------------------------------------
# Frameless windows
# ---------------------------------------------------------------------------
def _x11_set_motif_undecorated(win, force_create=True):
    """اطلب من مدير النوافذ إخفاء الإطار مع إبقاء النافذة مُدارة.

    على Linux/X11 فإن ``overrideredirect(True)`` يجعل النافذة popup لا
    يمنحها مدير النوافذ تركيز لوحة المفاتيح، وعلى Wayland/XWayland لا يمكن
    لهذا النوع من النوافذ أخذ التركيز إطلاقاً (لذلك كانت الكتابة تذهب إلى
    الـ Terminal). الحل هو ترك النافذة عادية (managed) وإخفاء إطارها عبر
    خصائص Motif التي تفهمها كل مديري النوافذ الشائعة، فيبقى الكليك ينقل
    التركيز وتعمل Alt+Tab والقائمة والمصغّر.

    مهم: ``wm frame`` في Tk يرجع إطار مدير النوافذ الخارجي (بعد الـ map)،
    وليس نافذة العميل التي يقرأ منها المدير الخصائص. نافذة العميل هي
    الـ wrapper الذي ينشئه Tk، وهي الأب المباشر لـ ``winfo_id()``. لذلك
    نضع ``_MOTIF_WM_HINTS`` على الأب، لا على ``wm frame``.
    """
    try:
        import ctypes
        from ctypes import (POINTER, byref, c_char_p, c_int, c_uint,
                            c_ulong, c_void_p)

        try:
            x11 = ctypes.CDLL("libX11.so.6")
        except OSError:
            from ctypes.util import find_library
            library = find_library("X11")
            if not library:
                return False
            x11 = ctypes.CDLL(library)

        x11.XOpenDisplay.argtypes = [c_char_p]
        x11.XOpenDisplay.restype = c_void_p
        x11.XInternAtom.argtypes = [c_void_p, c_char_p, c_int]
        x11.XInternAtom.restype = c_ulong
        x11.XQueryTree.argtypes = [
            c_void_p, c_ulong, POINTER(c_ulong), POINTER(c_ulong),
            POINTER(POINTER(c_ulong)), POINTER(c_uint),
        ]
        x11.XQueryTree.restype = c_int
        x11.XFree.argtypes = [c_void_p]
        x11.XFree.restype = c_int
        x11.XChangeProperty.argtypes = [
            c_void_p, c_ulong, c_ulong, c_ulong, c_int, c_int, c_void_p, c_int,
        ]
        x11.XChangeProperty.restype = c_int
        x11.XFlush.argtypes = [c_void_p]
        x11.XFlush.restype = c_int
        x11.XSync.argtypes = [c_void_p, c_int]
        x11.XSync.restype = c_int
        x11.XSetErrorHandler.argtypes = [c_void_p]
        x11.XSetErrorHandler.restype = c_void_p
        x11.XCloseDisplay.argtypes = [c_void_p]
        x11.XCloseDisplay.restype = c_int

        display = x11.XOpenDisplay(None)
        if not display:
            return False

        # لا نترك معالج أخطاء X الافتراضي: أي BadWindow عابر (قبل أن يرسل
        # Tk طلب إنشاء النافذة للسيرفر) كان يطبع الخطأ ويُنهي البرنامج.
        errors = {"seen": False}
        XErrorHandler = ctypes.CFUNCTYPE(c_int, c_void_p, c_void_p)

        def _on_x_error(_display, _event):
            errors["seen"] = True
            return 0

        handler = XErrorHandler(_on_x_error)
        previous_handler = x11.XSetErrorHandler(
            ctypes.cast(handler, c_void_p)
        )

        try:
            def client_window():
                """نافذة العميل (wrapper) أو 0 إن لم ينشئها Tk بعد."""
                try:
                    inner = int(win.winfo_id())
                except Exception:
                    return 0
                if not inner:
                    return 0
                root = c_ulong(0)
                parent = c_ulong(0)
                children = POINTER(c_ulong)()
                count = c_uint(0)
                errors["seen"] = False
                ok = x11.XQueryTree(
                    display, inner, byref(root), byref(parent),
                    byref(children), byref(count),
                )
                try:
                    if not ok or errors["seen"] or not parent.value:
                        return 0
                    # إن لم يُنشأ الـ wrapper بعد يكون الأب هو root نفسه.
                    if parent.value == root.value:
                        return 0
                    return int(parent.value)
                finally:
                    if children:
                        x11.XFree(children)

            client = client_window()
            if not client and force_create:
                # استدعاء wm attributes -type يجبر Tk على إنشاء الـ wrapper
                # قبل الـ map، فتصل خصائص Motif قبل أن يزيّن المدير النافذة.
                try:
                    win.wm_attributes("-type", "normal")
                except Exception:
                    pass
                # تحديث idle يدفع Tk لإرسال طلبات إنشاء النوافذ المعلّقة
                # قبل أن نسأل سيرفر X من اتصال منفصل.
                try:
                    win.update_idletasks()
                except Exception:
                    pass
                client = client_window()
            if not client:
                if os.environ.get("PROT_DEBUG_WINDOWS") == "1":
                    print("[prot] motif hints: wrapper not ready", file=sys.stderr)
                return False

            atom = x11.XInternAtom(display, b"_MOTIF_WM_HINTS", 0)
            if not atom:
                return False
            # flags = MWM_HINTS_DECORATIONS، decorations = 0
            hints = (c_ulong * 5)(2, 0, 0, 0, 0)
            errors["seen"] = False
            result = x11.XChangeProperty(
                display, client, atom, atom, 32, 0,
                ctypes.cast(hints, c_void_p), 5,
            )
            x11.XSync(display, 0)
            if errors["seen"]:
                if os.environ.get("PROT_DEBUG_WINDOWS") == "1":
                    print("[prot] motif hints: X error while writing", file=sys.stderr)
                return False
            if os.environ.get("PROT_DEBUG_WINDOWS") == "1":
                print(
                    "[prot] motif hints wrapper=0x%x result=%s"
                    % (client, bool(result)),
                    file=sys.stderr,
                )
            return bool(result)
        finally:
            try:
                x11.XSync(display, 0)
            except Exception:
                pass
            x11.XSetErrorHandler(previous_handler)
            x11.XCloseDisplay(display)
    except Exception:
        return False


def _schedule_motif_hints(win):
    """إعادة المحاولة حتى تُنشأ نافذة Tk الداخلية/الـ wrapper."""
    delays = (0, 40, 150, 400, 1000)

    def apply_hints(index=0):
        try:
            if not win.winfo_exists():
                return
        except Exception:
            return
        if _x11_set_motif_undecorated(win):
            return
        if index + 1 < len(delays):
            try:
                win.after(delays[index + 1], lambda: apply_hints(index + 1))
            except Exception:
                pass

    def on_map(event):
        if getattr(event, "widget", None) is win:
            # إعادة تطبيق آمنة بعد الـ map: لا نغيّر نوع النافذة مجدداً.
            _x11_set_motif_undecorated(win, force_create=False)

    try:
        win.bind("<Map>", on_map, add="+")
    except Exception:
        pass
    try:
        win.after(0, apply_hints)
    except Exception:
        pass


def make_undecorated(win):
    """نافذة بلا إطار مع الحفاظ على تركيز لوحة المفاتيح.

    على Windows/macOS نستخدم الطريقة القديمة. على Linux نُبقي النافذة
    مُدارة من مدير النوافذ ونخفي الإطار فقط، حتى لا تتحول إلى popup بلا
    تركيز (وهو سبب كتابة الحروف داخل الـ Terminal بدلاً من البرنامج).
    """
    if sys.platform.startswith("linux"):
        try:
            win.overrideredirect(False)
        except Exception:
            pass
        if not _x11_set_motif_undecorated(win):
            _schedule_motif_hints(win)
    else:
        try:
            win.overrideredirect(True)
        except Exception:
            pass
    try:
        win.wm_attributes("-topmost", False)
    except Exception:
        pass


def _normalize_bg(value, fallback="#0d1117"):
    if isinstance(value, (tuple, list)):
        value = value[-1] if value else fallback
    if not isinstance(value, str) or not value.startswith("#"):
        return fallback
    return value


def enable_resize(win, min_width=420, min_height=260):
    """Allow resizing a frameless window from its bottom-right corner."""
    try:
        win.minsize(int(min_width), int(min_height))
    except Exception:
        pass

    if getattr(win, "_prot_resize_grip", None) is not None:
        return

    try:
        bg = _normalize_bg(win.cget("fg_color"))
    except Exception:
        bg = _COLORS.get("bg_dark", "#0d1117")

    grip = tk.Canvas(
        win, width=18, height=18, bg=bg, highlightthickness=0,
        bd=0, cursor="bottom_right_corner",
    )
    for offset in (4, 9, 14):
        grip.create_line(18 - offset, 16, 16, 18 - offset,
                         fill=_COLORS.get("text_light", "#9e9e9e"), width=1)
    grip.place(relx=1.0, rely=1.0, anchor="se")
    win._prot_resize_grip = grip

    state = {"x": 0, "y": 0, "w": 0, "h": 0}

    def on_press(event):
        state["x"] = event.x_root
        state["y"] = event.y_root
        state["w"] = win.winfo_width()
        state["h"] = win.winfo_height()

    def on_drag(event):
        width = max(int(min_width), state["w"] + (event.x_root - state["x"]))
        height = max(int(min_height), state["h"] + (event.y_root - state["y"]))
        try:
            win.geometry(f"{width}x{height}")
        except Exception:
            pass

    grip.bind("<ButtonPress-1>", on_press)
    grip.bind("<B1-Motion>", on_drag)

    def keep_on_top(_event=None):
        try:
            if grip.winfo_exists():
                grip.lift()
        except Exception:
            pass

    try:
        win.after(100, keep_on_top)
        win.bind("<Configure>", keep_on_top, add="+")
    except Exception:
        pass
