import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastmcp import Client
from prompt_cache import (
    build_cached_bedrock_system,
    build_cached_bedrock_tool_config,
    extract_cache_metrics,
)
from config import (
    DESK_TOOL_MAX_COST,
    DESK_TOOL_MAX_STEPS,
    DESK_TOOL_MAX_TOKENS,
    DESK_TOOL_TIMEOUT_SEC,
    SCRIPT_DIR,
    TOOL_SELECTOR_SYSTEM_PROMPT,
)
from llm_providers import DEFAULT_BEDROCK_CLAUDE_MODEL, get_llm_client
from on_demand_tools import select_tools_on_demand

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")

MCP_SERVERS_CONFIG_PATH = SCRIPT_DIR / "MCP" / "servers.json"


def _load_mcp_config(config_path: Path = MCP_SERVERS_CONFIG_PATH) -> dict[str, Any]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def _mcp_tool_to_openai_spec(tool: Any) -> dict[str, Any]:
    schema = (
        getattr(tool, "input_schema", None)
        or getattr(tool, "inputSchema", None)
        or {"type": "object", "properties": {}}
    )
    raw_desc = (getattr(tool, "description", "") or "").strip()
    description = raw_desc or f"MCP tool: {tool.name}"
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": description,
            "parameters": schema,
        },
    }


def _extract_mcp_result(result: Any) -> Any:
    if getattr(result, "structured_content", None) is not None:
        sc = result.structured_content
        if isinstance(sc, dict) and set(sc.keys()) == {"result"}:
            return sc["result"]
        return sc

    contents = getattr(result, "content", None) or []
    texts = [getattr(c, "text", "") for c in contents if getattr(c, "text", None)]
    if not texts:
        return {}
    joined = "\n".join(texts)
    try:
        return json.loads(joined)
    except json.JSONDecodeError:
        return joined


async def _list_mcp_tools_with_client(mcp_client: Client) -> list[dict[str, Any]]:
    tools = await mcp_client.list_tools()
    return [_mcp_tool_to_openai_spec(t) for t in tools]


async def _call_mcp_tool_with_client(
    mcp_client: Client,
    tool_name: str,
    arguments: dict[str, Any],
) -> Any:
    raw_res = await mcp_client.call_tool(tool_name, arguments)
    if getattr(raw_res, "is_error", False):
        err_val = _extract_mcp_result(raw_res)
        return {"error": str(err_val) or f"MCP tool '{tool_name}' returned an error"}
    return _extract_mcp_result(raw_res)


def _build_bedrock_tool_config(openai_tools: list[dict[str, Any]]) -> dict[str, Any]:
    return build_cached_bedrock_tool_config(openai_tools, enable_cache=True)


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


