#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# check.sh — فحص نظام المنتجات: إيه الموجود وإيه الناقص؟
# ═══════════════════════════════════════════════════════════════════════════
# الاستخدام:
#   bash check.sh              تقرير كامل
#   bash check.sh --quiet      بدون طباعة (للأوامر الأخرى — يعتمد على كود الخروج)
#   bash check.sh --no-color   بدون ألوان
#
# كود الخروج:
#   0 = الأساسيات جاهزة (يمكن تشغيل البرنامج)
#   1 = يوجد عنصر أساسي ناقص (شغّل setup.sh)
# ═══════════════════════════════════════════════════════════════════════════

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR" 2>/dev/null || {
    echo "تعذر الدخول إلى مجلد المشروع: $DIR" >&2
    exit 1
}

CURRENT_USER="$(id -un 2>/dev/null || echo "${USER:-unknown}")"

QUIET=0
USE_COLOR=1

for arg in "$@"; do
    case "$arg" in
        --quiet|-q) QUIET=1 ;;
        --no-color) USE_COLOR=0 ;;
        --help|-h)
            echo "الاستخدام: bash check.sh [--quiet] [--no-color]"
            echo "يفحص النظام والمكتبات، ويوضح الموجود والناقص."
            exit 0
            ;;
        *)
            echo "خيار غير معروف: $arg" >&2
            echo "الاستخدام: bash check.sh [--quiet] [--no-color]" >&2
            exit 2
            ;;
    esac
done

if [ "$USE_COLOR" -eq 1 ] && [ -t 1 ] && [ -z "${NO_COLOR:-}" ]; then
    C_RESET=$'\033[0m'
    C_OK=$'\033[1;32m'
    C_BAD=$'\033[1;31m'
    C_WARN=$'\033[1;33m'
    C_HEAD=$'\033[1;36m'
    C_DIM=$'\033[2m'
else
    C_RESET=""
    C_OK=""
    C_BAD=""
    C_WARN=""
    C_HEAD=""
    C_DIM=""
fi

OK="✓"
BAD="✗"
WARN="⚠"

CORE_OK=1
CORE_MISSING=0
WARN_COUNT=0
MISSING_LIST=()

section() {
    [ "$QUIET" -eq 1 ] && return 0
    printf '\n%s%s%s\n' "$C_HEAD" "$*" "$C_RESET"
}

pass() {
    [ "$QUIET" -eq 1 ] && return 0
    printf '  %s%s%s %s\n' "$C_OK" "$OK" "$C_RESET" "$*"
}

fail() {
    CORE_OK=0
    CORE_MISSING=$((CORE_MISSING + 1))
    MISSING_LIST+=("$*")
    [ "$QUIET" -eq 1 ] && return 0
    printf '  %s%s%s %s\n' "$C_BAD" "$BAD" "$C_RESET" "$*"
}

warn() {
    WARN_COUNT=$((WARN_COUNT + 1))
    [ "$QUIET" -eq 1 ] && return 0
    printf '  %s%s%s %s\n' "$C_WARN" "$WARN" "$C_RESET" "$*"
}

info() {
    [ "$QUIET" -eq 1 ] && return 0
    printf '  %s•%s %s\n' "$C_DIM" "$C_RESET" "$*"
}

find_python() {
    local candidate version major minor
    for candidate in python3 python3.12 python3.11 python3.10 python3.9 python3.13 python3.14; do
        command -v "$candidate" >/dev/null 2>&1 || continue
        version=$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null) || continue
        major=${version%%.*}
        minor=${version#*.}
        if [ "$major" -eq 3 ] 2>/dev/null && [ "$minor" -ge 9 ] 2>/dev/null; then
            printf '%s\n' "$candidate"
            return 0
        fi
    done
    return 1
}

desktop_dir() {
    local d=""
    if command -v xdg-user-dir >/dev/null 2>&1; then
        d="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
    fi
    if [ -z "$d" ] || [ "$d" = "$HOME" ]; then
        for candidate in "$HOME/Desktop" "$HOME/سطح المكتب" "$HOME/سطح-المكتب"; do
            if [ -d "$candidate" ]; then
                d="$candidate"
                break
            fi
        done
    fi
    [ -n "$d" ] || d="$HOME/Desktop"
    printf '%s\n' "$d"
}

