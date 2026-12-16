import sqlite3
import os
import random
import sys
from datetime import datetime

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

try:
    from prot.config import BASE_DIR, DB_PATH, ADMIN_USERNAME, ADMIN_PASSWORD, EMPLOYEE_USERNAME, EMPLOYEE_PASSWORD
except ImportError:
    from config import BASE_DIR, DB_PATH, ADMIN_USERNAME, ADMIN_PASSWORD, EMPLOYEE_USERNAME, EMPLOYEE_PASSWORD


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 3000")
    except Exception:
        pass
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    # جدول المستخدمين الخاص بـ prot (منفصل تماماً)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            barcode TEXT UNIQUE NOT NULL,
            category TEXT DEFAULT 'عام',
            price REAL DEFAULT 0,
            stock INTEGER DEFAULT 0,
            description TEXT DEFAULT '',
            image_path TEXT DEFAULT '',
            barcode_path TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # فهرس للبحث السريع
    cur.execute("CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_products_name ON products(name)")

    # جدول المبيعات
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            product_name TEXT NOT NULL,
            barcode TEXT NOT NULL,
            price REAL NOT NULL,
            quantity INTEGER NOT NULL,
            total REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sale_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total REAL NOT NULL,
            items_count INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # جدول الإعدادات (للتحكم في تخزين المبيعات وغيرها)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    # إعداد افتراضي: تخزين المبيعات مفعل + طباعة الفاتورة مفعلة + حجم خط السلة 1.0
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("sales_enabled", "1"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("invoice_enabled", "1"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("user_invoice_enabled", "1"))
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", ("cart_font_scale", "1.0"))

    # جدول تتبع المحذوفات لمنع الرجوع (tombstone)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS deleted_products (
            barcode TEXT PRIMARY KEY,
            deleted_at TEXT NOT NULL,
            product_id INTEGER
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_deleted_barcode ON deleted_products(barcode)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_deleted_at ON deleted_products(deleted_at)")

    # إنشاء المستخدم الافتراضي لـ prot لو غير موجود
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO users (name, username, password, role) VALUES (?, ?, ?, ?)",
                    ("admin", ADMIN_USERNAME, ADMIN_PASSWORD, "admin"))
        # مستخدم عادي اختياري
        try:
            cur.execute("INSERT INTO users (name, username, password, role) VALUES (?, ?, ?, ?)",
                        ("user", EMPLOYEE_USERNAME, EMPLOYEE_PASSWORD, "employee"))
        except sqlite3.IntegrityError:
            pass

    conn.commit()
    conn.close()


# ---------- تتبع المحذوفات (Tombstone) لمنع رجوع المنتج بعد الحذف ----------
def _parse_time(s):
    """يحول أي صيغة وقت إلى datetime للمقارنة الصحيحة"""
    if not s:
        return None
    try:
        # نظّف ISO: 2026-09-12T14:55:57+00:00 أو 2026-09-12T14:55:57.123Z
        t = str(s).strip().replace('T',' ').split('.')[0].split('+')[0].split('Z')[0].strip()
        # أخذ 19 حرف فقط YYYY-MM-DD HH:MM:SS
        t = t[:19]
        return datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None

def record_deleted_barcode(barcode, pid=None):
    """حفظ الباركود المحذوف مع وقت الحذف لمنع إرجاعه من السحابة"""
    if not barcode:
        return
    try:
        conn = get_connection()
        cur = conn.cursor()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        cur.execute("INSERT OR REPLACE INTO deleted_products (barcode, deleted_at, product_id) VALUES (?,?,?)",
                    (str(barcode).strip(), now, pid))
        conn.commit()
        conn.close()
        # أيضاً احفظ في ملف للاحتياط (يُستخدم حتى لو DB تالف) — لا يعيق لو فشل
        try:
            import json as _json
            del_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "deleted_barcodes.json"))
            os.makedirs(os.path.dirname(del_file), exist_ok=True)
            data = {}
            if os.path.exists(del_file):
                try:
                    with open(del_file, "r", encoding="utf-8") as f:
                        data = _json.load(f)
                except: data = {}
            data[str(barcode).strip()] = now
            with open(del_file, "w", encoding="utf-8") as f:
                _json.dump(data, f, ensure_ascii=False, indent=2)
        except: pass
    except Exception:
        pass

