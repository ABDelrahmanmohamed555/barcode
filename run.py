#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""تشغيل نظام المنتجات على أي جهاز (Linux Mint / Windows)."""

import os
import sys
import traceback

BASE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(BASE)
for _path in (BASE, PARENT):
    if _path and _path not in sys.path:
        sys.path.insert(0, _path)

# اجعل المجلد قابلاً للاستيراد باسم prot حتى لو غيّر المستخدم اسم الفولدر.
try:
    from bootstrap import ensure_package
    ensure_package()
except Exception:
    pass

# المسارات النسبية (مثل assets/fonts/Cairo.ttf) تعمل من أي مكان.
try:
    os.chdir(BASE)
except Exception:
    pass


def _fatal(message):
    """عرض خطأ واضح للمستخدم حتى لو كانت النافذة رسومية فقط."""
    print(message, file=sys.stderr)
    try:
        import tkinter.messagebox as messagebox
        messagebox.showerror("نظام المنتجات", message)
    except Exception:
        pass


def _missing_deps_message(error):
    return (
        "تعذر تشغيل البرنامج بسبب مكتبات ناقصة أو غير مثبتة.\n\n"
        "شغّل التجهيز أولاً:\n"
        "    bash setup.sh\n\n"
        "ثم أعد التشغيل:\n"
        "    bash run.sh\n\n"
        "التفاصيل:\n"
        f"{error}"
    )


try:
    from font_setup import ensure_fonts
    ensure_fonts()
except Exception:
    pass

# تحقق مبكر من اكتمال المكتبات وتوافق إصداراتها (حتى عند تشغيل run.py مباشرة).
try:
    from deps_check import check_dependencies
    if not check_dependencies(quiet=True):
        _fatal(
            "مكتبات بايثون ناقصة أو إصداراتها غير متوافقة.\n\n"
            "شغّل التجهيز أولاً:\n"
            "    bash setup.sh\n\n"
            "ثم أعد التشغيل:\n"
            "    bash run.sh"
        )
        raise SystemExit(1)
except SystemExit:
    raise
except Exception:
    pass

# الاستيراد الأساسي (كحزمة prot) ثم البديل (كملفات مستقلة).
HAS_LOGIN = False
try:
    from prot.db.database import init_db
    from prot.login import ProtLoginWindow
    from prot.main import ProtWindow
    HAS_LOGIN = True
except Exception as first_error:
    traceback.print_exc()
    try:
        from db.database import init_db
        from main import ProtWindow
        try:
            from login import ProtLoginWindow
            HAS_LOGIN = True
        except Exception:
            traceback.print_exc()
            HAS_LOGIN = False
    except Exception as final_error:
        _fatal(_missing_deps_message(final_error))
        raise SystemExit(1)


if __name__ == "__main__":
    if sys.version_info < (3, 9):
        _fatal("يحتاج البرنامج Python 3.9 أو أحدث.\n"
               "على Linux Mint نفّذ: bash setup.sh")
        raise SystemExit(1)

    if sys.platform.startswith("linux") and not (
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        _fatal("لا توجد واجهة رسومية (DISPLAY). شغّل البرنامج من داخل جلسة سطح المكتب.")
        raise SystemExit(1)

    try:
        init_db()
        app = ProtLoginWindow() if HAS_LOGIN else ProtWindow()
        app.mainloop()
    except Exception:
        traceback.print_exc()
        _fatal("تعذر تشغيل البرنامج:\n" + traceback.format_exc(limit=4))
        raise SystemExit(1)
