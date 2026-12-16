# -*- coding: utf-8 -*-
"""Cross-platform printing for barcode/label images.

Supports:
  * USB thermal printers exposed as /dev/usb/lp* (ESC/POS raster)
  * network thermal printers (host:port, ESC/POS)
  * CUPS printers via the ``lp`` command
  * Windows printers via pywin32 when available

The module is deliberately fault tolerant: a missing printer must never stop
the application from opening.
"""

import glob
import json
import os
import platform
import shutil
import socket
import subprocess
import tempfile
import time

from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "assets", "sticker_config.json")
_IS_WINDOWS = platform.system().lower().startswith("win")


def _load_config():
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _print_cfg():
    cfg = _load_config().get("print", {})
    return cfg if isinstance(cfg, dict) else {}


def _is_network(cfg):
    return (str(cfg.get("transport", "")).strip().lower() == "network"
            and str(cfg.get("printer_host", "")).strip())


def find_printer():
    """Return a device path, host:port or CUPS/Windows printer name."""
    cfg = _print_cfg()

    if _is_network(cfg):
        host = str(cfg.get("printer_host", "")).strip()
        port = str(cfg.get("printer_port", 9100) or 9100).strip()
        return f"{host}:{port}"

    if _IS_WINDOWS:
        try:
            import win32print  # type: ignore
            try:
                name = win32print.GetDefaultPrinter()
            except Exception:
                name = None
            if name:
                return name
            printers = win32print.EnumPrinters(
                win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
            for entry in printers:
                if len(entry) > 2 and entry[2]:
                    return entry[2]
        except Exception:
            return None
        return None

    devices = sorted(glob.glob("/dev/usb/lp*"))
    if devices:
        return devices[0]

    # CUPS fallback
    try:
        result = subprocess.run(
            ["lpstat", "-p", "-d"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        text = (result.stdout or "") + "\n" + (result.stderr or "")
        default = None
        printers = []
        for line in text.splitlines():
            line = line.strip()
            if line.lower().startswith("system default destination:"):
                default = line.split(":", 1)[1].strip()
            elif line.startswith("printer "):
                parts = line.split()
                if len(parts) > 1:
                    printers.append(parts[1])
        if default:
            return default
        if printers:
            return printers[0]
    except Exception:
        pass
    return None


def printer_available():
    try:
        return find_printer() is not None
    except Exception:
        return False


def _prepare_image(img, cfg):
    if not isinstance(img, Image.Image):
        raise TypeError("print_pil_image expects a PIL image")
    image = img.convert("RGB")
    try:
        if bool(cfg.get("mirror", False)):
            from PIL import ImageOps
            image = ImageOps.mirror(image)
        if bool(cfg.get("rotate180", False)):
            image = image.rotate(180)
    except Exception:
        pass
    try:
        max_width = int(cfg.get("printer_width_dots", 384) or 384)
    except Exception:
        max_width = 384
    if max_width > 0 and image.width > max_width:
        height = max(1, int(round(image.height * max_width / image.width)))
        image = image.resize((max_width, height), Image.LANCZOS)
    return image


def _to_escpos(image, feed_lines=4):
    """Convert a PIL image to an ESC/POS GS v 0 raster job."""
    mono = image.convert("L").point(lambda p: 0 if p < 160 else 255, mode="1")
    width, height = mono.size
    width_bytes = (width + 7) // 8
    # PIL's mode "1" uses byte-aligned rows, exactly what GS v 0 expects.
    payload = mono.tobytes()
    header = b"\x1b@"  # initialize
    header += b"\x1dv0\x00"  # GS v 0, m = 0
    header += bytes((
        width_bytes & 0xFF,
        (width_bytes >> 8) & 0xFF,
        height & 0xFF,
        (height >> 8) & 0xFF,
    ))
    return header + payload + b"\n" * max(1, int(feed_lines))


def _print_failed(message):
    return False, message


def _send_usb(image, device, copies, cfg):
    if not os.access(device, os.W_OK):
        return _print_failed(
            "لا توجد صلاحية للوصول للطابعة — نفّذ: "
            "sudo usermod -aG lp $USER ثم سجّل الخروج والدخول"
        )
    try:
        delay = max(0.0, float(cfg.get("inter_copy_delay_ms", 800)) / 1000.0)
    except Exception:
        delay = 0.8
    try:
        for index in range(max(1, int(copies))):
            with open(device, "wb", buffering=0) as fh:
                fh.write(_to_escpos(image))
                try:
                    os.fsync(fh.fileno())
                except Exception:
                    pass
            if index + 1 < copies and delay:
                time.sleep(delay)
        return True, "تم إرسال الباركود للطابعة"
    except PermissionError:
        return _print_failed(
            "صلاحية الطابعة مرفوضة — أضف المستخدم لمجموعة lp: "
            "sudo usermod -aG lp $USER ثم سجّل الخروج والدخول"
        )
    except OSError as exc:
        return _print_failed(
            f"تعذر الكتابة على الطابعة ({exc}) — تأكد من توصيل الكابل"
        )


def _send_network(image, target, copies, cfg):
    try:
        host, _, port_text = target.rpartition(":")
        port = int(port_text or 9100)
    except Exception:
        return _print_failed("عنوان الطابعة الشبكية غير صحيح")

    try:
        delay = max(0.0, float(cfg.get("inter_copy_delay_ms", 800)) / 1000.0)
    except Exception:
        delay = 0.8
    job = _to_escpos(image)
    try:
        with socket.create_connection((host, port), timeout=8) as sock:
            for index in range(max(1, int(copies))):
                sock.sendall(job)
                if index + 1 < copies and delay:
                    time.sleep(delay)
        return True, f"تم إرسال الباركود إلى {host}:{port}"
    except Exception as exc:
        return _print_failed(f"تعذر الاتصال بالطابعة الشبكية: {exc}")


def _save_temp_png(image):
    fd, path = tempfile.mkstemp(prefix="prot_print_", suffix=".png")
    os.close(fd)
    image.save(path, "PNG")
    return path


def _send_cups(image, printer_name, copies):
    lp = shutil.which("lp")
    if not lp:
        return _print_failed(
            "أمر lp غير مثبت — ثبّت CUPS: sudo apt install cups-client"
        )
    path = _save_temp_png(image)
    try:
        cmd = [lp]
        if printer_name:
            cmd += ["-d", str(printer_name)]
        if int(copies) > 1:
            cmd += ["-n", str(int(copies))]
        cmd.append(path)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return True, "تم إرسال الباركود إلى الطابعة (CUPS)"
        return _print_failed(
            f"فشلت الطباعة عبر CUPS: {(result.stderr or result.stdout).strip()}"
        )
    except Exception as exc:
        return _print_failed(f"فشلت الطباعة عبر CUPS: {exc}")
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def _send_windows(image, printer_name, copies):
    path = _save_temp_png(image)
    try:
        import win32print  # type: ignore
        name = printer_name or win32print.GetDefaultPrinter()
        for _ in range(max(1, int(copies))):
            handle = win32print.OpenPrinter(name)
            try:
                win32print.StartDocPrinter(handle, 1, ("prot barcode", None, "RAW"))
                try:
                    win32print.StartPagePrinter(handle)
                    win32print.WritePrinter(handle, _to_escpos(image))
                    win32print.EndPagePrinter(handle)
                finally:
                    win32print.EndDocPrinter(handle)
            finally:
                win32print.ClosePrinter(handle)
        return True, "تم إرسال الباركود للطابعة"
    except ImportError:
        return _print_failed(
            "الطباعة المباشرة تحتاج pywin32 — نفّذ: pip install pywin32 "
            "أو استخدم طابعة شبكة"
        )
    except Exception as exc:
        return _print_failed(f"فشلت الطباعة: {exc}")
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


def print_pil_image(img, copies=1, printer=None):
    """Send *img* to the configured printer. Returns ``(ok, message)``."""
    cfg = _print_cfg()
    try:
        image = _prepare_image(img, cfg)
    except Exception as exc:
        return _print_failed(f"صورة الطباعة غير صحيحة: {exc}")

    target = printer or find_printer()
    if not target:
        return _print_failed(
            "الطابعة غير متصلة — تأكد من كابل USB أو من إعدادات الطابعة"
        )

    if _IS_WINDOWS:
        return _send_windows(image, target, copies)
    if str(target).startswith("/dev/"):
        return _send_usb(image, target, copies, cfg)
    if _is_network(cfg) and ":" in str(target) and not os.path.exists(target):
        return _send_network(image, str(target), copies, cfg)
    return _send_cups(image, target, copies)


if __name__ == "__main__":
    print("printer:", find_printer())
