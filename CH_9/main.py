#!/usr/bin/env python3
import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from customer_memory import sync_customer_memory_from_turn  
from config import (
    ACTIONABLE_COMMANDS,
    COLLECTION_NAME,
    EXIT_COMMANDS,
    GOLDEN_SET_PATH,
    SCRIPT_DIR,
    SYSTEM_PROMPT,
    TOOLS,
)
from budget_hygiene import format_turn_budget, sanitize_tool_outputs
from scratchpad_compaction import compact_messages_if_needed, update_notes_from_turn
from hybrid_search import hybrid_search, re_rank_search
from ingestion import query_chunks
from llm_client import ask_desk, ask_desk_with_tool_calling, query_rewritter
from llm_providers import DEFAULT_OPENAI_MODEL, get_llm_client
from session import apply_sliding_window, handle_command, new_session_stats
from tool_selector import select_and_run_tools

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")


def _resolve_active_tools(selector_metrics: dict) -> list[dict]:
    selected_tools = selector_metrics.get("selected_tools")
    if isinstance(selected_tools, list) and selected_tools:
        return selected_tools

    raw_names = selector_metrics.get("selected_tool_names") or []
    if raw_names:
        normalized_names = {
            str(name).split("_", 1)[-1] if "_" in str(name) else str(name)
            for name in raw_names
        }
        matched = [
            tool
            for tool in TOOLS
            if (tool.get("function") or tool).get("name") in normalized_names
        ]
        if matched:
            return matched

    return TOOLS


