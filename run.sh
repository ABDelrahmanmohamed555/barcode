#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# run.sh — تشغيل نظام المنتجات على Linux
# ═══════════════════════════════════════════════════════════════════════════
# يعمل حتى لو لم يكن الملف قابلاً للتنفيذ:  bash run.sh
# لو المتطلبات ناقصة: يعرض رسالة ويقترح/يشغّل setup.sh.
# ═══════════════════════════════════════════════════════════════════════════
set -u

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR" 2>/dev/null || {
    echo "تعذر الدخول إلى مجلد المشروع: $DIR" >&2
    exit 1
}

# تشغيل واجهة رسومية بـ sudo يسبب مشاكل في اتصال X وتركيز النوافذ،
# كما يجعل الملفات التي ينشئها البرنامج مملوكة لـ root.
if [ "$(id -u 2>/dev/null || echo 1)" -eq 0 ]; then
    echo ""
    echo "خطأ: لا تشغّل البرنامج باستخدام sudo." >&2
    echo "افتح Terminal عادي (بدون sudo) ونفّذ:" >&2
    echo "    cd \"$DIR\" && bash run.sh" >&2
    echo "" >&2
    echo "ولو كنت شغّلته بـ sudo قبل كده، أصلح ملكية الملفات مرة واحدة:" >&2
    echo "    sudo chown -R \"\$USER:\$USER\" \"$DIR\"" >&2
    exit 1
fi

export PYTHONUTF8=1
export PYTHONIOENCODING=utf-8

LOG_DIR="$DIR/reports"
mkdir -p "$LOG_DIR" 2>/dev/null || true
if [ -d "$LOG_DIR" ] && [ -w "$LOG_DIR" ]; then
    LOG_FILE="$LOG_DIR/launcher.log"
else
    LOG_FILE="/dev/null"
fi

log_line() {
    printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S' 2>/dev/null || echo '----')" "$*" >>"$LOG_FILE" 2>/dev/null || true
}

log_line "--- تشغيل جديد ---"

# ─── اختيار بايثون ───────────────────────────────────────────────────────
PY=""
if [ -x "$DIR/.venv/bin/python" ] && "$DIR/.venv/bin/python" -c 'import sys' >/dev/null 2>&1; then
    PY="$DIR/.venv/bin/python"
elif [ -x "$DIR/venv/bin/python" ] && "$DIR/venv/bin/python" -c 'import sys' >/dev/null 2>&1; then
    PY="$DIR/venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
fi

if [ -z "$PY" ]; then
    echo ""
    echo "خطأ: python3 غير مثبت." >&2
    echo "نفّذ: sudo apt install python3 python3-venv python3-tk" >&2
    echo "ثم:  bash setup.sh" >&2
    log_line "فشل: python3 غير موجود"
    exit 1
fi

PYVER="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo "0.0")"
PY_MAJOR="${PYVER%%.*}"
PY_MINOR="${PYVER#*.}"
if [ "$PY_MAJOR" -lt 3 ] 2>/dev/null || { [ "$PY_MAJOR" -eq 3 ] 2>/dev/null && [ "$PY_MINOR" -lt 9 ] 2>/dev/null; }; then
    echo ""
    echo "خطأ: البرنامج يحتاج Python 3.9+ (الموجود: $PYVER)" >&2
    echo "نفّذ: bash setup.sh" >&2
    log_line "فشل: Python قديم $PYVER"
    exit 1
fi

log_line "Python: $PY ($PYVER)"

# ─── فحص المكتبات ────────────────────────────────────────────────────────
deps_ok() {
    if [ -f "$DIR/deps_check.py" ]; then
        "$PY" "$DIR/deps_check.py" --quiet >/dev/null 2>&1
    else
        # توافق احتياطي لو نسخة قديمة من المشروع لا تحتوي deps_check.py
        "$PY" -c 'import tkinter, customtkinter, PIL, barcode, qrcode, arabic_reshaper, bidi' >/dev/null 2>&1
    fi
}

