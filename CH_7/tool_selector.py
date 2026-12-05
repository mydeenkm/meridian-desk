import json
import os
import time
from typing import Any

from dotenv import load_dotenv

from config import (
    DESK_TOOL_MAX_COST,
    DESK_TOOL_MAX_STEPS,
    DESK_TOOL_MAX_TOKENS,
    DESK_TOOL_TIMEOUT_SEC,
    SCRIPT_DIR,
    TOOL_SELECTOR_SYSTEM_PROMPT,
    TOOLS,
)
from llm_providers import DEFAULT_BEDROCK_CLAUDE_MODEL, get_llm_client
from tools import (
    _validate_tool_args,
    calculate,
    check_stock,
    draft_email,
    get_order,
    search_catalog,
    search_policies,
)

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")

TOOL_REGISTRY = {
    "check_stock": check_stock,
    "get_order": get_order,
    "search_catalog": search_catalog,
    "calculate": calculate,
    "search_policies": search_policies,
    "draft_email": draft_email,
}


def _build_bedrock_tool_config(openai_tools: list[dict[str, Any]]) -> dict[str, Any]:
    specs = []
    for item in openai_tools:
        fn = item.get("function", item)
        specs.append({
            "toolSpec": {
                "name": fn["name"],
                "description": fn.get("description", ""),
                "inputSchema": {
                    "json": fn.get("parameters", {"type": "object", "properties": {}})
                },
            }
        })
    return {"tools": specs}


def _format_result_size(output: Any) -> str:
    if isinstance(output, list):
        return f"items={len(output)}"
    if isinstance(output, dict):
        return f"keys={len(output)}"
    serialized = json.dumps(output, default=str)
    return f"chars={len(serialized)}"


def _summarize_tool_output(output: Any) -> str:
    size_str = _format_result_size(output)
    if isinstance(output, dict) and "error" in output:
        return f"error={output['error']} ({size_str})"
    if isinstance(output, list):
        return f"list(len={len(output)}, {size_str})"
    if isinstance(output, dict):
        keys = ", ".join(list(output.keys())[:5])
        return f"dict(keys=[{keys}], {size_str})"
    return f"{str(output)[:100]} ({size_str})"


def _log_tool_call(
    tool_name: str,
    args: Any,
    output: Any,
    elapsed_ms: float,
    debug: bool = False,
) -> None:
    is_err = isinstance(output, dict) and "error" in output
    status = "ERROR" if is_err else "OK"
    summary = _summarize_tool_output(output)
    if debug:
        print(
            f"[DEBUG] Tool Call [{status}] {tool_name} ({elapsed_ms:.1f} ms) | "
            f"args={json.dumps(args, default=str)} | {summary}"
        )
    else:
        print(f"[Tool] {tool_name} [{status}] ({elapsed_ms:.1f} ms) -> {summary}")


def _log_step_trace(
    step: int,
    step_outputs: list[dict],
    metrics: dict[str, Any],
    stop_reason: str,
    debug: bool = False,
) -> None:
    in_tok = metrics.get("input_tokens", 0)
    out_tok = metrics.get("output_tokens", 0)
    lat_ms = metrics.get("latency", 0.0) * 1000.0
    if not step_outputs:
        trace_line = (
            f"[Trace Step {step}] tool=none | args={{}} | size=none | "
            f"tokens={in_tok}in/{out_tok}out ({in_tok + out_tok} tot) | {lat_ms:.1f}ms | {stop_reason}"
        )
        print(trace_line if debug else f"  Step {step}: no tool call ({in_tok}in/{out_tok}out)")
        return

    for item in step_outputs:
        t_name = item.get("tool_name", "unknown")
        t_args = item.get("arguments", {})
        size_str = _format_result_size(item.get("output"))
        line = (
            f"[Trace Step {step}] tool={t_name} | args={json.dumps(t_args, default=str)} | "
            f"size={size_str} | tokens={in_tok}in/{out_tok}out ({in_tok + out_tok} tot) | {lat_ms:.1f}ms"
        )
        if debug:
            print(line)
        else:
            print(f"  Step {step}: {t_name} ({size_str}, {in_tok}in/{out_tok}out)")