if [ "$QUIET" -eq 0 ]; then
    cat <<'BANNER'
╔═══════════════════════════════════════════════════════════════╗
║        فحص نظام المنتجات — الموجود والناقص                    ║
╚═══════════════════════════════════════════════════════════════╝
BANNER
fi

# ─── 1) النظام والجهاز ────────────────────────────────────────────────────
section "1) النظام والجهاز"

DISTRO_NAME="Linux"
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    DISTRO_NAME="${PRETTY_NAME:-${NAME:-Linux}}"
fi
ARCH="$(uname -m 2>/dev/null || echo unknown)"
KERNEL="$(uname -r 2>/dev/null || echo unknown)"
pass "النظام: $DISTRO_NAME ($ARCH) — نواة $KERNEL"

if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
    warn "المعمارية $ARCH — المشروع مُختبر على 64-bit (x86_64). يفضل توزيعة 64-bit."
fi

if command -v apt-get >/dev/null 2>&1; then
    pass "مدير الحزم: apt (مدعوم — Mint/Ubuntu/Debian)"
else
    warn "مدير الحزم apt غير موجود — setup.sh يدعم Mint/Ubuntu/Debian تلقائياً"
fi

CPU_MODEL=""
CPU_FLAGS=""
if [ -r /proc/cpuinfo ]; then
    CPU_MODEL="$(awk -F': ' '/^model name/{print $2; exit}' /proc/cpuinfo)"
    CPU_FLAGS="$(awk -F': ' '/^flags/{print $2; exit}' /proc/cpuinfo)"
    CPU_CORES="$(awk '/^processor[[:space:]]*:/{n++} END{print n+0}' /proc/cpuinfo)"
    pass "المعالج: ${CPU_MODEL:-غير معروف} (${CPU_CORES:-?} نواة)"
    if [ -n "$CPU_FLAGS" ]; then
        if [[ " $CPU_FLAGS " != *" avx "* ]]; then
            info "المعالج لا يدعم AVX — غير مطلوب، وكل المكتبات المختارة متوافقة مع Core 2 Duo"
        fi
        if [[ " $CPU_FLAGS " != *" sse4_2 "* ]]; then
            info "المعالج لا يدعم SSE4.2 — غير مطلوب لتشغيل البرنامج"
        fi
        if [[ " $CPU_FLAGS " != *" lm "* ]]; then
            warn "المعالج يبدو 32-bit — يفضل نسخة 64-bit"
        fi
    fi
else
    warn "تعذر قراءة /proc/cpuinfo"
fi

MEM_TOTAL_KB="$(awk '/^MemTotal:/{print $2; exit}' /proc/meminfo 2>/dev/null || echo 0)"
MEM_TOTAL_KB="${MEM_TOTAL_KB:-0}"
MEM_GB="$(awk -v kb="$MEM_TOTAL_KB" 'BEGIN{printf "%.1f", kb/1024/1024}')"
if [ "$MEM_TOTAL_KB" -lt 1900000 ] 2>/dev/null; then
    warn "الذاكرة: ${MEM_GB} GB — الحد الأدنى المقترح 2 GB"
else
    pass "الذاكرة: ${MEM_GB} GB"
fi

SWAP_KB="$(awk '/^SwapTotal:/{print $2; exit}' /proc/meminfo 2>/dev/null || echo 0)"
if [ "${SWAP_KB:-0}" -eq 0 ] 2>/dev/null && [ "$MEM_TOTAL_KB" -lt 3800000 ] 2>/dev/null; then
    info "لا يوجد Swap — يفضل إضافة 2 GB Swap على الأجهزة القديمة"
fi

