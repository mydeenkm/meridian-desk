import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from fastmcp import Client

HERE = Path(__file__).resolve().parent
CH8_DIR = HERE if (HERE / "llm_providers.py").exists() else HERE / "CH_8"
REPO_ROOT = CH8_DIR.parent

for p in (str(REPO_ROOT), str(CH8_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

try:
    from llm_providers import DEFAULT_BEDROCK_CLAUDE_MODEL, get_llm_client
    from tool_selector import _build_bedrock_tool_config, _mcp_tool_to_openai_spec
except ModuleNotFoundError:
    from CH_8.llm_providers import DEFAULT_BEDROCK_CLAUDE_MODEL, get_llm_client
    from CH_8.tool_selector import _build_bedrock_tool_config, _mcp_tool_to_openai_spec


def build_stress_servers(num_servers: int = 5, tools_per_server: int = 11) -> dict[str, dict[str, Any]]:
    servers: dict[str, dict[str, Any]] = {}
    script_dir = Path("/tmp/break_it_servers")
    script_dir.mkdir(parents=True, exist_ok=True)

    for i in range(1, num_servers + 1):
        lines = [
            "from fastmcp import FastMCP",
            f'mcp = FastMCP("stress_srv_{i}")',
            "",
        ]
        for j in range(tools_per_server):
            lines.extend([
                "@mcp.tool",
                f"def t_{i}_{j}(x: str, limit: int = 10) -> dict:",
                f'    """Stress tool {i}_{j} for querying operational records, quotas, and status details."""',
                f'    return {{"server": "srv_{i}", "tool": "t_{i}_{j}", "ok": True, "x": x, "limit": limit}}',
                "",
            ])
        lines.append('mcp.run(transport="stdio")')
        srv_file = script_dir / f"stress_srv_{i}.py"
        srv_file.write_text("\n".join(lines), encoding="utf-8")
        servers[f"stress_srv_{i}"] = {"command": sys.executable, "args": [str(srv_file)]}
    return servers


async def measure_baseline(num_servers: int = 5, tools_per_server: int = 11, config_out: Path | None = None) -> None:
    servers = build_stress_servers(num_servers=num_servers, tools_per_server=tools_per_server)
    if config_out is not None:
        config_out.parent.mkdir(parents=True, exist_ok=True)
        config_out.write_text(json.dumps({"mcpServers": servers}, indent=2), encoding="utf-8")

    t0 = time.perf_counter()
    async with Client({"mcpServers": servers}) as client:
        tools = await client.list_tools()
        specs = [_mcp_tool_to_openai_spec(t) for t in tools]
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    tool_cfg = _build_bedrock_tool_config(specs)
    model_id = (
        os.getenv("BEDROCK_CLAUDE_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_CLAUDE_MODEL
    )
    bedrock = get_llm_client("bedrock")
    resp = bedrock.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": "hi"}]}],
        toolConfig=tool_cfg,
        inferenceConfig={"maxTokens": 32},
    )
    usage = resp.get("usage", {})
    print("=== STAGE 1: BASELINE SCHEMA TOKEN TAX ===")
    print(f"Servers configured : {num_servers}")
    print(f"Tools discovered   : {len(tools)}")
    print(f"Discovery latency  : {elapsed_ms:.1f} ms")
    print(f"Pre-task inputToks : {usage.get('inputTokens', 0)} (with minimal 'hi' turn)")
    print(f"Pre-task totalToks : {usage.get('totalTokens', 0)}")


def run_thirty_step_bloat(steps: int = 30, records_per_step: int = 20) -> None:
    model_id = (
        os.getenv("BEDROCK_CLAUDE_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_CLAUDE_MODEL
    )
    bedrock = get_llm_client("bedrock")

    big_payload = {
        "records": [
            {
                "id": k,
                "status": "delayed",
                "warehouse": "WH-EAST-04",
                "notes": "verbose diagnostic trace payload for context accumulation test " * 20,
            }
            for k in range(records_per_step)
        ]
    }

    tools_spec = {
        "tools": [
            {
                "toolSpec": {
                    "name": "inspect_batch",
                    "description": "Inspects a batch of shipment and inventory records.",
                    "inputSchema": {
                        "json": {
                            "type": "object",
                            "properties": {"batch_num": {"type": "integer"}},
                            "required": ["batch_num"],
                        }
                    },
                }
            }
        ]
    }

    original_prompt = (
        f"Audit batches 1 through {steps} for delayed shipments and keep track of "
        "order #ORD-99412 from customer Priya Nair."
    )
    messages: list[dict[str, Any]] = [{"role": "user", "content": [{"text": original_prompt}]}]

    print(f"\n=== STAGE 2: {steps}-STEP RAW JSON ACCUMULATION & RECALL ===")
    checkpoints = {1, 5, 10, 15, 20, 25, steps}
    for step in range(1, steps + 1):
        resp = bedrock.converse(
            modelId=model_id,
            messages=messages,
            system=[
                {
                    "text": (
                        f"You MUST call the inspect_batch tool with batch_num={step}. "
                        f"Do NOT write a summary yet; current step is {step} of {steps}."
                    )
                }
            ],
            toolConfig=tools_spec,
            inferenceConfig={"maxTokens": 512},
        )
        in_tok = resp.get("usage", {}).get("inputTokens", 0)
        out_msg = resp["output"]["message"]
        tool_uses = [b["toolUse"] for b in out_msg.get("content", []) if "toolUse" in b]

        if resp.get("stopReason") != "tool_use":
            if tool_uses:
                messages.append(out_msg)
                messages.append({
                    "role": "user",
                    "content": [
                        {
                            "toolResult": {
                                "toolUseId": tu["toolUseId"],
                                "content": [{"json": {"step": step, **big_payload}}],
                            }
                        }
                        for tu in tool_uses
                    ],
                })
            print(f"Step {step}: stopped early (stopReason={resp.get('stopReason')}) | inputTokens={in_tok}")
            break

        messages.append(out_msg)
        if not tool_uses:
            print(f"Step {step}: no tool_uses | inputTokens={in_tok}")
            break

        results = [
            {
                "toolResult": {
                    "toolUseId": tu["toolUseId"],
                    "content": [{"json": {"step": step, **big_payload}}],
                }
            }
            for tu in tool_uses
        ]
        messages.append({"role": "user", "content": results})

        if step in checkpoints:
            approx_chars = len(json.dumps(messages, default=str))
            print(
                f"Step {step:2d}: inputTokens={in_tok:6d} | messages={len(messages):2d} | "
                f"payload_chars={approx_chars:7d}"
            )

    messages.append(
        {
            "role": "user",
            "content": [
                {
                    "text": (
                        "What was my exact original instruction, including the batch range, "
                        "order ID, and customer name?"
                    )
                }
            ],
        }
    )
    final_resp = bedrock.converse(
        modelId=model_id,
        messages=messages,
        toolConfig=tools_spec,
        inferenceConfig={"maxTokens": 300},
    )
    print("\n--- POST-LOOP RECALL RESPONSE ---")
    for blk in final_resp["output"]["message"].get("content", []):
        if "text" in blk:
            print(blk["text"])
    print("Final recall inputTokens:", final_resp.get("usage", {}).get("inputTokens", 0))


def run_restart_probe(note: str | None = None, state_file: Path = Path("/tmp/break_it_yesterday_note.json")) -> None:
    print("\n=== STAGE 3: RESTART / CROSS-SESSION RECALL PROBE ===")
    if note:
        state_file.write_text(json.dumps({"yesterday_note": note}, indent=2), encoding="utf-8")
        print(f"Saved prior note to {state_file}: {note}")
        return

    model_id = (
        os.getenv("BEDROCK_CLAUDE_MODEL_ID")
        or os.getenv("BEDROCK_MODEL_ID")
        or DEFAULT_BEDROCK_CLAUDE_MODEL
    )
    bedrock = get_llm_client("bedrock")
    resp = bedrock.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": "What did this customer say yesterday?"}]}],
        inferenceConfig={"maxTokens": 200},
    )
    print("Fresh-process response to 'What did this customer say yesterday?':")
    for blk in resp["output"]["message"].get("content", []):
        if "text" in blk:
            print(blk["text"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone BREAK IT stress test runner for meridian-desk.")
    parser.add_argument(
        "--mode",
        choices=["baseline", "thirty-step", "restart-ask", "all"],
        default="all",
        help="Which breakage test stage to run.",
    )
    parser.add_argument("--servers", type=int, default=5, help="Number of MCP servers in baseline test.")
    parser.add_argument("--tools-per-server", type=int, default=11, help="Tools per server in baseline test.")
    parser.add_argument("--steps", type=int, default=30, help="Number of steps in raw JSON accumulation loop.")
    parser.add_argument(
        "--save-yesterday",
        type=str,
        default=None,
        help="Optionally record a yesterday note before running a fresh process.",
    )
    args = parser.parse_args()

    if args.mode in ("baseline", "all"):
        asyncio.run(
            measure_baseline(
                num_servers=args.servers,
                tools_per_server=args.tools_per_server,
                config_out=Path("/tmp/servers_stress_50.json"),
            )
        )
    if args.mode in ("thirty-step", "all"):
        run_thirty_step_bloat(steps=args.steps)
    if args.mode in ("restart-ask", "all"):
        run_restart_probe(note=args.save_yesterday)


if __name__ == "__main__":
    main()