def run_golden_set(
    client,
    model: str,
    golden_path: Path = GOLDEN_SET_PATH,
    collection_name: str = COLLECTION_NAME,
) -> None:
    golden_set = json.loads(golden_path.read_text(encoding="utf-8"))
    print(collection_name)

    for item in golden_set:
        question = item.get("question")
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        chat_history = item.get("chat_history") or []
        if chat_history:
            messages.extend(chat_history)

        search_query = question
        if collection_name in ("policies_rewrite", "policies_metadata"):
            rewrite = query_rewritter(
                client=client,
                model=model,
                question=question,
                chat_history=chat_history,
            )
            search_query = rewrite["question"]
            item["rewritten_query"] = search_query
            matches = re_rank_search(collection_name=collection_name, question=search_query, top_k=5)
        elif collection_name == "policies_hybrid":
            matches = hybrid_search(collection_name=collection_name, question=search_query, top_k=5)
        elif collection_name == "policies_rerank":
            matches = re_rank_search(collection_name=collection_name, question=search_query, top_k=5)
        else:
            matches = query_chunks(collection_name=collection_name, question=search_query, top_k=5)

        response = ask_desk(
            client,
            model,
            messages,
            question,
            temperature=1,
            collection_name=collection_name,
            matches=matches,
        )
        item[f"generated_answer_{collection_name}"] = response["reply"]
        item[f"generated_chunk_{collection_name}"] = matches

    golden_path.write_text(
        json.dumps(golden_set, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Updated {len(golden_set)} results in {golden_path}")


def process_turn(
    client: OpenAI,
    model: str,
    messages: list[dict],
    stats: dict,
    user_input: str,
    is_startup: bool = False,
    debug: bool = False,
) -> tuple[list[dict], dict]:
    try:
        user_input = user_input.replace("\ue088", "-").replace("–", "-").replace("—", "-").strip()

        if user_input.startswith("/"):
            return handle_command(user_input, messages, stats, is_startup=is_startup)

        messages, dropped = apply_sliding_window(messages)
        if dropped > 0:
            print(f"[Desk] Sliding window trimmed {dropped} oldest turn(s) to stay within limits.")

        messages, compacted = compact_messages_if_needed(messages)
        if compacted:
            print("[Desk] Compacted older turns and re-read notes.md.")

        clean_history = []
        for msg in messages[1:]:
            content = msg["content"]
            if msg["role"] == "user" and "Question:" in content:
                content = content.split("Question:", 1)[1].strip()
            clean_history.append({"role": msg["role"], "content": content})

        # Stage 1: Rewrite follow-up into standalone query (OpenAI-compatible via call_llm)
        rewrite = query_rewritter(
            client,
            model,
            question=user_input,
            chat_history=clean_history,
            debug=debug,
        )
        search_query = rewrite["question"]

        # Stage 2 & 3: Select and execute tools
        raw_tool_outputs, selector_metrics = select_and_run_tools(search_query, debug=debug)
        hygienic_tool_outputs, spilled_handles = sanitize_tool_outputs(
            raw_tool_outputs,
            debug=debug,
        )

        # Stage 4: Stream final grounded answer
        result = ask_desk_with_tool_calling(
            client=client,
            model=model,
            messages=messages,
            question=search_query,
            tool_outputs=hygienic_tool_outputs,
            temperature=1,
            debug=debug,
        )

        messages.append({"role": "user", "content": user_input})
        messages.append({"role": "assistant", "content": result["reply"]})

        update_notes_from_turn(
            user_input=user_input,
            assistant_reply=result["reply"],
            tool_outputs=hygienic_tool_outputs,
        )

        sync_customer_memory_from_turn(
            user_input=user_input,
            assistant_reply=result["reply"],
            tool_outputs=hygienic_tool_outputs,
        )

        turn_in = result["input_tokens"] + rewrite["input_tokens"] + selector_metrics["input_tokens"]
        turn_out = result["output_tokens"] + rewrite["output_tokens"] + selector_metrics["output_tokens"]
        turn_total = turn_in + turn_out
        turn_cost = result["cost"] + rewrite["cost"] + selector_metrics["cost"]
        turn_latency = result["latency"] + rewrite["latency"] + selector_metrics["latency"]

        turn_cache_read = selector_metrics.get("cache_read_tokens", 0)
        turn_cache_saved = selector_metrics.get("cache_saved_tokens", 0)

        stats["input_tokens"] += turn_in
        stats["output_tokens"] += turn_out
        stats["total_tokens"] += turn_total
        stats["cost"] += turn_cost
        stats["cache_read_tokens"] = stats.get("cache_read_tokens", 0) + turn_cache_read
        stats["cache_saved_tokens"] = stats.get("cache_saved_tokens", 0) + turn_cache_saved
        stats["turns"] = stats.get("turns", 0) + 1

        active_turns = (len(messages) - 1) // 2
        active_tools = _resolve_active_tools(selector_metrics)
        budget_line = format_turn_budget(
            turn_num=stats["turns"],
            system_prompt=SYSTEM_PROMPT,
            tools_schema=active_tools,
            messages=messages,
            tool_outputs=hygienic_tool_outputs,
            turn_in_tokens=turn_in,
            turn_out_tokens=turn_out,
            spilled_handles=spilled_handles,
            cache_read_tokens=turn_cache_read,
            cache_saved_tokens=turn_cache_saved,
        )
        print(
            f"---\n"
            f"{budget_line}\n"
            f"Turn Tokens   : {turn_in} in / {turn_out} out ({turn_total} total) | "
            f"Cache Saved~{turn_cache_saved}t | Latency: {turn_latency:.2f}s | Cost: ${turn_cost:.6f}\n"
            f"Session Total : {stats['input_tokens']} in / {stats['output_tokens']} out "
            f"({stats['total_tokens']} total) | Session Cache Saved~{stats['cache_saved_tokens']}t | "
            f"Active Window: {active_turns} turn(s) | Total Cost: ${stats['cost']:.6f}\n"
        )
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        print(f"Error: {e}\n", file=sys.stderr)
    return messages, stats


def main():
    parser = argparse.ArgumentParser(description="Desk CLI Assistant")
    parser.add_argument("command", nargs="?", help="Optional subcommand (e.g., chat)")
    parser.add_argument("question", nargs="*", help="Optional initial question")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print retrieved chunks and similarity scores",
    )
    parser.add_argument(
        "--collection",
        default=COLLECTION_NAME,
        help="Chroma/vector collection name for eval",
    )
    parsed_args = parser.parse_args()

    api_key = os.getenv("API_KEY")
    base_url = os.getenv("END_POINT")
    model = os.getenv("DEPLOYEMENT_NAME") or DEFAULT_OPENAI_MODEL
    print(f"[DEBUG MODE: {parsed_args.debug}]")
    if not api_key:
        print(
            "Error: Set API_KEY in your .env file or environment.",
            file=sys.stderr,
        )
        sys.exit(1)

    client = get_llm_client("openai", api_key=api_key, base_url=base_url)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    stats = new_session_stats()
    print("Desk Assistant started. Type '/exit' or '/quit' to close.\n")
    print("ACTIONABLE_COMMANDS: {}\n".format(ACTIONABLE_COMMANDS))

    initial_question = (
        " ".join(parsed_args.question).strip()
        if parsed_args.command == "chat" and parsed_args.question
        else ""
    )
    if initial_question:
        print(f"You: {initial_question}")
        messages, stats = process_turn(
            client,
            model,
            messages,
            stats,
            initial_question,
            is_startup=True,
            debug=parsed_args.debug,
        )

    while True:
        try:
            question = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nClosing Desk. Goodbye!")
            break

        if not question:
            continue

        if question.lower() in EXIT_COMMANDS:
            print("Closing Desk. Goodbye!")
            break

        messages, stats = process_turn(
            client,
            model,
            messages,
            stats,
            question,
            is_startup=False,
            debug=parsed_args.debug,
        )


if __name__ == "__main__":
    main()