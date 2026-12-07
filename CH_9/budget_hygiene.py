from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_SPILL_DIR = Path(__file__).resolve().parent / "artifacts"
DEFAULT_MAX_INLINE_CHARS = 3500


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~3.8 chars per token)."""
    if not text:
        return 0
    return max(1, int(len(text) / 3.8))


def sanitize_tool_outputs(
    tool_outputs: list[dict[str, Any]],
    *,
    spill_dir: Path = DEFAULT_SPILL_DIR,
    max_inline_chars: int = DEFAULT_MAX_INLINE_CHARS,
    debug: bool = False,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Spill oversized tool outputs to disk and replace raw payloads with handle + preview."""
    cleaned: list[dict[str, Any]] = []
    spilled_handles: list[str] = []

    for item in tool_outputs or []:
        output = item.get("output")
        serialized = output if isinstance(output, str) else json.dumps(output, indent=2, default=str)
        if len(serialized) <= max_inline_chars:
            cleaned.append(item)
            continue

        spill_dir.mkdir(parents=True, exist_ok=True)
        tool_name = str(item.get("tool_name", "tool"))
        digest = hashlib.sha256(
            f"{tool_name}:{len(serialized)}:{serialized[:200]}".encode("utf-8")
        ).hexdigest()[:12]
        safe_tool = re.sub(r"[^a-zA-Z0-9_-]", "_", tool_name)[:20] or "tool"
        handle = f"art_{safe_tool}_{digest}"
        artifact_path = spill_dir / f"{handle}.json"
        artifact_path.write_text(serialized, encoding="utf-8")
        spilled_handles.append(handle)

        if debug:
            print(f"[DEBUG] Spilled {tool_name} ({len(serialized)} chars) -> {artifact_path}")

        cleaned.append({
            **item,
            "output": {
                "spilled": True,
                "handle": handle,
                "artifact_path": str(artifact_path),
                "original_chars": len(serialized),
                "original_est_tokens": estimate_tokens(serialized),
                "preview": serialized[:600] + ("..." if len(serialized) > 600 else ""),
            },
        })

    return cleaned, spilled_handles


def format_turn_budget(
    *,
    turn_num: int,
    system_prompt: str,
    tools_schema: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tool_outputs: list[dict[str, Any]],
    turn_in_tokens: int,
    turn_out_tokens: int,
    spilled_handles: list[str] | None = None,
    cache_read_tokens: int = 0,
    cache_saved_tokens: int = 0,
) -> str:
    """Format a single-line budget breakdown across system, tools, history, tool results, and cache."""
    sys_chars = len(system_prompt or "")
    tools_chars = len(json.dumps(tools_schema or [], default=str))
    hist_chars = len(json.dumps(messages or [], default=str))
    results_chars = len(json.dumps(tool_outputs or [], default=str))

    sys_t = estimate_tokens("x" * sys_chars)
    tools_t = estimate_tokens("x" * tools_chars)
    hist_t = estimate_tokens("x" * hist_chars)
    results_t = estimate_tokens("x" * results_chars)
    est_total_t = sys_t + tools_t + hist_t + results_t

    handles = spilled_handles or []
    spill_note = f" | spilled={len(handles)} ({', '.join(handles)})" if handles else ""

    cache_read_val = max(0, int(cache_read_tokens or 0))
    cache_saved_val = max(0, int(cache_saved_tokens or 0))
    cache_note = (
        f" | cache_read={cache_read_val}t (saved~{cache_saved_val}t)"
        if (cache_read_val > 0 or cache_saved_val > 0)
        else ""
    )

    return (
        f"[Budget Turn {turn_num:02d}] "
        f"sys~{sys_t}t | tools~{tools_t}t | hist~{hist_t}t | results~{results_t}t | "
        f"est_total~{est_total_t}t | api={turn_in_tokens}in/{turn_out_tokens}out{cache_note}{spill_note}"
    )