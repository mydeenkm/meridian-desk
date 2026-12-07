from __future__ import annotations

import re
from typing import Any


def build_tool_index(openai_tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Index OpenAI-format tool specs into compact metadata entries."""
    index: list[dict[str, Any]] = []
    for entry in openai_tools or []:
        fn = entry.get("function") or entry
        name = str(fn.get("name", "")).strip()
        if not name:
            continue
        desc = str(fn.get("description", "")).strip()
        params = fn.get("parameters") or {}
        props = list((params.get("properties") or {}).keys()) if isinstance(params, dict) else []
        index.append({
            "name": name,
            "summary": desc[:160],
            "params": props,
            "raw_spec": entry,
        })
    return index

def select_tools_on_demand(
    query: str,
    openai_tools: list[dict[str, Any]],
    *,
    max_tools: int = 4,
    always_include: list[str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Select only the most relevant tools for `query` to shrink tool-schema tokens."""
    total_count = len(openai_tools or [])
    if not openai_tools:
        return [], {
            "total_tools": 0,
            "selected_tools": 0,
            "selected_names": [],
        }

    index = build_tool_index(openai_tools)
    q_lower = (query or "").lower()
    tokens = set(re.findall(r"[a-z0-9_-]+", q_lower))

    has_order_id = bool(re.search(r"\b(?:ms-\d+|ord-\d+)\b", q_lower))
    has_sku = bool(re.search(r"\bms-[a-z]{2,4}-\d{4}\b", q_lower))
    wants_filesystem = bool(
        re.search(r"\b(?:file|files|folder|directory|path|notes\.md|read|write|edit|delete)\b", q_lower)
    )

    policy_triggers = {
        "policy", "policies", "return", "returns", "refund", "cancel",
        "cancellation", "damaged", "delayed", "shipping", "warranty",
        "credit", "hazmat", "backorder", "rule", "rules",
    }
    wants_policy = bool(tokens & policy_triggers) or any(
        phrase in q_lower for phrase in ("return policy", "cancellation policy", "damaged items", "delayed items")
    )

    domain_hints: dict[str, list[str]] = {
        "order": ["order", "orders", "status", "customer", "delivered", "shipment", "carrier"],
        "stock": ["stock", "inventory", "sku", "available", "quantity", "count", "in stock", "units"],
        "catalog": ["catalog", "product", "products", "price", "filter", "item", "under", "over"],
        "policy": list(policy_triggers),
        "calculate": ["calculate", "calc", "total", "discount", "math", "multiply", "sum", "percent", "cost"],
        "email": ["email", "draft", "mail", "send", "notify", "outbox"],
    }

    pinned = set(always_include or [])
    scored: list[tuple[int, str, dict[str, Any]]] = []

    for item in index:
        name_l = item["name"].lower()
        text_l = f"{name_l} {item['summary'].lower()} {' '.join(p.lower() for p in item['params'])}"
        score = 100 if item["name"] in pinned else 0

        if has_order_id and "order" in name_l:
            score += 25
        if has_sku and ("stock" in name_l or "catalog" in name_l):
            score += 20

        if wants_policy and ("policy" in name_l or "policies" in name_l):
            score += 40

        if name_l.startswith("filesystem_") and not wants_filesystem:
            score -= 15

        for tok in tokens:
            if len(tok) >= 3 and tok in name_l:
                score += 12
            elif len(tok) >= 4 and tok in text_l:
                score += 4

        for domain, hints in domain_hints.items():
            if any(h in q_lower for h in hints) and (domain in name_l or domain in text_l):
                score += 10

        scored.append((score, item["name"], item["raw_spec"]))

    scored.sort(key=lambda pair: (-pair[0], pair[1]))
    chosen = [spec for score, _, spec in scored[:max_tools] if score > 0]

    if not chosen:
        chosen = [spec for _, _, spec in scored[: min(2, len(scored))]]

    selected_names = [
        (s.get("function") or s).get("name", "unknown") for s in chosen
    ]
    meta = {
        "total_tools": total_count,
        "selected_tools": len(chosen),
        "selected_names": selected_names,
    }
    return chosen, meta