#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# setup.sh — تجهيز نظام المنتجات على Linux (Mint / Ubuntu / Debian)
# ═══════════════════════════════════════════════════════════════════════════
# يفعل الآتي بالترتيب:
#   1) يفحص النظام ويطبع الموجود والناقص (check.sh)
#   2) يثبت حزم النظام الناقصة فقط (python3-venv / python3-tk / fonts ...)
#   3) ينشئ بيئة .venv جديدة ويتجاهل أي بيئة قديمة تالفة
#   4) يثبت مكتبات بايثون (ويفضل ملفات wheel الجاهزة — بدون بناء من المصدر)
#   5) يثبت الخطوط العربية + ينشئ اختصارات سطح المكتب وقائمة التطبيقات
#
# الاستخدام:
#   bash setup.sh                 التجهيز الكامل
#   bash setup.sh --offline       استخدام مجلد wheels/ فقط بدون إنترنت
#   bash setup.sh --skip-system   تخطي تثبيت حزم النظام
#   bash setup.sh --skip-check    عدم طباعة تقرير الفحص
#   bash setup.sh --no-shortcuts  عدم إنشاء الاختصارات
# ═══════════════════════════════════════════════════════════════════════════
set -Eeuo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

CURRENT_USER="$(id -un 2>/dev/null || echo "${USER:-unknown}")"

SKIP_CHECK=0
SKIP_SYSTEM=0
OFFLINE=0
NO_SHORTCUTS=0

usage() {
    cat <<'EOF'
الاستخدام: bash setup.sh [خيارات]

  --offline       تثبيت مكتبات بايثون من مجلد wheels/ المحلي فقط
  --skip-system   عدم تثبيت/تحديث حزم النظام (apt)
  --skip-check    عدم طباعة تقرير الفحص في البداية
  --no-shortcuts  عدم إنشاء اختصارات سطح المكتب
  --help          عرض هذه الرسالة
EOF
}

for arg in "$@"; do
    case "$arg" in
        --offline) OFFLINE=1 ;;
        --skip-system) SKIP_SYSTEM=1 ;;
        --skip-check) SKIP_CHECK=1 ;;
        --no-shortcuts) NO_SHORTCUTS=1 ;;
        --help|-h) usage; exit 0 ;;
        *)
            echo "خيار غير معروف: $arg" >&2
            usage >&2
            exit 2
            ;;
    esac
done

on_error() {
    local code="${1:-1}"
    local line="${2:-?}"
    echo
    echo "حدث خطأ غير متوقع (رقم $code) في السطر $line." >&2
    echo "راجع الرسائل بالأعلى، أو شغّل: bash check.sh" >&2
    exit "$code"
}
trap 'on_error "$?" "$LINENO"' ERR

echo ""
echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║          تجهيز نظام المنتجات — Linux Mint / Ubuntu            ║"
echo "╚═══════════════════════════════════════════════════════════════╝"
echo ""

# ─── التحقق من النظام ────────────────────────────────────────────────────
if [ "$(uname -s 2>/dev/null || echo unknown)" != "Linux" ]; then
    echo "خطأ: هذا السكربت مخصص لنظام Linux فقط." >&2
    exit 1
fi

if [ ! -f "$DIR/run.py" ] || [ ! -f "$DIR/run.sh" ] || \
   [ ! -f "$DIR/requirements.txt" ] || [ ! -f "$DIR/deps_check.py" ]; then
    echo "خطأ: هذا ليس مجلد المشروع الصحيح (run.py / run.sh / requirements.txt / deps_check.py)." >&2
    echo "       مجلد المشروع: $DIR" >&2
    exit 1
fi

