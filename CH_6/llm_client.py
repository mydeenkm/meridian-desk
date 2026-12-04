import random
import sys
import time
from openai import APIConnectionError, APITimeoutError, OpenAI, RateLimitError
from config import FALLBACK_PRICING_PER_1M, CHUNK_TEMPLATE, USER_PROMPT_TEMPLATE, REWRITING_SYSTEM_PROMPT, REWRITING_USER_PROMPT_TEMPLATE
from ingestion import query_chunks
from hybrid_search import hybrid_search, re_rank_search
import json
from typing import Literal
from pydantic import BaseModel, ValidationError


class RewriteResult(BaseModel):
    follow_up: Literal[0, 1]
    question: str


def build_user_prompt_rewritter(question: str, chat_history: list[dict]) -> str:
    # Keep only the last 6 messages (3 turns) and strip any <context> blocks
    history_lines = []
    for msg in chat_history[-6:]:
        role = msg.get("role", "user").capitalize()
        content = msg.get("content", "").strip()
        if msg.get("role") == "user" and "Question:" in content:
            content = content.split("Question:", 1)[1].strip()
        history_lines.append(f"{role}: {content}")

    formatted_history = "\n".join(history_lines)
    return REWRITING_USER_PROMPT_TEMPLATE.format(
        chat_history=formatted_history,
        question=question,
    )


def build_user_prompt(
    question: str,
    collection_name: str = "policies",
    top_k: int = 5,
    matches: list[dict] | None = None,
    debug: bool = False,
) -> str:
    """Retrieves top-k chunks and constructs the user prompt using config templates."""

    if matches is None:
        matches = re_rank_search(collection_name=collection_name, question=question, top_k=top_k)

    if not matches:
        if debug:
            print("\n[DEBUG] No chunks retrieved.")
        return question

    if debug:
        print("\n[DEBUG] Retrieved Chunks:")
        for idx, m in enumerate(matches, start=1):
            preview = m["text"].replace("\n", " ")[:100]
            score = m.get("rerank_score", m.get("rrf_score", m.get("similarity", 0.0)))
            print(f"  {idx}. [{m['document_name']}#{m.get('chunk_index', idx)}] score={score:.4f} | {preview}...")
            
    context_blocks = [
        CHUNK_TEMPLATE.format(
            filename=m["document_name"],
            chunk_index=m.get("chunk_index", idx),
            text=m["text"],
        )
        for idx, m in enumerate(matches, start=1)
    ]
    context_str = "\n\n".join(context_blocks)
    return USER_PROMPT_TEMPLATE.format(context=context_str, question=question)

def estimate_cost(usage, model: str) -> float:
    if usage is None:
        return 0.0
    raw_cost = getattr(usage, "cost", None)
    if raw_cost is not None:
        return float(raw_cost)
    if model.endswith(":free"):
        return 0.0

    in_rate, out_rate = FALLBACK_PRICING_PER_1M.get(model, (0.0, 0.0))
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0
    return (prompt_tokens / 1_000_000) * in_rate + (completion_tokens / 1_000_000) * out_rate


def ask_desk(
    client: OpenAI,
    model: str,
    messages: list[dict],
    question: str,
    temperature: float | None = 1,
    collection_name: str = 'policies',
    matches: list[dict] | None = None,
    debug: bool = False,
) -> dict:
    max_attempts = 3
    base_delay = 1.0

    messages.append({
        "role": "user",
        "content": build_user_prompt(question=question, collection_name=collection_name, matches=matches, debug=debug),
    })
    print(messages)
    for attempt in range(1, max_attempts + 1):
        start_time = time.perf_counter()
        chunks_received = []
        usage = None
        try:
            stream = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                timeout=30.0,
                stream=True,
                stream_options={"include_usage": True},
            )
            print("\nDesk: ", end="", flush=True)
            for chunk in stream:
                if getattr(chunk, "usage", None) is not None:
                    usage = chunk.usage
                if chunk.choices:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        print(delta, end="", flush=True)
                        chunks_received.append(delta)
            print()

            reply = "".join(chunks_received)
            return {
                "reply": reply,
                "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "latency": time.perf_counter() - start_time,
                "cost": estimate_cost(usage, model),
            }

        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            if attempt == max_attempts:
                messages.pop()
                raise RuntimeError(f"Request failed after {max_attempts} attempts: {exc}") from exc

            sleep_time = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(
                f"[Retry {attempt}/{max_attempts - 1}] {type(exc).__name__} — waiting {sleep_time:.2f}s...",
                file=sys.stderr,
            )
            time.sleep(sleep_time)
        except Exception:
            messages.pop()
            raise

