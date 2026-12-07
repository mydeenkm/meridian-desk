from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import SCRIPT_DIR

DEFAULT_CUSTOMER_MEMORY_PATH = SCRIPT_DIR / "customer_memory.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _normalize_key(customer_name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (customer_name or "").strip().lower()).strip("_")
    return cleaned


def load_customer_store(path: Path = DEFAULT_CUSTOMER_MEMORY_PATH) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_customer_store(
    store: dict[str, dict[str, Any]],
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")


# --- Read / Write / Update Tools ---


def read_customer_memory(
    customer_name: str,
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
) -> dict[str, Any]:
    """Read stored long-term memory for a specific customer."""
    key = _normalize_key(customer_name)
    if not key:
        return {"error": "customer_name is required"}
    store = load_customer_store(path)
    record = store.get(key)
    if not record:
        return {"found": False, "customer": customer_name.strip(), "message": "No memory record found."}
    return {"found": True, "record": record}


def write_customer_memory(
    customer_name: str,
    *,
    orders: list[str] | None = None,
    skus: list[str] | None = None,
    notes: list[str] | None = None,
    preferences: dict[str, Any] | None = None,
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
) -> dict[str, Any]:
    """Create or overwrite a customer's long-term memory record."""
    name = (customer_name or "").strip()
    key = _normalize_key(name)
    if not key:
        return {"error": "customer_name is required"}

    store = load_customer_store(path)
    existing = store.get(key) or {}
    now = _now_iso()

    record: dict[str, Any] = {
        "customer_name": name,
        "created_at": existing.get("created_at", now),
        "updated_at": now,
        "orders": sorted(set((orders or []))),
        "skus": sorted(set((skus or []))),
        "notes": list(notes or []),
        "preferences": dict(preferences or {}),
    }
    store[key] = record
    save_customer_store(store, path)
    return {"status": "written", "record": record}


def update_customer_memory(
    customer_name: str,
    *,
    add_orders: list[str] | None = None,
    add_skus: list[str] | None = None,
    add_note: str | None = None,
    preferences_patch: dict[str, Any] | None = None,
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
) -> dict[str, Any]:
    """Incrementally update an existing (or newly initialized) customer record."""
    name = (customer_name or "").strip()
    key = _normalize_key(name)
    if not key:
        return {"error": "customer_name is required"}

    store = load_customer_store(path)
    now = _now_iso()
    record = store.get(key) or {
        "customer_name": name,
        "created_at": now,
        "updated_at": now,
        "orders": [],
        "skus": [],
        "notes": [],
        "preferences": {},
    }

    orders_set = set(record.get("orders") or [])
    for oid in add_orders or []:
        if oid and str(oid).strip():
            orders_set.add(str(oid).strip().upper())

    skus_set = set(record.get("skus") or [])
    for sku in add_skus or []:
        if sku and str(sku).strip():
            skus_set.add(str(sku).strip().upper())

    notes_list = list(record.get("notes") or [])
    if add_note and add_note.strip():
        entry = f"[{now}] {add_note.strip()}"
        if entry not in notes_list:
            notes_list.append(entry)
    notes_list = notes_list[-15:]  # Cap notes per customer to keep context lean

    prefs = dict(record.get("preferences") or {})
    if isinstance(preferences_patch, dict):
        prefs.update(preferences_patch)

    record["customer_name"] = record.get("customer_name") or name
    record["updated_at"] = now
    record["orders"] = sorted(orders_set)
    record["skus"] = sorted(skus_set)
    record["notes"] = notes_list
    record["preferences"] = prefs

    store[key] = record
    save_customer_store(store, path)
    return {"status": "updated", "record": record}


# --- Selective Retrieval & Turn Auto-Sync ---


def get_relevant_customer_context(
    query: str,
    *,
    notes_text: str = "",
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
    max_customers: int = 2,
) -> str:
    """Return formatted memory ONLY for customers matching query/notes/orders; empty if none match."""
    store = load_customer_store(path)
    if not store:
        return ""

    q_lower = (query or "").lower()
    order_ids_in_q = {m.upper() for m in re.findall(r"\bMS-\d+\b", query or "", flags=re.IGNORECASE)}
    skus_in_q = {m.upper() for m in re.findall(r"\bMS-[A-Z]{2,4}-\d{4}\b", query or "", flags=re.IGNORECASE)}
    recent_notes_lower = (notes_text or "")[-600:].lower()

    matched_records: list[dict[str, Any]] = []
    for rec in store.values():
        cust_name = str(rec.get("customer_name") or "").strip()
        if not cust_name:
            continue
        cust_lower = cust_name.lower()
        # Match significant words (>= 4 chars) of customer name in current query
        name_words = [w for w in re.findall(r"[a-z0-9]+", cust_lower) if len(w) >= 4]
        rec_orders = {str(o).upper() for o in (rec.get("orders") or [])}
        rec_skus = {str(s).upper() for s in (rec.get("skus") or [])}

        hit = (
            cust_lower in q_lower
            or any(w in q_lower for w in name_words)
            or bool(order_ids_in_q & rec_orders)
            or bool(skus_in_q & rec_skus)
            or (cust_lower in recent_notes_lower and any(w in q_lower for w in ("order", "customer", "history", "previous", "last")))
        )
        if hit:
            matched_records.append(rec)
        if len(matched_records) >= max_customers:
            break

    if not matched_records:
        return ""

    lines: list[str] = ["<customer_memory>"]
    for rec in matched_records:
        lines.append(f"- Customer: {rec.get('customer_name')} (updated {rec.get('updated_at')})")
        if rec.get("orders"):
            lines.append(f"  Orders: {', '.join(rec['orders'])}")
        if rec.get("skus"):
            lines.append(f"  SKUs: {', '.join(rec['skus'])}")
        if rec.get("preferences"):
            lines.append(f"  Preferences: {json.dumps(rec['preferences'], default=str)}")
        for n in (rec.get("notes") or [])[-3:]:
            lines.append(f"  Note: {n}")
    lines.append("</customer_memory>")
    return "\n".join(lines)


def sync_customer_memory_from_turn(
    *,
    user_input: str,
    assistant_reply: str,
    tool_outputs: list[dict[str, Any]] | None = None,
    path: Path = DEFAULT_CUSTOMER_MEMORY_PATH,
) -> list[str]:
    """Update customer records when get_order returns a customer or when a known customer is discussed."""
    touched: list[str] = []
    store = load_customer_store(path)

    for item in tool_outputs or []:
        out = item.get("output")
        if isinstance(out, dict) and out.get("customer"):
            cust_name = str(out["customer"]).strip()
            order_id = str(out.get("id") or "").strip().upper()
            skus: list[str] = []
            line_items = out.get("line_items")
            if isinstance(line_items, list):
                for li in line_items:
                    if isinstance(li, dict) and li.get("sku"):
                        skus.append(str(li["sku"]).strip().upper())

            status = str(out.get("status") or "").strip()
            note = f"Order {order_id} ({status})" if order_id and status else f"Viewed order {order_id}"
            update_customer_memory(
                cust_name,
                add_orders=[order_id] if order_id else None,
                add_skus=skus or None,
                add_note=note,
                path=path,
            )
            touched.append(cust_name)

    # Also update already-known customers if referenced in the turn
    combined = f"{user_input} {assistant_reply}".lower()
    found_skus = re.findall(r"\bMS-[A-Z]{2,4}-\d{4}\b", f"{user_input}\n{assistant_reply}")
    found_orders = re.findall(r"\bMS-\d+\b", f"{user_input}\n{assistant_reply}")
    for rec in store.values():
        cust_name = str(rec.get("customer_name") or "").strip()
        if cust_name and cust_name.lower() in combined and cust_name not in touched:
            update_customer_memory(
                cust_name,
                add_orders=found_orders or None,
                add_skus=found_skus or None,
                add_note=f"Q: {user_input[:100]} -> A: {' '.join((assistant_reply or '').split())[:120]}",
                path=path,
            )
            touched.append(cust_name)

    return touched