DISK_AVAIL_KB="$(df -Pk "$DIR" 2>/dev/null | awk 'NR==2{print $4; exit}')"
DISK_AVAIL_KB="${DISK_AVAIL_KB:-0}"
if [ "$DISK_AVAIL_KB" -gt 0 ] 2>/dev/null; then
    DISK_AVAIL_GB="$(awk -v kb="$DISK_AVAIL_KB" 'BEGIN{printf "%.1f", kb/1024/1024}')"
    if [ "$DISK_AVAIL_KB" -lt 1048576 ] 2>/dev/null; then
        warn "المساحة الحرة: ${DISK_AVAIL_GB} GB — يفضل 2 GB على الأقل"
    else
        pass "المساحة الحرة: ${DISK_AVAIL_GB} GB"
    fi
fi

if [ -n "${DISPLAY:-}" ] || [ -n "${WAYLAND_DISPLAY:-}" ]; then
    pass "جلسة رسومية: ${XDG_CURRENT_DESKTOP:-غير معروفة} (${DISPLAY:-$WAYLAND_DISPLAY})"
else
    warn "لا توجد جلسة رسومية الآن (DISPLAY/WAYLAND_DISPLAY) — شغّل البرنامج من سطح المكتب"
fi

if command -v sudo >/dev/null 2>&1 || [ "$(id -u)" -eq 0 ]; then
    pass "صلاحيات التثبيت: sudo/root متوفر"
else
    warn "sudo غير متوفر — ستحتاج صلاحيات المدير لتثبيت الحزم"
fi

# ─── 2) بايثون وأدواته ────────────────────────────────────────────────────
section "2) بايثون وأدواته"

PY_BIN="$(find_python 2>/dev/null || true)"
PY_VER=""
if [ -n "$PY_BIN" ]; then
    PY_VER="$("$PY_BIN" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || echo "?")"
    pass "Python: $PY_VER ($PY_BIN)"
else
    fail "Python 3.9+ غير موجود"
    for candidate in python3 python3.12 python3.11 python3.10 python3.9 python3.13 python3.14; do
        if command -v "$candidate" >/dev/null 2>&1; then
            v="$("$candidate" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo "?")"
            info "$candidate = $v (أقدم من 3.9)"
        fi
    done
fi

if [ -n "$PY_BIN" ]; then
    TK_VER="$("$PY_BIN" -c 'import tkinter; print(tkinter.TkVersion)' 2>/dev/null || true)"
    if [ -n "$TK_VER" ]; then
        pass "Tkinter: Tk $TK_VER (الواجهة الرسومية)"
    else
        fail "Tkinter غير مثبت — ثبّت: sudo apt install python3-tk"
    fi

    if "$PY_BIN" -c 'import venv' >/dev/null 2>&1; then
        pass "وحدة venv: متوفرة"
    else
        fail "وحدة venv غير متوفرة — ثبّت: sudo apt install python3-venv"
    fi

    if "$PY_BIN" -c 'import ensurepip' >/dev/null 2>&1; then
        pass "ensurepip: متوفر (لتجهيز pip داخل البيئة)"
    else
        fail "ensurepip غير متوفر — ثبّت: sudo apt install python3-venv"
    fi

    if "$PY_BIN" -m pip --version >/dev/null 2>&1; then
        pass "pip النظام: $("$PY_BIN" -m pip --version 2>/dev/null | cut -d' ' -f1-2)"
    else
        info "pip النظام غير موجود — لا مشكلة، pip سيُنشأ داخل .venv"
    fi
fi

# ─── 3) بيئة المشروع والمكتبات ───────────────────────────────────────────
section "3) بيئة المشروع (.venv) ومكتبات بايثون"

VENV_PY="$DIR/.venv/bin/python"
VENV_OK=0

if [ -x "$VENV_PY" ] && "$VENV_PY" -c 'import sys' >/dev/null 2>&1; then
    VENV_VER="$("$VENV_PY" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null || echo "?")"
    VENV_MAJOR="${VENV_VER%%.*}"
    VENV_REST="${VENV_VER#*.}"
    VENV_MINOR="${VENV_REST%%.*}"
    if [ "$VENV_MAJOR" -eq 3 ] 2>/dev/null && [ "$VENV_MINOR" -ge 9 ] 2>/dev/null; then
        VENV_OK=1
        pass "البيئة .venv تعمل — Python $VENV_VER"
    else
        fail "البيئة .venv قديمة (Python $VENV_VER) — تحتاج 3.9+"
    fi