def _execute_single_tool(tool_call: dict[str, Any], debug: bool = False) -> dict:
    call_start = time.perf_counter()
    call_id = tool_call.get("toolUseId", "") or ""
    tool_name = tool_call.get("name", "") or "unknown"
    parsed_args: Any = tool_call.get("input")
    if parsed_args is None:
        parsed_args = {}

    try:
        _validate_tool_args(tool_name, parsed_args)
        tool_fn = TOOL_REGISTRY.get(tool_name)
        if tool_fn is None:
            output: Any = {"error": f"Unsupported tool '{tool_name}'"}
        else:
            try:
                if tool_name == "check_stock":
                    output = tool_fn(sku=parsed_args["sku"])
                elif tool_name == "get_order":
                    output = tool_fn(order_id=parsed_args["order_id"])
                elif tool_name == "search_catalog":
                    output = tool_fn(
                        query=parsed_args["query"],
                        filters=parsed_args.get("filters"),
                    )
                elif tool_name == "calculate":
                    output = tool_fn(expression=parsed_args["expression"])
                elif tool_name == "search_policies":
                    output = tool_fn(query=parsed_args["query"])
                elif tool_name == "draft_email":
                    output = tool_fn(
                        to=parsed_args["to"],
                        subject=parsed_args["subject"],
                        body=parsed_args["body"],
                    )
            except Exception as exc:
                output = {"error": f"Tool '{tool_name}' failed: {exc}"}
    except (ValueError, TypeError) as exc:
        output = {"error": str(exc)}

    elapsed_ms = (time.perf_counter() - call_start) * 1000.0
    _log_tool_call(
        tool_name=tool_name,
        args=parsed_args if isinstance(parsed_args, dict) else {"raw": parsed_args},
        output=output,
        elapsed_ms=elapsed_ms,
        debug=debug,
    )

    return {
        "tool_call_id": call_id,
        "tool_name": tool_name,
        "arguments": parsed_args,
        "output": output,
    }


def _canonical_tool_call_key(tool_name: str, parsed_args: Any) -> str:
    """Builds a deterministic key for detecting repeated calls with identical arguments."""
    try:
        normalized_args = json.dumps(parsed_args, sort_keys=True, default=str)
    except Exception:
        normalized_args = str(parsed_args)
    return f"{tool_name}:{normalized_args}"


def run_agent_loop(query, messages, client, model_id, tool_config, debug):
    start_time = time.perf_counter()
    kwargs: dict[str, Any] = {
        "modelId": model_id,
        "messages": messages,
        "system": [{"text": TOOL_SELECTOR_SYSTEM_PROMPT}],
        "inferenceConfig": {
            "maxTokens": 2048,
        },
    }
    if tool_config and tool_config.get("tools"):
        kwargs["toolConfig"] = tool_config

    response = client.converse(**kwargs)
    latency = time.perf_counter() - start_time
    usage = response.get("usage", {})
    metrics = {
        "input_tokens": usage.get("inputTokens", 0) or 0,
        "output_tokens": usage.get("outputTokens", 0) or 0,
        "latency": latency,
        "cost": 0.0,
    }

    output_msg = response["output"]["message"]
    stop_reason = response.get("stopReason")
    content_blocks = output_msg.get("content", [])
    tool_uses = [b["toolUse"] for b in content_blocks if "toolUse" in b]

    if stop_reason != "tool_use" or not tool_uses:
        return True, [], metrics, output_msg

    tool_outputs = [_execute_single_tool(tc, debug=debug) for tc in tool_uses]
    return False, tool_outputs, metrics, output_msg