launch_setup_terminal() {
    local terminal launcher
    [ -f "$DIR/setup-desktop.sh" ] || return 1

    # نستخدم ملفاً مؤقتاً بلا مسافات في مساره حتى تعمل كل الطرفيات
    # المختلفة (xfce4-terminal / mate-terminal / xterm) بدون مشاكل اقتباس.
    launcher="$(mktemp "${TMPDIR:-/tmp}/prot-setup-XXXXXX.sh" 2>/dev/null)" || return 1
    {
        printf '#!/usr/bin/env bash\n'
        printf 'exec bash %q\n' "$DIR/setup-desktop.sh"
    } >"$launcher" || {
        rm -f "$launcher"
        return 1
    }
    chmod +x "$launcher" 2>/dev/null || true

    for terminal in gnome-terminal konsole xfce4-terminal mate-terminal x-terminal-emulator xterm; do
        command -v "$terminal" >/dev/null 2>&1 || continue
        log_line "فتح نافذة طرفية للتجهيز باستخدام $terminal"
        case "$terminal" in
            gnome-terminal)
                "$terminal" -- "$launcher" >/dev/null 2>&1 &
                ;;
            *)
                "$terminal" -e "$launcher" >/dev/null 2>&1 &
                ;;
        esac
        return 0
    done

    rm -f "$launcher"
    return 1
}

show_gui_error() {
    local message="$1"
    if command -v zenity >/dev/null 2>&1; then
        zenity --error --title="نظام المنتجات" --text="$message" >/dev/null 2>&1 || true
    elif command -v kdialog >/dev/null 2>&1; then
        kdialog --error "$message" >/dev/null 2>&1 || true
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send "نظام المنتجات" "$message" >/dev/null 2>&1 || true
    fi
}

if ! deps_ok; then
    log_line "المكتبات ناقصة — محاولة تجهيز"
    if [ -t 0 ] && [ -t 1 ]; then
        echo ""
        echo "المكتبات المطلوبة غير مثبتة (أو ناقصة/إصدارها غير متوافق)."
        echo "سيتم تشغيل setup.sh لتجهيزها."
        echo ""
        printf 'هل تريد المتابعة؟ [Y/n] '
        read -r answer || answer=""
        case "${answer:-}" in
            n|N|no|NO|لا) echo "شغّل أولاً: bash setup.sh"; exit 1 ;;
        esac
        if ! bash "$DIR/setup.sh"; then
            echo ""
            echo "لم يكتمل التجهيز — راجع الرسائل بالأعلى." >&2
            exit 1
        fi
        if [ -x "$DIR/.venv/bin/python" ]; then
            PY="$DIR/.venv/bin/python"
        fi
        if ! deps_ok; then
            echo ""
            echo "ما زالت المكتبات ناقصة بعد التجهيز — راجع: bash check.sh" >&2
            exit 1
        fi
    else
        # تشغيل من اختصار سطح المكتب: نفتح Terminal للتجهيز إن أمكن
        if launch_setup_terminal; then
            exit 0
        fi
        show_gui_error "المتطلبات غير مثبتة.
شغّل التجهيز مرة واحدة من Terminal:
bash setup.sh

ثم شغّل البرنامج من جديد."
        log_line "فشل: مكتبات ناقصة ولا توجد نافذة طرفية"
        exit 1
    fi
fi

# ─── التأكد من وجود واجهة رسومية ─────────────────────────────────────────
if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ]; then
    echo ""
    echo "خطأ: لا توجد واجهة رسومية (DISPLAY / WAYLAND_DISPLAY)." >&2
    echo "شغّل البرنامج من داخل جلسة سطح المكتب وليس من SSH فقط." >&2
    show_gui_error "لا توجد واجهة رسومية.
شغّل البرنامج من داخل جلسة سطح المكتب."
    log_line "فشل: لا توجد واجهة رسومية"
    exit 1
fi

# ─── تشغيل البرنامج ──────────────────────────────────────────────────────
log_line "بدء البرنامج: $PY $DIR/run.py $*"
if [ -t 2 ]; then
    exec "$PY" "$DIR/run.py" "$@"
else
    # تشغيل من اختصار سطح المكتب: نحفظ أي أخطاء في reports/launcher.log
    exec "$PY" "$DIR/run.py" "$@" >>"$LOG_FILE" 2>&1
fi