def is_barcode_deleted(barcode, remote_updated_at=None):
    """هل الباركود محذوف محلياً؟ يقارن datetimes وليس strings"""
    if not barcode:
        return False
    barcode = str(barcode).strip()
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT deleted_at FROM deleted_products WHERE barcode=?", (barcode,))
        row = cur.fetchone()
        conn.close()
        deleted_at = None
        if row:
            deleted_at = row["deleted_at"] if isinstance(row, sqlite3.Row) else row[0]
        else:
            # جرب الملف كـ fallback فقط
            try:
                import json as _json
                del_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "deleted_barcodes.json"))
                if os.path.exists(del_file):
                    with open(del_file, "r", encoding="utf-8") as f:
                        data = _json.load(f)
                    deleted_at = data.get(barcode)
            except: pass
            if not deleted_at:
                return False
        if not remote_updated_at:
            return True
        d_dt = _parse_time(deleted_at)
        r_dt = _parse_time(remote_updated_at)
        if d_dt and r_dt:
            return d_dt >= r_dt
        # fallback مقاربة نصية لو فشل parse
        return str(deleted_at) >= str(remote_updated_at or "")
    except Exception:
        return False

def get_deleted_barcodes():
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT barcode, deleted_at FROM deleted_products")
        rows = cur.fetchall()
        conn.close()
        return {r["barcode"]: r["deleted_at"] for r in rows}
    except Exception:
        return {}

def clear_deleted_barcode(barcode):
    """إزالة الباركود من قائمة المحذوفات (عند إعادة إنشائه عمداً)"""
    if not barcode:
        return
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM deleted_products WHERE barcode=?", (str(barcode).strip(),))
        conn.commit()
        conn.close()
    except: pass
    try:
        import json as _json, os as _os
        del_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "deleted_barcodes.json"))
        if os.path.exists(del_file):
            with open(del_file, "r", encoding="utf-8") as f:
                try: data = _json.load(f)
                except: data = {}
            if str(barcode).strip() in data:
                del data[str(barcode).strip()]
                with open(del_file, "w", encoding="utf-8") as f:
                    _json.dump(data, f, ensure_ascii=False, indent=2)
    except: pass

def cleanup_deleted_barcodes(days=60):
    """حذف السجلات القديمة جداً"""
    try:
        from datetime import timedelta
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("DELETE FROM deleted_products WHERE deleted_at < ?", (cutoff,))
        conn.commit()
        conn.close()
    except: pass


def get_setting(key, default=None):
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT value FROM settings WHERE key=?", (key,))
        row = cur.fetchone()
        conn.close()
        if row:
            return row["value"]
        return default
    except Exception:
        return default


def set_setting(key, value):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def is_sales_enabled():
    """هل تخزين المبيعات مفعل؟ (قائمة المبيعات)"""
    v = get_setting("sales_enabled", "1")
    return str(v) not in ("0", "false", "False", "no", "off")


def set_sales_enabled(enabled: bool):
    set_setting("sales_enabled", "1" if enabled else "0")


def is_invoice_enabled():
    """هل طباعة الفاتورة بعد الدفع مفعلة؟ (عام)"""
    v = get_setting("invoice_enabled", "1")
    return str(v) not in ("0", "false", "False", "no", "off")


def set_invoice_enabled(enabled: bool):
    set_setting("invoice_enabled", "1" if enabled else "0")


def is_user_invoice_enabled():
    """هل يُسمح للمستخدم العادي بطباعة الفاتورة؟"""
    v = get_setting("user_invoice_enabled", "1")
    return str(v) not in ("0", "false", "False", "no", "off")


def set_user_invoice_enabled(enabled: bool):
    set_setting("user_invoice_enabled", "1" if enabled else "0")


def get_cart_font_scale(default=1.0):
    try:
        v = get_setting("cart_font_scale", str(default))
        f = float(v)
        # clamp 1.0 - 5.0
        if f < 1.0:
            f = 1.0
        if f > 5.0:
            f = 5.0
        return f
    except Exception:
        return float(default)