else
    fail "البيئة .venv غير موجودة أو تالفة — شغّل: bash setup.sh"
fi

if [ "$VENV_OK" -eq 1 ]; then
    if [ -f "$DIR/deps_check.py" ]; then
        DEPS_ARGS=()
        if [ "$QUIET" -eq 1 ]; then
            DEPS_ARGS+=(--quiet)
        fi
        if "$VENV_PY" "$DIR/deps_check.py" "${DEPS_ARGS[@]}"; then
            pass "كل مكتبات بايثون موجودة وبإصدارات متوافقة"
        else
            fail "مكتبات بايثون ناقصة أو إصداراتها غير متوافقة — شغّل: bash setup.sh"
        fi
    else
        fail "ملف deps_check.py مفقود — شغّل: bash setup.sh"
    fi
fi

# ─── 4) ملفات المشروع والخطوط ────────────────────────────────────────────
section "4) ملفات المشروع والخطوط"

for required_file in run.py main.py login.py deps_check.py requirements.txt icon.png; do
    if [ -f "$DIR/$required_file" ]; then
        pass "ملف $required_file"
    else
        fail "ملف مفقود: $required_file"
    fi
done

for required_dir in db assets assets/fonts; do
    if [ -d "$DIR/$required_dir" ]; then
        pass "مجلد $required_dir"
    else
        fail "مجلد مفقود: $required_dir"
    fi
done

# مجلد الباركود قد لا يُنسخ لأنه فارغ — البرنامج ينشئه تلقائياً.
if [ -d "$DIR/assets/barcodes" ]; then
    pass "مجلد assets/barcodes"
else
    info "مجلد assets/barcodes غير موجود — سيُنشأ تلقائياً عند أول باركود"
fi

if [ -f "$DIR/assets/sticker_config.json" ]; then
    pass "إعدادات الستيكر: assets/sticker_config.json"
else
    warn "ملف assets/sticker_config.json غير موجود — سيستخدم البرنامج المقاس الافتراضي"
fi

if [ -f "$DIR/db/products.db" ]; then
    DB_SIZE="$(du -h "$DIR/db/products.db" 2>/dev/null | awk '{print $1}')"
    pass "قاعدة البيانات: db/products.db (${DB_SIZE:-?})"
    if [ -n "$PY_BIN" ]; then
        DB_CHECK="$("$PY_BIN" - <<'PY' 2>/dev/null
import sqlite3
try:
    conn = sqlite3.connect("db/products.db")
    result = conn.execute("PRAGMA quick_check").fetchone()
    conn.close()
    print(result[0] if result else "unknown")
except Exception as exc:
    print("ERR: %s" % exc)
PY
)"
        if [ "$DB_CHECK" = "ok" ]; then
            pass "سلامة قاعدة البيانات: سليمة"
        else
            warn "تعذر التأكد من قاعدة البيانات: ${DB_CHECK:-غير معروف}"
        fi
    fi
else
    info "قاعدة البيانات غير موجودة — ستُنشأ تلقائياً عند أول تشغيل"
fi

if [ -w "$DIR" ]; then
    pass "مجلد المشروع قابل للكتابة"
else
    fail "مجلد المشروع غير قابل للكتابة — نفّذ: sudo chown -R \"$CURRENT_USER\" \"$DIR\""
fi

if [ -f "$DIR/assets/fonts/Cairo.ttf" ] && [ -f "$DIR/assets/fonts/Tajawal-Regular.ttf" ]; then
    pass "خطوط المشروع العربية موجودة (Cairo / Tajawal / DejaVu)"
else
    warn "بعض خطوط المشروع غير موجودة — العربي قد يظهر بشكل أقل جودة"
fi

FONT_DEST="$HOME/.local/share/fonts/prot-barcode"
if [ -f "$FONT_DEST/Cairo.ttf" ]; then
    pass "الخطوط مثبتة للمستخدم الحالي"
else
    warn "الخطوط غير مثبتة للمستخدم — setup.sh سيثبتها تلقائياً"
fi

