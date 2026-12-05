import csv
import sqlite3
from config import COLLECTION_NAME, SCRIPT_DIR
from hybrid_search import re_rank_search
import ast
import operator
import json
from typing import Any
import re
import time

OUTBOX_DIR = SCRIPT_DIR/ "outbox"

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


SEED_DATA_DIR = SCRIPT_DIR.parent / "seed_data"
CATALOG_PATH = SEED_DATA_DIR / "catalog.csv"
ORDERS_DB_PATH = SEED_DATA_DIR / "orders.db"

ALLOWED_FILTER_KEYS = {
    "sku",
    "name",
    "category",
    "specs",
    "min_price",
    "max_price",
    "min_stock",
}
STRING_FILTER_KEYS = {"sku", "name", "category", "specs"}
NUMERIC_FILTER_KEYS = {"min_price", "max_price", "min_stock"}


def _is_valid_number(value: Any, *, integer_only: bool = False) -> bool:
    """Return True for valid int/float values excluding bools and NaN/inf."""
    if isinstance(value, bool):
        return False
    if integer_only:
        return isinstance(value, int)
    if not isinstance(value, (int, float)):
        return False
    return value == value and value not in (float("inf"), float("-inf"))


def _require_non_empty_str(args: dict[str, Any], key: str) -> None:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' must be a non-empty string.")


def _validate_tool_args(tool_name: str, args: Any) -> None:
    """Validate arguments for known tools; raises ValueError or TypeError on invalid input."""
    if not isinstance(args, dict):
        raise TypeError("Tool arguments must be a dict.")

    if tool_name == "check_stock":
        _require_non_empty_str(args, "sku")

    elif tool_name == "get_order":
        _require_non_empty_str(args, "order_id")

    elif tool_name == "search_catalog":
        _require_non_empty_str(args, "query")

        filters = args.get("filters")
        if filters is not None:
            if not isinstance(filters, dict):
                raise TypeError("'filters' must be a dict or None.")

            unknown_keys = set(filters.keys()) - ALLOWED_FILTER_KEYS
            if unknown_keys:
                raise ValueError(f"Unknown filter key(s): {sorted(unknown_keys)}")

            for key in STRING_FILTER_KEYS:
                if key in filters and filters[key] is not None:
                    if not isinstance(filters[key], str):
                        raise TypeError(f"Filter '{key}' must be a string.")

            for key in NUMERIC_FILTER_KEYS:
                if key in filters and filters[key] is not None:
                    if not _is_valid_number(filters[key], integer_only=(key == "min_stock")):
                        expected = "an integer" if key == "min_stock" else "a valid number"
                        raise ValueError(f"Filter '{key}' must be {expected}.")

            min_stock = filters.get("min_stock")
            if min_stock is not None and min_stock < 0:
                raise ValueError("Filter 'min_stock' must be greater than or equal to 0.")

            min_price = filters.get("min_price")
            max_price = filters.get("max_price")
            if min_price is not None and max_price is not None and min_price > max_price:
                raise ValueError("Filter 'min_price' must be less than or equal to 'max_price'.")

    elif tool_name == "calculate":
        _require_non_empty_str(args, "expression")

    elif tool_name == "search_policies":
        _require_non_empty_str(args, "query")
    elif tool_name == "draft_email":
        _require_non_empty_str(args, "to")
        _require_non_empty_str(args, "subject")
        _require_non_empty_str(args, "body")
    else:
        raise ValueError(f"Unknown tool: '{tool_name}'.")

