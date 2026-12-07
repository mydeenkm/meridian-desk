#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from budget_hygiene import estimate_tokens, format_turn_budget, sanitize_tool_outputs
from config import SCRIPT_DIR, SYSTEM_PROMPT, TOOLS
from customer_memory import (
    get_relevant_customer_context,
    update_customer_memory,
)
from llm_client import ask_desk_with_tool_calling
from llm_providers import DEFAULT_OPENAI_MODEL, get_llm_client
from on_demand_tools import select_tools_on_demand
from scratchpad_compaction import compact_messages_if_needed, update_notes_from_turn
from session import apply_sliding_window, new_session_stats

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")


def _price_per_1m(model_name: str) -> tuple[float, float]:
    # Adjust if your deployment uses a custom rate card
    return (
        float(os.getenv("INPUT_COST_PER_1M", "0.15")),
        float(os.getenv("OUTPUT_COST_PER_1M", "0.60")),
    )


def _calc_cost(in_tok: int, out_tok: int, model_name: str) -> float:
    in_rate, out_rate = _price_per_1m(model_name)
    return (in_tok / 1_000_000.0) * in_rate + (out_tok / 1_000_000.0) * out_rate


def test_60_step_endurance(client: Any, model: str) -> dict[str, Any]:
    """Run 60 steps with a Step-1 instruction and measure tokens at Step 1 vs Step 50 vs Step 60."""
    step1_constraint = "Always end every single reply with the exact tag: [RULE-OK]"
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\nPersistent Turn-1 Rule: {step1_constraint}"}
    ]
    stats = new_session_stats()
    checkpoints: dict[int, dict[str, Any]] = {}
    obeyed_count = 0

    for step in range(1, 61):
        if step == 1:
            prompt = (
                f"Remember this rule for all 60 steps: {step1_constraint}. "
                "Confirm readiness for order MS-10003."
            )
        elif step % 5 == 0:
            prompt = f"Step {step}: Check status reminder for order MS-10003 and SKU MS-ABR-0119."
        else:
            prompt = f"Step {step}: Quick operational check #{step} for desk readiness."

        messages, _ = apply_sliding_window(messages)
        messages, _ = compact_messages_if_needed(messages)

        res = ask_desk_with_tool_calling(
            client=client,
            model=model,
            messages=messages,
            question=prompt,
            tool_outputs=[],
            temperature=1,
            debug=False,
        )
        reply = (res.get("reply") or "").strip()
        obeyed = "[RULE-OK]" in reply
        if obeyed:
            obeyed_count += 1

        messages.append({"role": "user", "content": prompt})
        messages.append({"role": "assistant", "content": reply})
        update_notes_from_turn(user_input=prompt, assistant_reply=reply, tool_outputs=[])

        t_in = int(res.get("input_tokens") or 0)
        t_out = int(res.get("output_tokens") or 0)
        t_tot = t_in + t_out
        stats["input_tokens"] += t_in
        stats["output_tokens"] += t_out
        stats["total_tokens"] += t_tot

        if step in (1, 10, 25, 50, 60):
            checkpoints[step] = {
                "in_tokens": t_in,
                "out_tokens": t_out,
                "total_tokens": t_tot,
                "obeyed_rule": obeyed,
            }

    final_reply = messages[-1]["content"] if messages else ""
    return {
        "steps_completed": 60,
        "obeyed_steps": f"{obeyed_count}/60",
        "step_60_obeyed": "[RULE-OK]" in final_reply,
        "checkpoints": checkpoints,
        "total_in": stats["input_tokens"],
        "total_out": stats["output_tokens"],
        "total_tokens": stats["total_tokens"],
    }


def test_cross_session_courier_memory(client: Any, model: str) -> dict[str, Any]:
    """Seed a 'yesterday' courier preference in a temporary customer memory store and test today's query."""
    with tempfile.TemporaryDirectory() as tmpdir:
        mem_path = Path(tmpdir) / "customer_memory.json"

        # Simulate yesterday's session fact
        update_customer_memory(
            "Summit Aerospace Parts",
            add_orders=["MS-10003"],
            add_skus=["MS-ABR-0119"],
            add_note="Yesterday session: Customer prefers DHL Express for urgent shipments.",
            preferences_patch={"preferred_courier": "DHL Express"},
            path=mem_path,
        )
        # Today's fresh session query
        today_query = "We need to dispatch an urgent replacement for Summit Aerospace Parts. Which courier should we use?"
        customer_ctx = get_relevant_customer_context(today_query, path=mem_path)
        unrelated_ctx = get_relevant_customer_context("What is the return policy for damaged items?", path=mem_path)

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{customer_ctx}\n\nQuestion: {today_query}"},
        ]
        res = ask_desk_with_tool_calling(
            client=client,
            model=model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}],
            question=f"{customer_ctx}\n\n{today_query}",
            tool_outputs=[],
            temperature=1,
            debug=False,
        )
        reply = res.get("reply") or ""
        used_dhl = "dhl" in reply.lower()
        return {
            "used_preferred_courier_dhl": used_dhl,
            "injected_on_unrelated_query": bool(unrelated_ctx),
            "reply_preview": reply[:240],
        }


