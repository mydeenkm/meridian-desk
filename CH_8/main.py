#!/usr/bin/env python3
import argparse
import json
import os
import sys
import traceback
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from config import (
    ACTIONABLE_COMMANDS,
    COLLECTION_NAME,
    EXIT_COMMANDS,
    GOLDEN_SET_PATH,
    SCRIPT_DIR,
    SYSTEM_PROMPT,
)
from hybrid_search import hybrid_search, re_rank_search
from ingestion import query_chunks
from llm_client import ask_desk, ask_desk_with_tool_calling, query_rewritter
from llm_providers import DEFAULT_OPENAI_MODEL, get_llm_client
from session import apply_sliding_window, handle_command, new_session_stats
from tool_selector import select_and_run_tools

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")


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

        # Stage 2 & 3: Select and execute tools (AWS Bedrock Claude in tool_selector.py)
        tool_outputs, selector_metrics = select_and_run_tools(search_query, debug=debug)

        # Stage 4: Stream final grounded answer (OpenAI-compatible)
        result = ask_desk_with_tool_calling(
            client=client,
            model=model,
            messages=messages,
            question=search_query,
            tool_outputs=tool_outputs,
            temperature=1,
            debug=debug,
        )

        messages.append({"role": "user", "content": user_input})
        messages.append({"role": "assistant", "content": result["reply"]})

        turn_in = result["input_tokens"] + rewrite["input_tokens"] + selector_metrics["input_tokens"]
        turn_out = result["output_tokens"] + rewrite["output_tokens"] + selector_metrics["output_tokens"]
        turn_total = turn_in + turn_out
        turn_cost = result["cost"] + rewrite["cost"] + selector_metrics["cost"]
        turn_latency = result["latency"] + rewrite["latency"] + selector_metrics["latency"]

        stats["input_tokens"] += turn_in
        stats["output_tokens"] += turn_out
        stats["total_tokens"] += turn_total
        stats["cost"] += turn_cost

        active_turns = (len(messages) - 1) // 2
        print(
            f"---\n"
            f"Turn Tokens   : {turn_in} in / {turn_out} out ({turn_total} total) | "
            f"Latency: {turn_latency:.2f}s | Cost: ${turn_cost:.6f}\n"
            f"Session Total : {stats['input_tokens']} in / {stats['output_tokens']} out "
            f"({stats['total_tokens']} total) | Active Window: {active_turns} turn(s) | "
            f"Total Cost: ${stats['cost']:.6f}\n"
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