def check_stock(sku: str) -> dict:
    with open(CATALOG_PATH, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("sku", "").strip().upper() == sku.strip().upper():
                return row
    return {"error": f"SKU '{sku}' not found"}


def _to_float(value: object) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _to_int(value: object) -> int | None:
    num = _to_float(value)
    if num is None:
        return None
    try:
        return int(num)
    except (ValueError, TypeError):
        return None


def get_order(order_id: str) -> dict:
    clean_id = (order_id or "").strip().upper()
    if not clean_id:
        return {"error": "Order ID is required"}

    with sqlite3.connect(ORDERS_DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM orders WHERE UPPER(id) = ?",
            (clean_id,),
        ).fetchone()
        if not row:
            return {"error": f"Order '{order_id}' not found"}

        order_data = dict(row)
        raw_items = order_data.get("line_items")
        if isinstance(raw_items, str) and raw_items.strip():
            try:
                order_data["line_items"] = json.loads(raw_items)
            except json.JSONDecodeError:
                pass
        return order_data


def search_catalog(query: str, filters: dict | None = None) -> list[dict]:
    filters = filters or {}
    q = (query or "").lower().strip()
    results = []

    min_price = _to_float(filters.get("min_price")) if "min_price" in filters else None
    max_price = _to_float(filters.get("max_price")) if "max_price" in filters else None
    min_stock = _to_int(filters.get("min_stock")) if "min_stock" in filters else None

    with open(CATALOG_PATH, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            row_text = " ".join(str(v or "") for v in row.values()).lower()
            if q and q not in row_text:
                continue

            if filters.get("sku"):
                if str(filters["sku"]).strip().lower() not in str(row.get("sku", "")).lower():
                    continue

            if filters.get("name"):
                if str(filters["name"]).strip().lower() not in str(row.get("name", "")).lower():
                    continue

            if filters.get("category"):
                if str(filters["category"]).strip().lower() not in str(row.get("category", "")).lower():
                    continue

            if filters.get("specs"):
                if str(filters["specs"]).strip().lower() not in str(row.get("specs", "")).lower():
                    continue

            if min_price is not None:
                price_val = _to_float(row.get("unit_price"))
                if price_val is None or price_val < min_price:
                    continue

            if max_price is not None:
                price_val = _to_float(row.get("unit_price"))
                if price_val is None or price_val > max_price:
                    continue

            if min_stock is not None:
                stock_val = _to_int(row.get("stock"))
                if stock_val is None or stock_val < min_stock:
                    continue

            results.append(row)

    return results




def search_policies(query: str) -> list[dict]:
    return re_rank_search(collection_name=COLLECTION_NAME, question=query, top_k=5)

def _eval_ast_node(node: ast.AST) -> int | float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
        operand = _eval_ast_node(node.operand)
        return _SAFE_UNARYOPS[type(node.op)](operand)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ZeroDivisionError("Division by zero")
        result = _SAFE_BINOPS[type(node.op)](left, right)
        if isinstance(result, float) and (result != result or result in (float("inf"), float("-inf"))):
            raise ValueError("Non-finite result")
        return result
    raise ValueError("Unsupported expression")


def calculate(expression: str) -> int | float | str:
    if not isinstance(expression, str):
        return "Invalid expression"
    expr = expression.strip()
    if not expr:
        return "Invalid expression"
    try:
        tree = ast.parse(expr, mode="eval")
        result = _eval_ast_node(tree)
        return round(result, 6) if isinstance(result, float) else result
    except ZeroDivisionError:
        return "Division by zero"
    except Exception:
        return "Invalid expression"








def _slugify(text: str, max_len: int = 40) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip()).strip("_")
    return (cleaned or "draft")[:max_len]


def draft_email(to: str, subject: str, body: str) -> dict[str, Any]:
    """Saves an email draft to the local outbox/ directory without sending anything."""
    if not isinstance(to, str) or not to.strip():
        return {"error": "'to' must be a non-empty string."}
    if not isinstance(subject, str) or not subject.strip():
        return {"error": "'subject' must be a non-empty string."}
    if not isinstance(body, str) or not body.strip():
        return {"error": "'body' must be a non-empty string."}

    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    millis = int((time.time() % 1) * 1000)
    filename = f"{timestamp}_{millis:03d}_{_slugify(to, 24)}_{_slugify(subject, 30)}.json"
    draft_path = OUTBOX_DIR / filename

    payload = {
        "status": "draft_saved",
        "sent": False,
        "to": to.strip(),
        "subject": subject.strip(),
        "body": body,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    draft_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return {
        "status": "draft_saved",
        "sent": False,
        "file_path": str(draft_path),
        "to": payload["to"],
        "subject": payload["subject"],
    }