# تشغيل السكربت بـ sudo يجعل الملفات مملوكة لـ root — نعيد تشغيله كمستخدمك.
if [ "${EUID:-$(id -u)}" -eq 0 ]; then
    if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ]; then
        echo "==> أنت تشغّل السكربت بـ sudo. سيُعاد تشغيله كمستخدم $SUDO_USER ..."
        echo ""
        if command -v sudo >/dev/null 2>&1; then
            exec sudo -u "$SUDO_USER" -H -- bash "$DIR/setup.sh" "$@"
        else
            echo "خطأ: sudo غير متوفر لإعادة التشغيل كمستخدم عادي." >&2
            exit 1
        fi
    else
        echo "خطأ: لا تشغّل هذا السكربت كـ root مباشرة." >&2
        echo "       سجّل الدخول كمستخدم عادي ثم نفّذ: bash setup.sh" >&2
        echo "       السكربت سيطلب sudo تلقائياً عند تثبيت حزم النظام." >&2
        exit 1
    fi
fi

if [ ! -w "$DIR" ]; then
    echo "خطأ: مجلد المشروع غير قابل للكتابة للمستخدم $(id -un)." >&2
    echo "       نفّذ: sudo chown -R $(id -un):$(id -gn) \"$DIR\"" >&2
    exit 1
fi

# ─── فحص أولاً: إيه الموجود وإيه الناقص؟ ────────────────────────────────
if [ "$SKIP_CHECK" -eq 0 ] && [ -f "$DIR/check.sh" ]; then
    echo "==> الخطوة 1: فحص النظام قبل التجهيز ..."
    bash "$DIR/check.sh" || true
    echo ""
else
    echo "==> تخطي تقرير الفحص بناءً على الخيارات."
    echo ""
fi

# معلومات مختصرة للتشخيص
DISTRO_NAME="Linux"
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    DISTRO_NAME="${PRETTY_NAME:-${NAME:-Linux}}"
fi
echo "==> التوزيعة: $DISTRO_NAME"
echo "==> المعمارية: $(uname -m)"
echo "==> المعالج: $(awk -F': ' '/^model name/{print $2; exit}' /proc/cpuinfo 2>/dev/null || echo 'غير معروف')"
echo ""

# ─── دوال مساعدة ────────────────────────────────────────────────────────
as_root() {
    if [ "${EUID:-$(id -u)}" -eq 0 ]; then
        "$@"
    else
        sudo "$@"
    fi
}

require_sudo() {
    if [ "${EUID:-$(id -u)}" -ne 0 ]; then
        if ! command -v sudo >/dev/null 2>&1; then
            echo "خطأ: sudo غير موجود. شغّل السكربت بصلاحيات المدير أو ثبّت sudo." >&2
            exit 1
        fi
        echo "==> ستحتاج إدخال كلمة سر المدير مرة واحدة لتثبيت حزم النظام."
        sudo -v || {
            echo "خطأ: تعذر الحصول على صلاحيات sudo." >&2
            exit 1
        }
    fi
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

apt_install() {
    local packages=("$@")
    if [ "${#packages[@]}" -eq 0 ]; then
        return 0
    fi
    local package
    if ! as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "${packages[@]}"; then
        echo "==> تعذر تثبيت الحزم دفعة واحدة — نحاول واحدة واحدة ..."
        for package in "${packages[@]}"; do
            as_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$package" || \
                echo "    تخطي: $package (غير متوفر أو لا يوجد إنترنت)"
        done
    fi
}

# ─── Python 3.9+ ────────────────────────────────────────────────────────
PYTHON="$(find_python 2>/dev/null || true)"

if [ -z "$PYTHON" ] && [ "$SKIP_SYSTEM" -eq 0 ] && command -v apt-get >/dev/null 2>&1; then
    echo "==> Python 3.9+ غير موجود — محاولة تثبيت python3 ..."
    require_sudo
    as_root env DEBIAN_FRONTEND=noninteractive apt-get update || true
    apt_install python3 python3-venv python3-tk
    PYTHON="$(find_python 2>/dev/null || true)"
fi

if [ -z "$PYTHON" ]; then
    echo ""
    echo "خطأ: لم يتم العثور على Python 3.9 أو أحدث." >&2
    echo "       Linux Mint 21/22 و Ubuntu 22.04/24.04 يأتون بـ Python مناسب." >&2
    echo "       إذا كنت على Mint 20 / Ubuntu 20.04 (Python 3.8) فالأفضل ترقية النظام" >&2
    echo "       إلى Linux Mint 21.3 أو 22 (أخف وأسرع على Core 2 Duo)." >&2
    exit 1
fi

PYVER="$("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo "0.0")"
echo "==> Python المستخدم: $("$PYTHON" --version 2>&1) ← $PYTHON"
echo ""