def set_cart_font_scale(scale):
    try:
        f = float(scale)
        if f < 1.0:
            f = 1.0
        if f > 5.0:
            f = 5.0
        # round to 1 decimal for cleanliness
        f = round(f, 1)
        set_setting("cart_font_scale", str(f))
        return f
    except Exception:
        return None


def add_sale(product_id, product_name, barcode, price, quantity):
    conn = get_connection()
    cur = conn.cursor()
    total = float(price) * int(quantity)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO sales (product_id, product_name, barcode, price, quantity, total, created_at) VALUES (?,?,?,?,?,?,?)",
                (product_id, product_name, barcode, float(price), int(quantity), total, now))
    # خصم المخزون
    cur.execute("UPDATE products SET stock = stock - ?, updated_at=? WHERE id=?", (int(quantity), now, product_id))
    conn.commit()
    conn.close()
    return total


def create_sale_group(total, items_count):
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("INSERT INTO sale_groups (total, items_count, created_at) VALUES (?,?,?)", (float(total), int(items_count), now))
    conn.commit()
    gid = cur.lastrowid
    conn.close()
    return gid


def authenticate(username, password):
    # مصادقة منفصلة خاصة بـ prot — تحقق من DB أولاً ثم من config كـ fallback
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, name, username, password, role FROM users WHERE username=? AND password=?", (username, password))
        row = cur.fetchone()
        conn.close()
        if row:
            return {"id": row["id"], "name": row["name"], "username": row["username"], "password": row["password"], "role": row["role"]}
    except Exception:
        pass
    # fallback: تحقق من config (للسماح بتغيير الباسوورد من الملف مباشرة)
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        return {"id": 1, "name": "admin", "username": ADMIN_USERNAME, "password": ADMIN_PASSWORD, "role": "admin"}
    if username == EMPLOYEE_USERNAME and password == EMPLOYEE_PASSWORD:
        return {"id": 2, "name": "user", "username": EMPLOYEE_USERNAME, "password": EMPLOYEE_PASSWORD, "role": "employee"}
    return None


def reset_admin(username, password):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("UPDATE users SET username=?, password=? WHERE role='admin'", (username, password))
    conn.commit()
    conn.close()


def generate_barcode_value(prefix="880"):
    """توليد باركود رقمي فريد 12-13 رقم (EAN13 style) مع prefix"""
    # 12 رقم ثم حساب رقم التحقق EAN13
    base = prefix + "".join(str(random.randint(0, 9)) for _ in range(9))
    base = base[:12]  # 12 رقم
    # حساب EAN13 checksum
    total = 0
    for i, ch in enumerate(base):
        digit = int(ch)
        total += digit * (3 if i % 2 == 1 else 1)
    check = (10 - (total % 10)) % 10
    return base + str(check)


def get_unique_barcode():
    conn = get_connection()
    cur = conn.cursor()
    for _ in range(20):
        code = generate_barcode_value()
        cur.execute("SELECT 1 FROM products WHERE barcode=?", (code,))
        if not cur.fetchone():
            conn.close()
            return code
    conn.close()
    # fallback
    return datetime.now().strftime("%Y%m%d%H%M%S") + str(random.randint(10, 99))


def _export_phone_app():
    # تم تعطيل التصدير المحلي — السحابة (Supabase) هي المصدر الوحيد
    # كانت تكتب إلى phone app/products.json لكن الآن supabase فقط
    pass

def _notify_realtime():
    try:
        import threading as _th
        def _bg():
            try:
                # استيراد مباشر موحد
                from prot.realtime_sync import notify_local_change as _n
                _n()
                return
            except Exception:
                pass
            try:
                import importlib.util as _ilu
                cand = os.path.join(os.path.dirname(os.path.dirname(__file__)), "realtime_sync.py")
                if os.path.exists(cand):
                    spec = _ilu.spec_from_file_location("realtime_sync", cand)
                    if spec and spec.loader:
                        mod = _ilu.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        if hasattr(mod, "notify_local_change"):
                            mod.notify_local_change()
            except Exception:
                pass
        _th.Thread(target=_bg, daemon=True).start()
    except Exception:
        pass

