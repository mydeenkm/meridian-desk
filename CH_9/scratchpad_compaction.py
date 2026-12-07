from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_NOTES_PATH = Path(__file__).resolve().parent / "notes.md"
DEFAULT_COMPACTION_TOKEN_THRESHOLD = 3500


def _est_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text) / 3.8))


def init_notes_file(notes_path: Path = DEFAULT_NOTES_PATH, goal: str = "") -> Path:
    """Ensure notes.md exists with a structured scratchpad layout."""
    notes_path.parent.mkdir(parents=True, exist_ok=True)
    if not notes_path.exists():
        template = (
            "# Meridian Desk Working Scratchpad (`notes.md`)\n\n"
            "## Current Goal\n"
            f"{goal or '- (none recorded yet)'}\n\n"
            "## Key IDs & Entities\n"
            "- (none yet)\n\n"
            "## Decisions Made\n"
            "- (none yet)\n\n"
            "## Progress & Findings\n"
            "- (none yet)\n\n"
            "## Open Items\n"
            "- (none yet)\n"
        )
        notes_path.write_text(template, encoding="utf-8")
    return notes_path


def read_notes(notes_path: Path = DEFAULT_NOTES_PATH) -> str:
    """Read current scratchpad contents from disk."""
    init_notes_file(notes_path)
    return notes_path.read_text(encoding="utf-8")


def update_notes_from_turn(
    *,
    user_input: str,
    assistant_reply: str,
    tool_outputs: list[dict[str, Any]] | None = None,
    notes_path: Path = DEFAULT_NOTES_PATH,
) -> str:
    """Append/update progress, discovered IDs, and recent turn notes in notes.md."""
    init_notes_file(notes_path)
    current = notes_path.read_text(encoding="utf-8")
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    combined_blob = f"{user_input}\n{assistant_reply}\n{json.dumps(tool_outputs or [], default=str)}"
    found_ids = sorted(set(
        re.findall(r"\b(?:MS-\d+|ORD-\d+|SKU-[A-Z0-9-]+|art_[a-zA-Z0-9_-]+)\b", combined_blob)
    ))

    id_line = f"- [{ts}] IDs seen: {', '.join(found_ids)}" if found_ids else f"- [{ts}] No new IDs detected"
    summary_snip = " ".join((assistant_reply or "").split())[:220]
    progress_line = f"- [{ts}] Q: {user_input[:120]} -> A: {summary_snip}"

    if "## Key IDs & Entities" in current:
        current = current.replace(
            "## Key IDs & Entities\n",
            f"## Key IDs & Entities\n{id_line}\n",
            1,
        )
    if "## Progress & Findings" in current:
        current = current.replace(
            "## Progress & Findings\n",
            f"## Progress & Findings\n{progress_line}\n",
            1,
        )

    notes_path.write_text(current, encoding="utf-8")
    return current


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    return _est_tokens(json.dumps(messages or [], default=str))


def compact_messages_if_needed(
    messages: list[dict[str, Any]],
    *,
    token_threshold: int = DEFAULT_COMPACTION_TOKEN_THRESHOLD,
    keep_recent_messages: int = 4,
    notes_path: Path = DEFAULT_NOTES_PATH,
) -> tuple[list[dict[str, Any]], bool]:
    """Summarize older turns past threshold while preserving goal, IDs, decisions, open items, and notes.md."""
    if not messages or len(messages) <= keep_recent_messages + 1:
        return messages, False

    total_est = estimate_messages_tokens(messages)
    if total_est <= token_threshold:
        return messages, False

    system_msg = messages[0] if messages[0].get("role") == "system" else None
    body_msgs = messages[1:] if system_msg else list(messages)

    if len(body_msgs) <= keep_recent_messages:
        return messages, False

    older_msgs = body_msgs[:-keep_recent_messages]
    recent_msgs = body_msgs[-keep_recent_messages:]

    older_text = json.dumps(older_msgs, default=str)
    ids = sorted(set(
        re.findall(r"\b(?:MS-\d+|ORD-\d+|SKU-[A-Z0-9-]+|art_[a-zA-Z0-9_-]+)\b", older_text)
    ))

    goals: list[str] = []
    decisions_or_findings: list[str] = []
    for m in older_msgs:
        role = m.get("role", "")
        raw_c = m.get("content", "")
        txt = raw_c if isinstance(raw_c, str) else json.dumps(raw_c, default=str)
        clean_txt = txt.split("Question:", 1)[1].strip() if "Question:" in txt else txt.strip()
        if role == "user" and clean_txt:
            goals.append(clean_txt[:140])
        elif role == "assistant" and clean_txt:
            decisions_or_findings.append(clean_txt[:160])

    scratchpad_snapshot = read_notes(notes_path)[-1500:]

    compacted_summary = (
        "[COMPACTED CONTEXT — STALE RAW TOOL RESULTS CLEARED]\n"
        f"- Goal(s) & Prior Requests: {' | '.join(goals[-3:]) if goals else 'N/A'}\n"
        f"- Preserved IDs: {', '.join(ids) if ids else 'None'}\n"
        f"- Prior Decisions / Findings: {' | '.join(decisions_or_findings[-3:]) if decisions_or_findings else 'N/A'}\n"
        f"- Open Items & Scratchpad (`notes.md` reread):\n{scratchpad_snapshot}"
    )

    rebuilt: list[dict[str, Any]] = []
    if system_msg:
        rebuilt.append(system_msg)
    rebuilt.append({"role": "user", "content": compacted_summary})
    rebuilt.append({
        "role": "assistant",
        "content": "Understood. I have preserved the goal, IDs, prior findings, and re-read notes.md.",
    })
    rebuilt.extend(recent_msgs)
    return rebuilt, True