# ─── حزم النظام الناقصة فقط ─────────────────────────────────────────────
PKGS=()

add_pkg() {
    PKGS+=("$1")
}

if ! "$PYTHON" -c 'import venv' >/dev/null 2>&1 || ! "$PYTHON" -c 'import ensurepip' >/dev/null 2>&1; then
    add_pkg "python3-venv"
    add_pkg "python${PYVER}-venv"
fi

if ! "$PYTHON" -c 'import tkinter' >/dev/null 2>&1; then
    add_pkg "python3-tk"
    add_pkg "python${PYVER}-tk"
fi

if ! command -v fc-cache >/dev/null 2>&1; then
    add_pkg "fontconfig"
fi

if ! command -v git >/dev/null 2>&1; then
    add_pkg "git"
fi

if ! command -v xdg-user-dir >/dev/null 2>&1; then
    add_pkg "xdg-user-dirs"
fi

if command -v dpkg >/dev/null 2>&1; then
    if ! dpkg -s fonts-dejavu-core >/dev/null 2>&1; then
        add_pkg "fonts-dejavu-core"
    fi
fi

# إزالة التكرار مع الحفاظ على الترتيب
if [ "${#PKGS[@]}" -gt 0 ]; then
    declare -A _seen_pkg=()
    _unique_pkgs=()
    for _pkg in "${PKGS[@]}"; do
        if [ -z "${_seen_pkg[$_pkg]:-}" ]; then
            _seen_pkg[$_pkg]=1
            _unique_pkgs+=("$_pkg")
        fi
    done
    PKGS=("${_unique_pkgs[@]}")
    unset _seen_pkg _unique_pkgs _pkg
fi

if [ "$SKIP_SYSTEM" -eq 1 ]; then
    echo "==> تخطي حزم النظام (--skip-system)."
    if [ "${#PKGS[@]}" -gt 0 ]; then
        echo "    الحزم التي كان سيتم تثبيتها: ${PKGS[*]}"
    fi
elif [ "${#PKGS[@]}" -gt 0 ]; then
    if command -v apt-get >/dev/null 2>&1; then
        require_sudo
        echo "==> الحزم الناقصة: ${PKGS[*]}"
        echo "    (سيتم تثبيت الناقص فقط — بدون حزم تطوير ثقيلة)"
        if ! as_root env DEBIAN_FRONTEND=noninteractive apt-get update; then
            echo "    تحذير: تعذر تحديث قوائم apt — قد يكون الإنترنت مقطوعاً."
        fi
        apt_install "${PKGS[@]}"
    else
        echo "==> تحذير: مدير الحزم apt غير موجود."
        echo "    ثبّت يدوياً: python3-venv python3-tk fontconfig git xdg-user-dirs"
        echo "    الحزم الناقصة: ${PKGS[*]}"
    fi
else
    echo "==> كل حزم النظام المطلوبة موجودة بالفعل."
fi

# التحقق بعد التثبيت
if ! "$PYTHON" -c 'import tkinter' >/dev/null 2>&1; then
    echo ""
    echo "خطأ: tkinter غير متوفر — الواجهة الرسومية لن تعمل." >&2
    echo "       نفّذ: sudo apt-get install python3-tk" >&2
    echo "       ثم أعد: bash setup.sh" >&2
    exit 1
fi

if ! "$PYTHON" -c 'import venv' >/dev/null 2>&1; then
    echo ""
    echo "خطأ: وحدة venv غير متوفرة." >&2
    echo "       نفّذ: sudo apt-get install python3-venv" >&2
    exit 1
fi

# ─── بيئة بايثون .venv ──────────────────────────────────────────────────
VENV_DIR="$DIR/.venv"
VENV_PY="$VENV_DIR/bin/python"
VENV_OK=0