def add_product(name, category="عام", price=0, stock=0, description="", barcode=None, image_path="", barcode_path=""):
    if not barcode:
        barcode = get_unique_barcode()
    # لو الباركود كان محذوف سابقاً وتمت إعادة إنشائه عمداً — امسح السجل
    try:
        if barcode:
            clear_deleted_barcode(barcode)
    except: pass
    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        cur.execute("""
            INSERT INTO products (name, barcode, category, price, stock, description, image_path, barcode_path, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, barcode, category, float(price), int(stock), description, image_path, barcode_path, now, now))
        conn.commit()
        pid = cur.lastrowid
        conn.close()
        _notify_realtime()
        return pid, barcode
    except sqlite3.IntegrityError as e:
        conn.close()
        raise ValueError(f"الباركود موجود مسبقاً: {barcode}") from e

def upsert_product_from_remote(remote):
    """إدراج أو تحديث منتج قادم من السحابة مع الحفاظ على id والـ barcode كمفتاح"""
    try:
        rid = int(remote.get("id")) if remote.get("id") is not None else None
        name = (remote.get("name") or "").strip()
        barcode = (remote.get("barcode") or "").strip()
        if not name or not barcode:
            return False
        # منع رجوع المنتج المحذوف (مقارنة datetimes صحيحة)
        try:
            _remote_time = remote.get("updated_at") or remote.get("created_at") or ""
            if is_barcode_deleted(barcode, _remote_time):
                return False
        except: pass
        category = (remote.get("category") or "عام").strip() or "عام"
        price = float(remote.get("price", 0) or 0)
        stock = int(float(remote.get("stock", 0) or 0))
        desc = (remote.get("description") or remote.get("desc") or "").strip()
        created_at = remote.get("created_at") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_at = remote.get("updated_at") or created_at
        existing = get_product_by_barcode(barcode)
        if existing:
            # قارن التواريخ — إصلاح فرق UTC vs local: لو القيم مختلفة حدث حتى لو المحلي أحدث
            r_dt = _parse_time(updated_at)
            l_dt = _parse_time(existing.get("updated_at") or existing.get("created_at") or "")
            vals_diff = (float(existing.get("price",0))!=price or int(existing.get("stock",0))!=stock or existing.get("name")!=name or existing.get("category")!=category or (existing.get("description") or "") != desc)
            if l_dt and r_dt and l_dt > r_dt and not vals_diff:
                return False
            need = False
            if r_dt and l_dt and r_dt > l_dt:
                need = True
            elif vals_diff:
                need = True
            if need:
                conn = get_connection()
                cur = conn.cursor()
                try:
                    cur.execute("""
                        UPDATE products SET name=?, category=?, price=?, stock=?, description=?, updated_at=?
                        WHERE barcode=?
                    """, (name, category, price, stock, desc, updated_at, barcode))
                    conn.commit()
                except Exception:
                    conn.rollback()
                finally:
                    conn.close()
                return True
            return False
        # غير موجود بالباركود — حاول إدراج بنفس id السحابي للحفاظ على التطابق
        if rid is not None:
            conn = get_connection()
            cur = conn.cursor()
            try:
                cur.execute("""
                    INSERT INTO products (id, name, barcode, category, price, stock, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (rid, name, barcode, category, price, stock, desc, created_at, updated_at))
                conn.commit()
                conn.close()
                return True
            except sqlite3.IntegrityError as e:
                conn.close()
                # id متضارب (مثلاً id 999 موجود لمنتج آخر) — أدخل بدون id
                if "UNIQUE" in str(e) and "id" in str(e).lower():
                    try:
                        return bool(add_product(name, category, price, stock, desc, barcode)[0])
                    except Exception:
                        return False
                # باركود متكرر رغم أننا فحصنا — حدثه
                if "barcode" in str(e).lower():
                    return upsert_product_from_remote(remote)
                return False
            except Exception:
                try: conn.close()
                except: pass
                return False
        else:
            # بدون id — أدخل عادي
            try:
                add_product(name, category, price, stock, desc, barcode)
                return True
            except Exception:
                return False
    except Exception:
        return False


def get_all_products(search="", category=""):
    conn = get_connection()
    cur = conn.cursor()
    q = "SELECT * FROM products WHERE 1=1"
    params = []
    if search:
        if search.isdigit():
            # إذا البحث رقمي: ابحث بالاسم/الباركود/الوصف (LIKE) أو بالـ id مطابق تماماً
            q += " AND (name LIKE ? OR barcode LIKE ? OR description LIKE ? OR CAST(id AS TEXT) = ?)"
            params.extend([f"%{search}%", f"%{search}%", f"%{search}%", search])
        else:
            q += " AND (name LIKE ? OR barcode LIKE ? OR description LIKE ?)"
            params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])
    if category and category != "الكل":
        q += " AND category = ?"
        params.append(category)
    q += " ORDER BY created_at DESC"
    cur.execute(q, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_product_by_id(pid):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE id=?", (pid,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_product_by_barcode(barcode):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE barcode=?", (barcode,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def update_product(pid, name=None, category=None, price=None, stock=None, description=None, barcode=None, image_path=None, barcode_path=None):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM products WHERE id=?", (pid,))
    if not cur.fetchone():
        conn.close()
        return False
    fields = []
    params = []
    if name is not None:
        fields.append("name=?"); params.append(name)
    if category is not None:
        fields.append("category=?"); params.append(category)
    if price is not None:
        fields.append("price=?"); params.append(float(price))
    if stock is not None:
        fields.append("stock=?"); params.append(int(stock))
    if description is not None:
        fields.append("description=?"); params.append(description)
    if barcode is not None:
        fields.append("barcode=?"); params.append(barcode)
    if image_path is not None:
        fields.append("image_path=?"); params.append(image_path)
    if barcode_path is not None:
        fields.append("barcode_path=?"); params.append(barcode_path)
    if not fields:
        conn.close()
        return True
    fields.append("updated_at=?")
    params.append(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    params.append(pid)
    try:
        cur.execute(f"UPDATE products SET {', '.join(fields)} WHERE id=?", params)
        conn.commit()
        conn.close()
        _notify_realtime()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def delete_product(pid):
    # احفظ الباركود قبل الحذف لحذفه من السحابة
    _to_delete_barcode = None
    try:
        _prod = get_product_by_id(pid)
        if _prod:
            _to_delete_barcode = _prod.get("barcode")
    except: pass
    # سجل الحذف في tombstone قبل الحذف الفعلي لمنع الرجوع
    if _to_delete_barcode:
        try: record_deleted_barcode(_to_delete_barcode, pid)
        except: pass
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM sales WHERE product_id=?", (pid,))
        cur.execute("DELETE FROM products WHERE id=?", (pid,))
        conn.commit()
        ok = cur.rowcount > 0
    except sqlite3.IntegrityError:
        conn.rollback()
        ok = False
    except Exception:
        conn.rollback()
        ok = False
    finally:
        conn.close()
    if ok:
# احذف من السحابة في thread واحد موحد (Supabase يحذف بالباركود فقط — يكفي)
        def _delete_remote():
            try:
                import prot.supabase_sync as supa
                if supa.is_configured():
                    # حذف موحد بالباركود (أدق من id لأن id قد يختلف)
                    if _to_delete_barcode:
                        try:
                            supa.delete_product_by_barcode_supabase(_to_delete_barcode)
                        except: pass
                    # أيضاً حذف بالـ id كاحتياط
                    try:
                        supa.delete_product_supabase(pid, _to_delete_barcode)
                    except: pass
            except: pass
        try:
            import threading
            threading.Thread(target=_delete_remote, daemon=True).start()
        except: pass
        _notify_realtime()
    return ok


def count_products():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM products")
    n = cur.fetchone()[0]
    conn.close()
    return n


# ---------- المبيعات (قائمة المبيعات) ----------

def get_all_sales(limit=200, search=""):
    """جلب قائمة المبيعات (sales) مرتبة بالأحدث"""
    conn = get_connection()
    cur = conn.cursor()
    q = "SELECT * FROM sales WHERE 1=1"
    params = []
    if search:
        q += " AND (product_name LIKE ? OR barcode LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    q += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(int(limit))
    cur.execute(q, params)
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_sales_count():
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM sales")
    n = cur.fetchone()[0]
    conn.close()
    return n


def get_sale_groups(limit=100):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM sale_groups ORDER BY created_at DESC, id DESC LIMIT ?", (int(limit),))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def clear_all_sales():
    """حذف كل المبيعات (يستخدمه الأدمن)"""
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM sales")
    cur.execute("DELETE FROM sale_groups")
    conn.commit()
    conn.close()