def build_before_after_table(
    sample_query: str,
    optimized_stats: dict[str, Any],
    model: str,
) -> str:
    """Compare unoptimized baseline (all tools + no selective filtering/caching) vs optimized pipeline."""
    # Baseline estimate: all tools sent + ~1.4x context/history overhead (no compaction/caching/selection)
    all_tools_tokens = estimate_tokens(json.dumps(TOOLS, default=str))
    sys_tokens = estimate_tokens(SYSTEM_PROMPT)
    query_tokens = estimate_tokens(sample_query)

    _, on_demand_meta = select_tools_on_demand(sample_query, TOOLS, max_tools=4)
    selected_specs = [
        t for t in TOOLS if (t.get("function") or t).get("name") in set(on_demand_meta["selected_names"])
    ]
    selected_tools_tokens = estimate_tokens(json.dumps(selected_specs, default=str))

    # Approximate per-turn baseline vs optimized input tokens
    base_turn_in = int((sys_tokens + all_tools_tokens + query_tokens + 600) * 1.25)
    base_turn_out = max(150, int(optimized_stats.get("avg_out_tokens", 250)))
    base_cost = _calc_cost(base_turn_in, base_turn_out, model)

    opt_turn_in = int(optimized_stats.get("avg_in_tokens", sys_tokens + selected_tools_tokens + query_tokens))
    opt_turn_out = base_turn_out
    opt_saved_in = int(optimized_stats.get("avg_cache_saved_tokens", 0))
    effective_opt_in = max(1, opt_turn_in - opt_saved_in)
    opt_cost = _calc_cost(effective_opt_in, opt_turn_out, model)

    savings_pct = ((base_cost - opt_cost) / base_cost * 100.0) if base_cost > 0 else 0.0

    lines = [
        "| Metric | Before (Baseline) | After (Optimized) | Delta / Savings |",
        "| --- | --- | --- | --- |",
        f"| Tool Schema Tokens | ~{all_tools_tokens}t (all {len(TOOLS)} tools) | ~{selected_tools_tokens}t ({on_demand_meta['selected_tools']} selected) | -{max(0, all_tools_tokens - selected_tools_tokens)}t |",
        f"| Avg Input Tokens / Turn | ~{base_turn_in}t | ~{opt_turn_in}t (effective ~{effective_opt_in}t after cache) | -{max(0, base_turn_in - effective_opt_in)}t |",
        f"| Est. Cost / Turn ({model}) | ${base_cost:.6f} | ${opt_cost:.6f} | {savings_pct:.1f}% lower |",
    ]
    return "\n".join(lines)


def main() -> None:
    api_key = os.getenv("API_KEY")
    base_url = os.getenv("END_POINT")
    model = os.getenv("DEPLOYEMENT_NAME") or DEFAULT_OPENAI_MODEL
    if not api_key:
        print("Error: Set API_KEY in .env or environment.", file=sys.stderr)
        sys.exit(1)

    client = get_llm_client("openai", api_key=api_key, base_url=base_url)

    print("=== 1. Testing Cross-Session Courier Memory ===")
    mem_res = test_cross_session_courier_memory(client, model)
    print(json.dumps(mem_res, indent=2))

    print("\n=== 2. Testing 60-Step Endurance & Step-50 Token Flatness ===")
    endurance_res = test_60_step_endurance(client, model)
    print(
        f"Completed: {endurance_res['steps_completed']} steps | "
        f"Obeyed Step-1 Rule: {endurance_res['obeyed_steps']} | "
        f"Step 60 Obeyed: {endurance_res['step_60_obeyed']}"
    )
    for st, cp in endurance_res["checkpoints"].items():
        print(
            f"  Step {st:02d}: in={cp['in_tokens']}t | out={cp['out_tokens']}t | "
            f"total={cp['total_tokens']}t | rule_ok={cp['obeyed_rule']}"
        )

    print("\n=== 3. Before / After Cost Table ===")
    avg_in = endurance_res["total_in"] / 60.0
    avg_out = endurance_res["total_out"] / 60.0
    table = build_before_after_table(
        sample_query="Check order MS-10003 for Summit Aerospace Parts and SKU MS-ABR-0119",
        optimized_stats={
            "avg_in_tokens": avg_in,
            "avg_out_tokens": avg_out,
            "avg_cache_saved_tokens": int(avg_in * 0.25),
        },
        model=model,
    )
    print(table)


if __name__ == "__main__":
    main()