if [ -x "$VENV_PY" ] && "$VENV_PY" -c 'import sys' >/dev/null 2>&1; then
    VENV_VER="$("$VENV_PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo "0.0")"
    VENV_MAJOR="${VENV_VER%%.*}"
    VENV_MINOR="${VENV_VER#*.}"
    if [ "$VENV_MAJOR" -eq 3 ] 2>/dev/null && [ "$VENV_MINOR" -ge 9 ] 2>/dev/null; then
        VENV_OK=1
    fi
fi

if [ "$VENV_OK" -eq 1 ] && ! "$VENV_PY" -m pip --version >/dev/null 2>&1; then
    echo "==> pip غير موجود داخل .venv — سيتم إعادة إنشاء البيئة."
    VENV_OK=0
fi

if [ "$VENV_OK" -eq 1 ]; then
    echo "==> البيئة .venv موجودة وتعمل — استخدامها."
else
    if [ -d "$VENV_DIR" ]; then
        echo "==> حذف .venv القديمة/التالفة (من جهاز آخر أو إصدار بايثون أقدم) ..."
        rm -rf "$VENV_DIR" || {
            echo "خطأ: تعذر حذف $VENV_DIR — تحقق من الصلاحيات." >&2
            exit 1
        }
    fi
    echo "==> إنشاء بيئة بايثون جديدة (.venv) ..."
    if ! "$PYTHON" -m venv "$VENV_DIR"; then
        echo "==> فشل إنشاء .venv — نحاول تثبيت python${PYVER}-venv ..."
        if command -v apt-get >/dev/null 2>&1; then
            require_sudo
            apt_install "python3-venv" "python${PYVER}-venv"
        fi
        rm -rf "$VENV_DIR"
        "$PYTHON" -m venv "$VENV_DIR" || {
            echo "خطأ: تعذر إنشاء بيئة بايثون." >&2
            echo "       جرّب: sudo apt-get install python3-venv" >&2
            exit 1
        }
    fi
fi

if [ ! -x "$VENV_PY" ]; then
    echo "خطأ: .venv غير صالحة بعد الإنشاء." >&2
    exit 1
fi

# ─── تثبيت مكتبات بايثون ────────────────────────────────────────────────
WHEELS_DIR="$DIR/wheels"
HAS_LOCAL_WHEELS=0
if [ -d "$WHEELS_DIR" ] && [ -n "$(find "$WHEELS_DIR" -maxdepth 1 -name '*.whl' -print -quit 2>/dev/null)" ]; then
    HAS_LOCAL_WHEELS=1
fi

# لا نحدّث pip تلقائياً: الإصدار المرفق مع venv كافٍ، وتحديثه يستهلك وقتاً
# ويحتاج إنترنت حتى لو كانت كل wheelات المكتبات موجودة محلياً.
echo "==> pip داخل .venv: $("$VENV_PY" -m pip --version 2>/dev/null | cut -d' ' -f1-2)"

PIP_COMMON=(
    --disable-pip-version-check
    --no-input
    --prefer-binary
    --progress-bar off
    --retries 5
    --timeout 60
)

INSTALL_OK=0

if [ "$HAS_LOCAL_WHEELS" -eq 1 ]; then
    echo "==> تثبيت مكتبات بايثون من wheels/ المحلية (بدون إنترنت) ..."
    if "$VENV_PY" -m pip install "${PIP_COMMON[@]}" --no-index --find-links "$WHEELS_DIR" -r "$DIR/requirements.txt"; then
        INSTALL_OK=1
    elif [ "$OFFLINE" -eq 1 ]; then
        echo "خطأ: فشل التثبيت من wheels/ في وضع offline." >&2
        echo "       تأكد أن ملفات wheel مطابقة لإصدار Python $PYVER." >&2
        exit 1
    else
        echo "==> تعذر التثبيت المحلي — المحاولة من الإنترنت ..."
    fi
fi

