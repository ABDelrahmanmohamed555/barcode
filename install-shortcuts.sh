#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════
# install-shortcuts.sh — إنشاء اختصارات سطح المكتب وقائمة التطبيقات
# ═══════════════════════════════════════════════════════════════════════════
# الاستخدام: bash install-shortcuts.sh
# يمكن تشغيله أكثر من مرة بدون مشاكل (يستبدل الاختصارات القديمة).
# ═══════════════════════════════════════════════════════════════════════════
set -Eeuo pipefail

DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$DIR"

if [ ! -f "$DIR/run.py" ] || [ ! -f "$DIR/run.sh" ]; then
    echo "خطأ: مجلد المشروع غير صحيح — run.py / run.sh غير موجود." >&2
    exit 1
fi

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

# تهيئة قيمة Exec في ملف .desktop: المسافات والرموز الخاصة
escape_exec_arg() {
    local value="$1"
    value="${value//\\/\\\\}"
    value="${value//\"/\\\"}"
    value="${value//\`/\\\`}"
    value="${value//\$/\\\$}"
    value="${value//%/%%}"
    printf '%s' "$value"
}

RUN_ARG="$(escape_exec_arg "$DIR/run.sh")"
SETUP_ARG="$(escape_exec_arg "$DIR/setup-desktop.sh")"
ICON_PATH="$DIR/icon.png"
if [ ! -f "$ICON_PATH" ]; then
    ICON_PATH="$DIR/assets/icon.png"
fi

DESKTOP_DIR="$(desktop_dir)"
APPS_DIR="$HOME/.local/share/applications"
mkdir -p "$DESKTOP_DIR" "$APPS_DIR"

if [ ! -w "$DESKTOP_DIR" ]; then
    echo "خطأ: لا توجد صلاحية كتابة في مجلد سطح المكتب: $DESKTOP_DIR" >&2
    exit 1
fi

trust_launcher() {
    local file="$1"
    chmod +x "$file" 2>/dev/null || true
    # Cinnamon/Nemo/GNOME: اعتبار الملف موثوقاً حتى لا يظهر تحذير
    if command -v gio >/dev/null 2>&1; then
        gio set "$file" metadata::trusted true >/dev/null 2>&1 || true
    fi
}

write_run_shortcut() {
    local dest="$1"
    cat > "$dest" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=نظام المنتجات - الباركود
Name[ar]=نظام المنتجات - الباركود
Comment=تشغيل نظام إدارة المنتجات والباركود
Exec=bash "$RUN_ARG"
Path=$DIR
Icon=$ICON_PATH
Terminal=false
StartupNotify=true
StartupWMClass=prot
Categories=Office;Utility;
Keywords=منتجات;باركود;كاشير;
EOF
    trust_launcher "$dest"
}

write_setup_shortcut() {
    local dest="$1"
    cat > "$dest" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=تجهيز نظام المنتجات
Name[ar]=تجهيز نظام المنتجات
Comment=فحص وتثبيت المتطلبات الناقصة (مرة واحدة)
Exec=bash "$SETUP_ARG"
Path=$DIR
Icon=system-software-install
Terminal=true
StartupNotify=false
Categories=System;Utility;
Keywords=تجهيز;تثبيت;setup;
EOF
    trust_launcher "$dest"
}

write_run_shortcut "$DESKTOP_DIR/prot-run.desktop"
write_setup_shortcut "$DESKTOP_DIR/prot-setup.desktop"
write_run_shortcut "$APPS_DIR/prot-barcode.desktop"
write_setup_shortcut "$APPS_DIR/prot-setup.desktop"

# تحديث فهرس التطبيقات إن كان متاحاً (بعض البيئات تحتاجه)
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo "  ✓ اختصار التشغيل: $DESKTOP_DIR/prot-run.desktop"
echo "  ✓ اختصار التجهيز:  $DESKTOP_DIR/prot-setup.desktop"
echo "  ✓ قائمة التطبيقات: $APPS_DIR/prot-barcode.desktop"
echo ""
echo "ملاحظة: إذا ظهر اختصار سطح المكتب كـ «غير موثوق» في Cinnamon/GNOME،"
echo "        اضغط عليه بزر الفأرة الأيمن ثم اختر «Allow Launching / السماح بالتشغيل»."
