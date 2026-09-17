#!/usr/bin/env python3
# prot/realtime_sync.py — مزامنة لحظية عبر Supabase فقط (قراءة/كتابة)
# السحابة هي المصدر الوحيد: SQLite <-> Supabase
# LocalStorage/GitHub/Local API تم إلغاؤها

import os
import sys
import time
import json
import threading
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)
sys.path.insert(0, os.path.dirname(BASE_DIR))

try:
    from prot.db.database import get_all_products, get_product_by_id, get_product_by_barcode, add_product, update_product, delete_product, upsert_product_from_remote, is_barcode_deleted, get_deleted_barcodes, record_deleted_barcode, _parse_time
except ImportError:
    import importlib.util
    spec = importlib.util.spec_from_file_location("db.database", os.path.join(BASE_DIR, "db", "database.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    get_all_products = mod.get_all_products
    get_product_by_id = mod.get_product_by_id
    get_product_by_barcode = mod.get_product_by_barcode
    add_product = mod.add_product
    update_product = mod.update_product
    delete_product = mod.delete_product
    upsert_product_from_remote = getattr(mod, 'upsert_product_from_remote', None)
    is_barcode_deleted = getattr(mod, 'is_barcode_deleted', lambda bc, rt=None: False)
    get_deleted_barcodes = getattr(mod, 'get_deleted_barcodes', lambda: {})
    record_deleted_barcode = getattr(mod, 'record_deleted_barcode', lambda bc, pid=None: None)
    _parse_time = getattr(mod, '_parse_time', lambda s: None)

_running = False
_thread = None
_last_push_hash = None
_last_push_time = 0

def _hash_products(products):
    import hashlib
    s = json.dumps(sorted(products, key=lambda x: x.get("id",0)), ensure_ascii=False, sort_keys=True)
    return hashlib.md5(s.encode()).hexdigest()

def _merge_remote_to_local(remote_products):
    """دمج من Supabase فقط — السحابة هي الحقيقة (حل احترافي)"""
    if remote_products is None:
        return 0
    if len(remote_products)==0:
        # السحابة فارغة — حذف كل المحلي (مطابق للهاتف) مع حماية المنتجات الحديثة جداً
        try:
            local_all = get_all_products()
            if len(local_all)==0:
                return 0
            # احذف كل منتج محلي — مع استثناء المنتجات التي أُنشئت قبل ثوانٍ قليلة جداً (لم تُرفع بعد)
            to_delete = []
            for lp in local_all:
                bc = str(lp.get("barcode") or "").strip()
                if not bc:
                    continue
                try:
                    if is_barcode_deleted(bc):
                        continue
                except: pass
                l_time = lp.get("updated_at") or lp.get("created_at") or ""
                dt = _parse_time(l_time)
                if dt:
                    age = (datetime.now() - dt).total_seconds()
                    if age < 3:
                        print(f"[Realtime] تجاهل حذف حديث جداً {lp.get('name')} ({age:.1f}s)")
                        continue
                to_delete.append(lp)
            if not to_delete:
                print(f"[Realtime] السحابة فارغة ({len(local_all)} محلي حديث جداً) — انتظار الرفع")
                return 0
            cnt = 0
            for lp in to_delete:
                try:
                    try: record_deleted_barcode(lp["barcode"], lp["id"])
                    except: pass
                    from prot.db.database import get_connection as _gc
                    _conn = _gc()
                    _cur = _conn.cursor()
                    _cur.execute("DELETE FROM products WHERE id=?", (lp["id"],))
                    _conn.commit()
                    _conn.close()
                    cnt += 1
                    print(f"[Realtime] ✓ حذف محلي (سحابة فارغة) {lp.get('name')} [{lp.get('barcode')}]")
                except Exception:
                    try:
                        delete_product(lp["id"])
                        cnt += 1
                    except: pass
            # نظف tombstone القديم جداً بعد المسح الكامل
            if cnt == len(local_all):
                print(f"[Realtime] سحابة فارغة — تم مسح كل المحلي {cnt}")
            return cnt
        except Exception as e:
            print(f"[Realtime] empty merge fail {e}")
            return 0

    local_all = get_all_products()
    by_barcode = {p["barcode"]: p for p in local_all}
    by_id = {p["id"]: p for p in local_all}
    merged = 0
    for rp in remote_products:
        try:
            name = (rp.get("name") or "").strip()
            if not name:
                continue
            barcode = (rp.get("barcode") or "").strip()
            if not barcode:
                continue
            try:
                _rt = rp.get("updated_at") or rp.get("created_at") or ""
                if is_barcode_deleted(barcode, _rt):
                    continue
            except: pass
            category = (rp.get("category") or "عام").strip() or "عام"
            price = float(rp.get("price", 0) or 0)
            stock = int(float(rp.get("stock", 0) or 0))
            desc = (rp.get("description") or rp.get("desc") or "").strip()
            rid = int(rp.get("id")) if rp.get("id") else None
            local = by_barcode.get(barcode) or (by_id.get(rid) if rid else None)
            if not local:
                try:
                    if upsert_product_from_remote:
                        ok = upsert_product_from_remote(rp)
                        if ok: merged += 1
                    else:
                        add_product(name, category, price, stock, desc, barcode)
                        merged += 1
                except Exception as e:
                    if "موجود" in str(e) or "UNIQUE" in str(e):
                        existing = get_product_by_barcode(barcode)
                        if existing:
                            upd = {}
                            if existing["name"] != name: upd["name"]=name
                            if float(existing["price"]) != price: upd["price"]=price
                            if int(existing["stock"]) != stock: upd["stock"]=stock
                            if existing["category"] != category: upd["category"]=category
                            if upd:
                                update_product(existing["id"], **upd)
                                merged += 1
            else:
                r_dt = _parse_time(rp.get("updated_at") or rp.get("created_at") or "")
                l_dt = _parse_time(local.get("updated_at") or local.get("created_at") or "")
                # إصلاح: لو القيم مختلفة، حدث حتى لو المحلي أحدث (يعالج فرق التوقيت UTC vs local)
                vals_diff = (price != float(local["price"]) or stock != int(local["stock"]) or name != local["name"] or category != local["category"] or desc != (local.get("description") or ""))
                if l_dt and r_dt and l_dt > r_dt and not vals_diff:
                    continue
                need = False
                if r_dt and l_dt and r_dt > l_dt:
                    need = True
                elif not r_dt or not l_dt:
                    if vals_diff:
                        need = True
                elif vals_diff:
                    # أي اختلاف في القيم → حدث (حتى لو الوقت متساوي أو المحلي أحدث قليلاً)
                    need = True
                if need:
                    upd = {}
                    if name != local["name"]: upd["name"]=name
                    if category != local["category"]: upd["category"]=category
                    if price != float(local["price"]): upd["price"]=price
                    if stock != int(local["stock"]): upd["stock"]=stock
                    if desc != (local.get("description") or ""): upd["description"]=desc
                    if upd:
                        update_product(local["id"], **upd)
                        merged += 1
        except Exception:
            continue

    # حذف المحلي الغير موجود في السحابة — احترافي (يحذف نهائياً)
    try:
        if remote_products and len(remote_products) >= 0:
            remote_barcodes = {str(p.get("barcode") or "").strip() for p in remote_products if p.get("barcode")}
            # لو السحابة فارغة تمت معالجتها أعلاه، هنا نحن في حالة >=1
            if len(remote_products) == 0:
                return merged
            local_all2 = get_all_products()
            # حماية ذكية: لا تحذف إذا الفرق كبير جداً وفجائي بدون tombstone ومع منتجات حديثة جداً
            # لكن اسمح بالحذف النهائي الحقيقي — الاعتماد على العمر + tombstone فقط
            # (تمت إزالة الحظر الجماعي القديم الذي كان يمنع حذف 6+ منتجات)
            for lp in local_all2:
                bc = str(lp.get("barcode") or "").strip()
                if not bc or bc in remote_barcodes:
                    continue
                try:
                    if is_barcode_deleted(bc):
                        continue
                except: pass
                l_time = lp.get("updated_at") or lp.get("created_at") or ""
                is_new = False
                try:
                    dt_local = _parse_time(l_time)
                    if dt_local:
                        age = (datetime.now() - dt_local).total_seconds()
                        if age < 30:
                            is_new = True
                except: pass
                if is_new:
                    continue
                try:
                    try: record_deleted_barcode(bc, lp["id"])
                    except: pass
                    from prot.db.database import get_connection as _gc
                    _conn = _gc()
                    _cur = _conn.cursor()
                    _cur.execute("DELETE FROM products WHERE id=?", (lp["id"],))
                    _conn.commit()
                    _conn.close()
                    merged += 1
                    print(f"[Realtime] حذف محلي {lp['name']} (غير موجود في السحابة)")
                except:
                    try:
                        delete_product(lp["id"])
                        merged += 1
                    except: pass
    except Exception:
        pass
    return merged

def _pull_once():
    """سحب من Supabase فقط"""
    try:
        import prot.supabase_sync as supa
        if supa.is_configured():
            try:
                remote = supa.get_products()
                if isinstance(remote, list):
                    m = _merge_remote_to_local(remote)
                    if m>0:
                        print(f"[Realtime] Supabase pull: {m} منتج مدمج")
                    return m
            except Exception as e:
                print(f"[Realtime] Supabase pull fail: {e}")
    except ImportError:
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("supabase_sync", os.path.join(BASE_DIR, "supabase_sync.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if mod.is_configured():
                remote = mod.get_products()
                if isinstance(remote, list):
                    m = _merge_remote_to_local(remote)
                    if m>0: print(f"[Realtime] Supabase pull: {m}")
                    return m
        except: pass
    return 0

def _push_once(local_products):
    global _last_push_time
    try: _last_push_time = time.time()
    except: pass
    # حماية من إحياء المحذوفات: إذا السحابة فارغة لا تدفع منتجات قديمة
    try:
        import prot.supabase_sync as supa
        if supa.is_configured() and local_products:
            try:
                # فحص سريع للسحابة قبل الدفع
                remote_check = supa.get_products()
                if isinstance(remote_check, list) and len(remote_check)==0 and len(local_products)>0:
                    # السحابة فارغة — لا تدفع إلا المنتجات الحديثة جداً (<3 ث)
                    filtered = []
                    for p in local_products:
                        l_time = p.get("updated_at") or p.get("created_at") or ""
                        dt = _parse_time(l_time)
                        if dt and (datetime.now() - dt).total_seconds() < 3:
                            filtered.append(p)
                        else:
                            print(f"[Push] تجاهل إحياء {p.get('name')} ({p.get('barcode')}) — السحابة فارغة")
                    if not filtered:
                        print("[Push] السحابة فارغة — لا دفع")
                        return
                    local_products = filtered
            except: pass
    except: pass
    # Supabase فقط
    try:
        import prot.supabase_sync as supa
        if supa.is_configured():
            try:
                cnt = supa.upsert_products(local_products)
                if cnt>0: print(f"[Realtime] Supabase push: {cnt}")
            except Exception as e: print(f"[Realtime] Supabase push fail: {e}")
    except: pass

def sync_loop(interval=3):
    global _running
    print(f"[Realtime] بدء خدمة المزامنة السحابية فقط كل {interval}s")
    while _running:
        try: _pull_once()
        except Exception as e: print(f"[Realtime] loop pull err: {e}")
        time.sleep(interval)

def start(interval=3):
    global _running, _thread
    if _running: return
    _running = True
    _thread = threading.Thread(target=sync_loop, args=(interval,), daemon=True, name="realtime_sync")
    _thread.start()
    return _thread

def stop():
    global _running
    _running = False

def notify_local_change():
    def _bg():
        try:
            time.sleep(0.4)
            rows = get_all_products()
            global _last_push_hash
            h = _hash_products(rows)
            if h == _last_push_hash:
                try:
                    if not get_deleted_barcodes(): return
                except: return
            _last_push_hash = h
            _push_once(rows)
            time.sleep(0.8)
            try: _pull_once()
            except: pass
        except Exception as e: print(f"[Realtime] notify err: {e}")
    threading.Thread(target=_bg, daemon=True).start()

def force_push():
    rows = get_all_products()
    _push_once(rows)
    return len(rows)

def force_pull():
    return _pull_once()

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="خدمة المزامنة السحابية")
    ap.add_argument("--push", action="store_true", help="رفع فوري")
    ap.add_argument("--pull", action="store_true", help="سحب فوري")
    ap.add_argument("--loop", action="store_true", help="حلقة مستمرة")
    args = ap.parse_args()
    if args.push:
        n = force_push()
        print(f"pushed {n}")
    if args.pull:
        n = force_pull()
        print(f"pulled merged {n}")
    if args.loop:
        start()
        try:
            while True: time.sleep(1)
        except KeyboardInterrupt: stop()