if [ "$INSTALL_OK" -eq 0 ]; then
    if [ "$OFFLINE" -eq 1 ]; then
        echo "خطأ: وضع --offline مفعّل لكن لا توجد ملفات wheel صالحة في:" >&2
        echo "       $WHEELS_DIR" >&2
        exit 1
    fi
    echo "==> تثبيت مكتبات بايثون من الإنترنت ..."
    # --only-binary=Pillow يمنع بناء Pillow من المصدر (مهم جداً على Core 2 Duo)
    if ! "$VENV_PY" -m pip install "${PIP_COMMON[@]}" --only-binary=Pillow -r "$DIR/requirements.txt"; then
        echo "" >&2
        echo "خطأ: فشل تثبيت مكتبات بايثون." >&2
        echo "       تأكد من اتصال الإنترنت، ثم أعد: bash setup.sh" >&2
        echo "       أو انسخ ملفات wheel إلى مجلد wheels/ واستخدم: bash setup.sh --offline" >&2
        exit 1
    fi
fi

# ─── التحقق النهائي من المكتبات ─────────────────────────────────────────
echo ""
echo "==> التحقق من المكتبات ..."
if ! "$VENV_PY" "$DIR/deps_check.py"; then
    echo "" >&2
    echo "خطأ: بعض مكتبات بايثون ناقصة أو إصداراتها غير متوافقة." >&2
    echo "       تأكد من الإنترنت أو من ملفات wheels/ ثم أعد: bash setup.sh" >&2
    exit 1
fi

# ─── الخطوط العربية ─────────────────────────────────────────────────────
FONT_SRC="$DIR/assets/fonts"
FONT_DEST="$HOME/.local/share/fonts/prot-barcode"
if [ -d "$FONT_SRC" ]; then
    mkdir -p "$FONT_DEST"
    cp -f "$FONT_SRC"/*.ttf "$FONT_DEST"/ 2>/dev/null || true
    if command -v fc-cache >/dev/null 2>&1; then
        fc-cache -f "$FONT_DEST" >/dev/null 2>&1 || true
    fi
    echo "==> تم تثبيت الخطوط العربية للمستخدم الحالي."
fi

# ─── المجلدات والصلاحيات ────────────────────────────────────────────────
mkdir -p "$DIR/assets/barcodes" "$DIR/assets/images" "$DIR/db" "$DIR/reports"
chmod +x "$DIR"/*.sh 2>/dev/null || true

# ─── الاختصارات ─────────────────────────────────────────────────────────
if [ "$NO_SHORTCUTS" -eq 0 ]; then
    if [ -f "$DIR/install-shortcuts.sh" ]; then
        echo ""
        echo "==> إنشاء اختصارات سطح المكتب وقائمة التطبيقات ..."
        if ! bash "$DIR/install-shortcuts.sh"; then
            echo "تحذير: تعذر إنشاء الاختصارات — يمكنك تشغيل: bash install-shortcuts.sh" >&2
        fi
    fi
fi

# ─── ملاحظات الطابعة ────────────────────────────────────────────────────
if [[ " $(id -nG "$CURRENT_USER" 2>/dev/null) " != *" lp "* ]]; then
    echo ""
    echo "ملاحظة للطابعة الحرارية USB (اختياري):"
    echo "  sudo usermod -aG lp \"$CURRENT_USER\""
    echo "  ثم سجّل الخروج والدخول مرة واحدة."
fi

# ─── النهاية ────────────────────────────────────────────────────────────
echo ""
echo "╔═══════════════════════════════════════════════════════════════╗"
echo "║                   تم التجهيز بنجاح ✓                          ║"
echo "╠═══════════════════════════════════════════════════════════════╣"
echo "║  للتشغيل:                                                    ║"
echo "║    bash run.sh                                               ║"
echo "║                                                             ║"
echo "║  أو من سطح المكتب:                                           ║"
echo "║    اختصار «تشغيل نظام المنتجات»                              ║"
echo "║                                                             ║"
echo "║  إعادة الفحص في أي وقت:                                      ║"
echo "║    bash check.sh                                             ║"
echo "╚═══════════════════════════════════════════════════════════════╝"
echo ""
