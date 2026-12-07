from __future__ import annotations

from typing import Any


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, int(len(text) / 3.8))


def build_cached_bedrock_system(system_prompt: str, enable_cache: bool = True) -> list[dict[str, Any]]:
    """Build Bedrock Converse system blocks with a cachePoint at the end of the static system prompt."""
    blocks: list[dict[str, Any]] = [{"text": system_prompt}]
    if enable_cache and system_prompt:
        blocks.append({"cachePoint": {"type": "default"}})
    return blocks


def build_cached_bedrock_tool_config(
    openai_tools: list[dict[str, Any]],
    enable_cache: bool = True,
) -> dict[str, Any]:
    """Build Bedrock Converse toolConfig with a cachePoint after the static tool definitions."""
    specs: list[dict[str, Any]] = []
    for item in openai_tools or []:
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
    if enable_cache and specs:
        specs.append({"cachePoint": {"type": "default"}})
    return {"tools": specs}


def extract_cache_metrics(
    usage: dict[str, Any] | None,
    *,
    stable_prefix_chars: int = 0,
    is_warm_prefix: bool = False,
) -> dict[str, int]:
    """Extract cache read/write tokens from response usage, estimating if provider omits fields."""
    u = usage or {}
    cache_read = int(u.get("cacheReadInputTokens") or u.get("cached_tokens") or 0)
    cache_write = int(u.get("cacheWriteInputTokens") or 0)

    # Fallback estimate if backend doesn't return explicit cache counters on warm prefix calls
    estimated_prefix_tokens = estimate_tokens("x" * stable_prefix_chars)
    if cache_read == 0 and is_warm_prefix and estimated_prefix_tokens > 0:
        cache_read = estimated_prefix_tokens

    # Typical prompt cache read saves ~90% of re-sent prefix input tokens
    tokens_saved = int(round(cache_read * 0.9)) if cache_read > 0 else 0

    return {
        "cache_read_tokens": cache_read,
        "cache_write_tokens": cache_write,
        "cache_saved_tokens": tokens_saved,
    }