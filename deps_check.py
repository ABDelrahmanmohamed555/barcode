#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""التحقق من مكتبات بايثون المطلوبة وإصداراتها.

يُستخدم من:
  * run.sh   — قبل تشغيل البرنامج (--quiet)
  * setup.sh — بعد تثبيت المكتبات
  * check.sh — لعرض حالة كل مكتبة

كود الخروج: 0 = كل المكتبات موجودة وبإصدارات متوافقة، 1 = يوجد نقص/تعارض.
"""

import importlib
import sys

PACKAGES = (
    # (اسم التوزيعة, اسم الموديول, أقل إصدار, أقل إصدار غير مشمول)
    ("customtkinter", "customtkinter", "5.2.2", "6.0.0"),
    ("Pillow", "PIL", "10.0.0", "13.0.0"),
    ("python-barcode", "barcode", "0.15.1", "0.17"),
    ("qrcode", "qrcode", "7.4.2", "9"),
    ("arabic-reshaper", "arabic_reshaper", "3.0.0", "4"),
    ("python-bidi", "bidi", "0.4.2", "0.7"),
)


def version_tuple(text):
    """تحويل '5.2.2' أو '5.2.2.post1' إلى (5, 2, 2) للمقارنة البسيطة."""
    parts = []
    for piece in str(text or "").replace("-", ".").split(".")[:3]:
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        parts.append(int(digits or 0))
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def installed_version(dist_name, module):
    try:
        from importlib.metadata import PackageNotFoundError, version
        try:
            return version(dist_name)
        except PackageNotFoundError:
            pass
    except Exception:
        pass
    return str(getattr(module, "__version__", "") or "")


def check_dependencies(quiet=False):
    ok = True

    def say(message):
        if not quiet:
            print(message)

    # tkinter ليس حزمة pip — يأتي من python3-tk في التوزيعة.
    try:
        import tkinter
        tk_version = getattr(tkinter, "TkVersion", "")
        say("  ✓ Tkinter %s" % tk_version)
    except Exception as exc:
        ok = False
        say("  ✗ Tkinter — %s: %s" % (type(exc).__name__, exc))
        say("       ثبّت: sudo apt install python3-tk")

    for dist_name, module_name, minimum, maximum in PACKAGES:
        try:
            module = importlib.import_module(module_name)
        except Exception as exc:
            ok = False
            say("  ✗ %s — %s: %s" % (dist_name, type(exc).__name__, exc))
            continue

        version = installed_version(dist_name, module)
        if not version:
            ok = False
            say("  ✗ %s — تعذر تحديد الإصدار" % dist_name)
            continue

        current = version_tuple(version)
        if current >= version_tuple(minimum) and current < version_tuple(maximum):
            say("  ✓ %s %s" % (dist_name, version))
        else:
            ok = False
            say("  ✗ %s %s — المطلوب >=%s وأقل من %s" %
                (dist_name, version, minimum, maximum))

    # libraqm اختياري: غيابه لا يمنع التشغيل (يوجد تشكيل يدوي).
    try:
        from PIL import features
        if features.check("raqm"):
            say("  ✓ دعم العربية في Pillow (libraqm): مفعّل")
        else:
            say("  • libraqm غير مفعّل — سيُستخدم التشكيل اليدوي (يعمل)")
    except Exception:
        pass

    return ok


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    quiet = "--quiet" in args or "-q" in args
    ok = check_dependencies(quiet=quiet)
    if not ok and not quiet:
        print()
        print("شغّل التجهيز: bash setup.sh")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