if command -v fc-cache >/dev/null 2>&1; then
    pass "fontconfig/fc-cache متوفر"
else
    warn "fontconfig غير متوفر — قد لا تظهر الخطوط بشكل صحيح"
fi

# ─── 5) الطابعة والاختصارات ─────────────────────────────────────────────
section "5) الطابعة والاختصارات (اختياري)"

USB_PRINTERS=(/dev/usb/lp*)
if [ -e "${USB_PRINTERS[0]}" ]; then
    for device in "${USB_PRINTERS[@]}"; do
        [ -e "$device" ] || continue
        if [ -w "$device" ]; then
            pass "طابعة USB: $device (قابلة للكتابة)"
        else
            warn "طابعة USB: $device — لا توجد صلاحية. نفّذ: sudo usermod -aG lp \"$CURRENT_USER\" ثم أعد تسجيل الدخول"
        fi
    done
else
    info "لا توجد طابعة USB على /dev/usb/lp* — اختياري"
fi

if command -v lpstat >/dev/null 2>&1; then
    CUPS_DEFAULT="$(lpstat -d 2>/dev/null | sed -n 's/^system default destination:[[:space:]]*//p' | head -1)"
    if [ -n "$CUPS_DEFAULT" ]; then
        pass "طابعة CUPS الافتراضية: $CUPS_DEFAULT"
    else
        info "CUPS مثبت لكن لا توجد طابعة افتراضية"
    fi
else
    info "cups-client غير مثبت — الطباعة المباشرة عبر USB لا تحتاجه"
fi

if [[ " $(id -nG "$CURRENT_USER" 2>/dev/null) " == *" lp "* ]]; then
    pass "المستخدم $CURRENT_USER عضو في مجموعة lp"
else
    info "المستخدم $CURRENT_USER ليس في مجموعة lp — مطلوب فقط لطابعة USB مباشرة"
fi

DESKTOP_DIR="$(desktop_dir)"
if [ -f "$DESKTOP_DIR/prot-run.desktop" ]; then
    pass "اختصار التشغيل على سطح المكتب: $DESKTOP_DIR/prot-run.desktop"
else
    warn "اختصار التشغيل غير موجود على سطح المكتب — نفّذ: bash install-shortcuts.sh"
fi

if [ -f "$DESKTOP_DIR/prot-setup.desktop" ]; then
    pass "اختصار التجهيز على سطح المكتب"
else
    warn "اختصار التجهيز غير موجود — نفّذ: bash install-shortcuts.sh"
fi

if [ -f "$HOME/.local/share/applications/prot-barcode.desktop" ]; then
    pass "اختصار قائمة التطبيقات موجود"
else
    warn "اختصار قائمة التطبيقات غير موجود — نفّذ: bash install-shortcuts.sh"
fi

# ─── الخلاصة ─────────────────────────────────────────────────────────────
if [ "$QUIET" -eq 0 ]; then
    printf '\n%s───────────────────────────────────────────────────────────%s\n' "$C_DIM" "$C_RESET"
    if [ "$CORE_OK" -eq 1 ]; then
        printf '%s  النتيجة: الأساسيات جاهزة — يمكن تشغيل البرنامج ✓%s\n' "$C_OK" "$C_RESET"
        printf '  التشغيل: bash run.sh\n'
        printf '  أو من اختصار سطح المكتب: تشغيل نظام المنتجات\n'
    else
        printf '%s  النتيجة: النظام غير جاهز — %d عنصر أساسي ناقص%s\n' "$C_BAD" "$CORE_MISSING" "$C_RESET"
        for missing in "${MISSING_LIST[@]}"; do
            printf '  - %s\n' "$missing"
        done
        printf '\n  للتجهيز التلقائي: bash setup.sh\n'
    fi
    if [ "$WARN_COUNT" -gt 0 ]; then
        printf '  ملاحظات اختيارية: %d (راجع علامة ⚠ بالأعلى)\n' "$WARN_COUNT"
    fi
    printf '%s───────────────────────────────────────────────────────────%s\n' "$C_DIM" "$C_RESET"
fi

if [ "$CORE_OK" -eq 1 ]; then
    exit 0
fi
exit 1