def select_and_run_tools(
    query: str,
    debug: bool = False,
) -> tuple[list[dict], dict]:
    """Runs AWS Bedrock Claude Converse tool loop with step, token/cost budget, timeout, and duplicate guards.

    Returns `(all_tool_outputs, total_metrics)`.
    """
    model_id = (
        os.getenv("BEDROCK_CLAUDE_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_CLAUDE_MODEL
    )

    max_steps = DESK_TOOL_MAX_STEPS
    max_tokens = DESK_TOOL_MAX_TOKENS
    max_cost = DESK_TOOL_MAX_COST
    timeout_sec = DESK_TOOL_TIMEOUT_SEC

    client = get_llm_client("bedrock")
    tool_config = _build_bedrock_tool_config(TOOLS) if TOOLS else None

    messages: list[dict[str, Any]] = [
        {"role": "user", "content": [{"text": query}]}
    ]
    all_tool_outputs: list[dict] = []
    seen_calls: set[str] = set()
    loop_start = time.monotonic()

    total_metrics = {
        "input_tokens": 0,
        "output_tokens": 0,
        "latency": 0.0,
        "cost": 0.0,
        "stop_reason": "completed",
    }

    for step in range(1, max_steps + 1):
        elapsed = time.monotonic() - loop_start
        if elapsed >= timeout_sec:
            total_metrics["stop_reason"] = "wall_clock_timeout"
            if debug:
                print(f"[DEBUG] Stopping tool loop: wall-clock timeout ({elapsed:.2f}s >= {timeout_sec}s).")
            break

        used_tokens = total_metrics["input_tokens"] + total_metrics["output_tokens"]
        if used_tokens >= max_tokens:
            total_metrics["stop_reason"] = "token_budget_exceeded"
            if debug:
                print(f"[DEBUG] Stopping tool loop: token budget reached ({used_tokens} >= {max_tokens}).")
            break

        if total_metrics["cost"] >= max_cost:
            total_metrics["stop_reason"] = "cost_budget_exceeded"
            if debug:
                print(f"[DEBUG] Stopping tool loop: cost budget reached (${total_metrics['cost']:.6f} >= ${max_cost:.6f}).")
            break

        is_final, step_outputs, metrics, assistant_msg = run_agent_loop(
            query, messages, client, model_id, tool_config, debug=debug
        )
        total_metrics["input_tokens"] += metrics.get("input_tokens", 0)
        total_metrics["output_tokens"] += metrics.get("output_tokens", 0)
        total_metrics["latency"] += metrics.get("latency", 0.0)
        total_metrics["cost"] += metrics.get("cost", 0.0)

        filtered_outputs: list[dict] = []
        duplicate_detected = False
        for tool_res in step_outputs:
            t_name = tool_res.get("tool_name", "unknown")
            t_args = tool_res.get("arguments", {})
            call_key = _canonical_tool_call_key(t_name, t_args)

            if call_key in seen_calls:
                duplicate_detected = True
                if debug:
                    print(f"[DEBUG] Duplicate tool call detected: {call_key}")
                filtered_outputs.append({
                    **tool_res,
                    "output": {"error": f"Duplicate tool call skipped: {t_name} with identical arguments already executed."},
                })
            else:
                seen_calls.add(call_key)
                filtered_outputs.append(tool_res)
                all_tool_outputs.append(tool_res)

        step_reason = "final_response" if is_final else ("duplicate_call" if duplicate_detected else "tool_use")
        _log_step_trace(
            step=step,
            step_outputs=filtered_outputs,
            metrics=metrics,
            stop_reason=step_reason,
            debug=debug,
        )

        if is_final:
            total_metrics["stop_reason"] = "model_finished"
            break

        if assistant_msg is None or not step_outputs:
            total_metrics["stop_reason"] = "no_tool_calls"
            break

        messages.append(assistant_msg)

        result_blocks: list[dict[str, Any]] = []
        for tool_res in filtered_outputs:
            call_id = tool_res.get("tool_call_id")
            if call_id:
                out_val = tool_res.get("output")
                is_err = isinstance(out_val, dict) and "error" in out_val
                if isinstance(out_val, dict):
                    content_item = [{"json": out_val}]
                elif isinstance(out_val, list):
                    content_item = [{"json": {"results": out_val}}]
                else:
                    content_item = [{"text": str(out_val)}]

                block: dict[str, Any] = {
                    "toolUseId": call_id,
                    "content": content_item,
                }
                if is_err:
                    block["status"] = "error"
                result_blocks.append({"toolResult": block})

        if result_blocks:
            messages.append({"role": "user", "content": result_blocks})

        if duplicate_detected:
            total_metrics["stop_reason"] = "repeated_tool_call"
            if debug:
                print("[DEBUG] Stopping tool loop after repeated tool call.")
            break

        if time.monotonic() - loop_start >= timeout_sec:
            total_metrics["stop_reason"] = "wall_clock_timeout"
            if debug:
                print("[DEBUG] Stopping tool loop: wall-clock timeout reached.")
            break

        if (total_metrics["input_tokens"] + total_metrics["output_tokens"]) >= max_tokens:
            total_metrics["stop_reason"] = "token_budget_exceeded"
            if debug:
                print("[DEBUG] Stopping tool loop: token budget reached.")
            break

        if total_metrics["cost"] >= max_cost:
            total_metrics["stop_reason"] = "cost_budget_exceeded"
            if debug:
                print("[DEBUG] Stopping tool loop: cost budget reached.")
            break

        if step == max_steps:
            total_metrics["stop_reason"] = "max_steps_reached"
            if debug:
                print(f"[DEBUG] Reached max_steps={max_steps} in tool loop.")

    return all_tool_outputs, total_metrics