async def _execute_mcp_batch_async(
    mcp_client: Client,
    tool_calls: list[dict[str, Any]],
    debug: bool = False,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for tc in tool_calls:
        call_id = tc.get("toolUseId", "") or ""
        tool_name = tc.get("name", "") or "unknown"
        parsed_args = tc.get("input")
        if not isinstance(parsed_args, dict):
            parsed_args = {}

        start_t = time.perf_counter()
        try:
            output: Any = await _call_mcp_tool_with_client(mcp_client, tool_name, parsed_args)
        except Exception as exc:
            output = {"error": f"Tool '{tool_name}' failed: {exc}"}

        elapsed_ms = (time.perf_counter() - start_t) * 1000.0
        _log_tool_call(
            tool_name=tool_name,
            args=parsed_args,
            output=output,
            elapsed_ms=elapsed_ms,
            debug=debug,
        )
        results.append({
            "tool_call_id": call_id,
            "tool_name": tool_name,
            "arguments": parsed_args,
            "output": output,
        })
    return results


def _canonical_tool_call_key(tool_name: str, parsed_args: Any) -> str:
    try:
        normalized_args = json.dumps(parsed_args, sort_keys=True, default=str)
    except Exception:
        normalized_args = str(parsed_args)
    return f"{tool_name}:{normalized_args}"

async def _converse_once(
    messages: list[dict[str, Any]],
    bedrock_client: Any,
    model_id: str,
    tool_config: dict[str, Any] | None,
    *,
    is_warm_prefix: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    start_time = time.perf_counter()
    system_blocks = build_cached_bedrock_system(TOOL_SELECTOR_SYSTEM_PROMPT, enable_cache=True)
    stable_chars = len(TOOL_SELECTOR_SYSTEM_PROMPT or "") + len(
        str((tool_config or {}).get("tools") or "")
    )

    kwargs: dict[str, Any] = {
        "modelId": model_id,
        "messages": messages,
        "system": system_blocks,
        "inferenceConfig": {
            "maxTokens": 2048,
        },
    }
    if tool_config and tool_config.get("tools"):
        kwargs["toolConfig"] = tool_config

    response = await asyncio.to_thread(bedrock_client.converse, **kwargs)
    latency = time.perf_counter() - start_time
    usage = response.get("usage", {})
    cache_stats = extract_cache_metrics(
        usage,
        stable_prefix_chars=stable_chars,
        is_warm_prefix=is_warm_prefix,
    )
    metrics = {
        "input_tokens": usage.get("inputTokens", 0) or 0,
        "output_tokens": usage.get("outputTokens", 0) or 0,
        "latency": latency,
        "cost": 0.0,
        **cache_stats,
    }
    return response, metrics

async def _select_and_run_tools_async(
    query: str,
    debug: bool = False,
    config_path: Path = MCP_SERVERS_CONFIG_PATH,
) -> tuple[list[dict], dict]:
    model_id = (
        os.getenv("BEDROCK_CLAUDE_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_CLAUDE_MODEL
    )

    max_steps = DESK_TOOL_MAX_STEPS
    max_tokens = DESK_TOOL_MAX_TOKENS
    max_cost = DESK_TOOL_MAX_COST
    timeout_sec = DESK_TOOL_TIMEOUT_SEC

    bedrock_client = get_llm_client("bedrock")
    config_data = _load_mcp_config(config_path)

    messages: list[dict[str, Any]] = [
        {"role": "user", "content": [{"text": query}]}
    ]
    all_tool_outputs: list[dict] = []
    seen_calls: set[str] = set()
    loop_start = time.monotonic()

    total_metrics: dict[str, Any] = {
        "input_tokens": 0,
        "output_tokens": 0,
        "latency": 0.0,
        "cost": 0.0,
        "stop_reason": "completed",
        "selected_tools": [],
        "selected_tool_names": [],
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "cache_saved_tokens": 0,
    }

    async with Client(config_data) as mcp_client:
        discovered_tools = await _list_mcp_tools_with_client(mcp_client)
        selected_tools, on_demand_meta = select_tools_on_demand(
            query=query,
            openai_tools=discovered_tools,
            max_tools=4,
        )
        total_metrics["selected_tools"] = selected_tools
        total_metrics["selected_tool_names"] = on_demand_meta["selected_names"]

        if debug:
            print(
                f"[On-Demand Tools] {on_demand_meta['selected_tools']}/{on_demand_meta['total_tools']} "
                f"-> {on_demand_meta['selected_names']}"
            )
        tool_config = _build_bedrock_tool_config(selected_tools) if selected_tools else None

        for step in range(1, max_steps + 1):
            if time.monotonic() - loop_start >= timeout_sec:
                total_metrics["stop_reason"] = "wall_clock_timeout"
                break
            if (total_metrics["input_tokens"] + total_metrics["output_tokens"]) >= max_tokens:
                total_metrics["stop_reason"] = "token_budget_exceeded"
                break
            if total_metrics["cost"] >= max_cost:
                total_metrics["stop_reason"] = "cost_budget_exceeded"
                break

            response, metrics = await _converse_once(
                messages,
                bedrock_client,
                model_id,
                tool_config,
                is_warm_prefix=(step > 1),
            )
            total_metrics["input_tokens"] += metrics.get("input_tokens", 0)
            total_metrics["output_tokens"] += metrics.get("output_tokens", 0)
            total_metrics["latency"] += metrics.get("latency", 0.0)
            total_metrics["cost"] += metrics.get("cost", 0.0)
            total_metrics["cache_read_tokens"] += metrics.get("cache_read_tokens", 0)
            total_metrics["cache_write_tokens"] += metrics.get("cache_write_tokens", 0)
            total_metrics["cache_saved_tokens"] += metrics.get("cache_saved_tokens", 0)

            output_msg = response["output"]["message"]
            stop_reason = response.get("stopReason")
            content_blocks = output_msg.get("content", [])
            tool_uses = [b["toolUse"] for b in content_blocks if "toolUse" in b]

            is_final = stop_reason != "tool_use" or not tool_uses
            step_outputs = (
                []
                if is_final
                else await _execute_mcp_batch_async(mcp_client, tool_uses, debug=debug)
            )

            filtered_outputs: list[dict] = []
            duplicate_detected = False
            for tool_res in step_outputs:
                t_name = tool_res.get("tool_name", "unknown")
                t_args = tool_res.get("arguments", {})
                call_key = _canonical_tool_call_key(t_name, t_args)

                if call_key in seen_calls:
                    duplicate_detected = True
                    filtered_outputs.append({
                        **tool_res,
                        "output": {
                            "error": (
                                f"Duplicate tool call skipped: {t_name} "
                                "with identical arguments already executed."
                            )
                        },
                    })
                else:
                    seen_calls.add(call_key)
                    filtered_outputs.append(tool_res)
                    all_tool_outputs.append(tool_res)

            step_reason = (
                "final_response"
                if is_final
                else ("duplicate_call" if duplicate_detected else "tool_use")
            )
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
            if output_msg is None or not step_outputs:
                total_metrics["stop_reason"] = "no_tool_calls"
                break

            messages.append(output_msg)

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
                break
            if step == max_steps:
                total_metrics["stop_reason"] = "max_steps_reached"

    return all_tool_outputs, total_metrics


def select_and_run_tools(
    query: str,
    debug: bool = False,
) -> tuple[list[dict], dict]:
    return asyncio.run(_select_and_run_tools_async(query=query, debug=debug))