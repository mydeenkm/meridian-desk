import json
from openai import BadRequestError, OpenAI
import os
from tools import check_stock, get_order, search_catalog, calculate, search_policies, _validate_tool_args
from config import TOOL_SELECTOR_SYSTEM_PROMPT, TOOLS, SCRIPT_DIR
from dotenv import load_dotenv
from llm_client import estimate_cost
import time
from typing import Any


load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")


TOOL_REGISTRY = {
    "check_stock": check_stock,
    "get_order": get_order,
    "search_catalog": search_catalog,
    "calculate": calculate,
    "search_policies": search_policies,
}

def _summarize_tool_output(output: Any) -> str:
    if isinstance(output, dict) and "error" in output:
        return f"error={output['error']}"
    if isinstance(output, list):
        return f"list(len={len(output)})"
    if isinstance(output, dict):
        keys = ", ".join(list(output.keys())[:5])
        return f"dict(keys=[{keys}])"
    return str(output)[:120]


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

def _execute_single_tool(tool_call: Any, debug: bool = False) -> dict:
    call_start = time.perf_counter()
    call_id = getattr(tool_call, "id", "") or ""
    fn = getattr(tool_call, "function", None)
    tool_name = getattr(fn, "name", "") or "unknown"
    raw_args = getattr(fn, "arguments", "{}")

    if isinstance(raw_args, dict):
        parsed_args: Any = raw_args
        json_ok = True
        parse_err = ""
    else:
        try:
            parsed_args = json.loads(raw_args) if raw_args else {}
            json_ok = True
            parse_err = ""
        except Exception as exc:
            parsed_args = raw_args
            json_ok = False
            parse_err = str(exc)

    if not json_ok:
        output: Any = {"error": f"Failed to parse JSON arguments for '{tool_name}': {parse_err}"}
    else:
        try:
            _validate_tool_args(tool_name, parsed_args)
            tool_fn = TOOL_REGISTRY.get(tool_name)
            if tool_fn is None:
                output = {"error": f"Unsupported tool '{tool_name}'"}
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

def select_and_run_tools(
    query: str,
    debug: bool = False,
) -> tuple[list[dict], dict]:
    """Runs Tool Selector (Agent 2) and executes any requested tools.

    Returns `(tool_outputs, metrics)`.
    """
    endpoint = os.getenv("OPENAI_BASE_URL")
    model = os.getenv("DESK_MODEL_1")
    api_key = os.getenv("OPENAI_API_KEY")

    client = OpenAI(base_url=endpoint, api_key=api_key)

    messages = [
        {"role": "system", "content": TOOL_SELECTOR_SYSTEM_PROMPT},
        {"role": "user", "content": query},
    ]

    start_time = time.perf_counter()
    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0,
        )
    except BadRequestError as exc:
        latency = time.perf_counter() - start_time
        if "tool" in str(exc).lower():
            policy_results = search_policies(query=query)
            fallback_outputs = [
                {
                    "tool_call_id": "fallback_search_policies",
                    "tool_name": "search_policies",
                    "arguments": {"query": query},
                    "output": policy_results,
                }
            ]
            return fallback_outputs, {
                "input_tokens": 0,
                "output_tokens": 0,
                "latency": latency,
                "cost": 0.0,
            }
        raise
    latency = time.perf_counter() - start_time

    usage = response.usage
    metrics = {
        "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
        "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
        "latency": latency,
        "cost": estimate_cost(usage, model or ""),
    }

    assistant_msg = response.choices[0].message
    tool_calls = assistant_msg.tool_calls or []
    tool_outputs: list[dict] = []

    if not tool_calls:
        return tool_outputs, metrics


    for tc in tool_calls:
        tool_result = _execute_single_tool(tc, debug=debug)
        tool_outputs.append(tool_result)

    return tool_outputs, metrics