def build_tool_prompt(question: str, tool_outputs: list[dict], debug: bool = False) -> str:
    """Formats executed tool outputs into a structured prompt for Agent 4."""
    if not tool_outputs:
        if debug:
            print("\n[DEBUG] No tools were called for this turn.")
        return f"<tool_outputs>\nNo tools called.\n</tool_outputs>\n\nQuestion: {question}"

    formatted_blocks = []
    for item in tool_outputs:
        tool_name = item.get("tool_name", "unknown")
        args = item.get("arguments", {})
        output = item.get("output")

        if debug:
            print(f"\n[DEBUG] Tool Executed: {tool_name}({json.dumps(args)})")

        if tool_name == "search_policies" and isinstance(output, list):
            if not output:
                formatted_blocks.append(
                    f"Tool: search_policies({json.dumps(args)})\nResult: No policy chunks found."
                )
            else:
                chunks_str = "\n\n".join(
                    CHUNK_TEMPLATE.format(
                        filename=m["document_name"],
                        chunk_index=m.get("rank", idx),
                        text=m["text"],
                    )
                    for idx, m in enumerate(output, start=1)
                )
                formatted_blocks.append(
                    f"Tool: search_policies({json.dumps(args)})\nPolicy Excerpts:\n{chunks_str}"
                )
                if debug:
                    for idx, m in enumerate(output, start=1):
                        score = m.get("rerank_score", 0.0)
                        preview = m["text"].replace("\n", " ")[:90]
                        print(f"  {idx}. [{m['document_name']}#{m.get('rank', idx)}] score={score:.4f} | {preview}...")
        else:
            formatted_blocks.append(
                f"Tool: {tool_name}({json.dumps(args)})\nResult:\n{json.dumps(output, indent=2, default=str)}"
            )
            if debug:
                preview = json.dumps(output, default=str)[:200]
                print(f"  Result: {preview}")

    all_blocks = "\n\n---\n\n".join(formatted_blocks)
    return f"<tool_outputs>\n{all_blocks}\n</tool_outputs>\n\nQuestion: {question}"


def ask_desk_with_tool_calling(
    client: OpenAI,
    model: str,
    messages: list[dict],
    question: str,
    tool_outputs: list[dict],
    temperature: float | None = 1.0,
    debug: bool = False,
) -> dict:
    """Agent 4: Streams the final grounded answer from `messages` + `tool_outputs` without mutating `messages`."""
    max_attempts = 3
    base_delay = 1.0

    # Copy session messages so raw <tool_outputs> only exist for this API call
    working_messages = list(messages)
    working_messages.append({
        "role": "user",
        "content": build_tool_prompt(question=question, tool_outputs=tool_outputs, debug=debug),
    })

    for attempt in range(1, max_attempts + 1):
        start_time = time.perf_counter()
        chunks_received = []
        usage = None
        try:
            stream = client.chat.completions.create(
                model=model,
                messages=working_messages,
                temperature=temperature,
                timeout=30.0,
                stream=True,
                stream_options={"include_usage": True},
            )
            print("\nDesk: ", end="", flush=True)
            for chunk in stream:
                if getattr(chunk, "usage", None) is not None:
                    usage = chunk.usage
                if chunk.choices:
                    delta = chunk.choices[0].delta.content
                    if delta:
                        print(delta, end="", flush=True)
                        chunks_received.append(delta)
            print()

            reply = "".join(chunks_received)
            return {
                "reply": reply,
                "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "latency": time.perf_counter() - start_time,
                "cost": estimate_cost(usage, model),
            }

        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            if attempt == max_attempts:
                raise RuntimeError(f"Request failed after {max_attempts} attempts: {exc}") from exc

            sleep_time = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(
                f"[Retry {attempt}/{max_attempts - 1}] {type(exc).__name__} — waiting {sleep_time:.2f}s...",
                file=sys.stderr,
            )
            time.sleep(sleep_time)



def query_rewritter(
    client: OpenAI,
    model: str,
    question: str,
    chat_history: list[dict],
    temperature: float | None = 1.0,
    debug: bool = False,
) -> dict:
    # No history means it cannot be a follow-up
    if not chat_history:
        return {
            "follow_up": 0,
            "question": question,
            "input_tokens": 0,
            "output_tokens": 0,
            "latency": 0.0,
            "cost": 0.0,
        }

    max_attempts = 3
    base_delay = 1.0

    messages = [
        {"role": "system", "content": REWRITING_SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt_rewritter(question, chat_history)},
    ]

    for attempt in range(1, max_attempts + 1):
        start_time = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},
                timeout=30.0,
            )
            usage = response.usage
            raw_reply = (response.choices[0].message.content or "").strip()
            if raw_reply.startswith("```"):
                lines = raw_reply.splitlines()
                raw_reply = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

            parsed = RewriteResult.model_validate(json.loads(raw_reply))

            if debug:
                print(f"[DEBUG] follow_up={parsed.follow_up} | query={parsed.question}")

            return {
                "follow_up": parsed.follow_up,
                "question": parsed.question,
                "input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                "output_tokens": getattr(usage, "completion_tokens", 0) or 0,
                "latency": time.perf_counter() - start_time,
                "cost": estimate_cost(usage, model),
            }

        except (json.JSONDecodeError, ValidationError):
            if attempt == max_attempts:
                return {
                    "follow_up": 0,
                    "question": question,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "latency": time.perf_counter() - start_time,
                    "cost": 0.0,
                }
        except (RateLimitError, APITimeoutError, APIConnectionError) as exc:
            if attempt == max_attempts:
                raise RuntimeError(f"Query rewrite failed after {max_attempts} attempts: {exc}") from exc

            sleep_time = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 0.25)
            print(
                f"[Retry {attempt}/{max_attempts - 1}] {type(exc).__name__} — waiting {sleep_time:.2f}s...",
                file=sys.stderr,
            )
            time.sleep(sleep_time)