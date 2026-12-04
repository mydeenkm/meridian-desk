import json
import os
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from openai import OpenAI
from pydantic import BaseModel, ValidationError

from config import (
    FAITHFULLNESS_SYSTEM_PROMPT,
    FAITHFULLNESS_USER_PROMPT_TEMPLATE,
    GOLDEN_SET_PATH,
)


class FaithfulnessResult(BaseModel):
    faithful: Literal[0, 1]
    reason: str


def build_faithfullness_prompt(question: str, chunks: list[dict], generated_answer: str) -> str:
    formatted_chunks = "\n\n".join(
        f"[{c['document_name']}#{c['rank']}]\n{c['text']}" for c in chunks
    )
    return FAITHFULLNESS_USER_PROMPT_TEMPLATE.format(
        question=question,
        formatted_chunks=formatted_chunks,
        generated_answer=generated_answer,
    )


def faithfullness_agent(
    client: OpenAI,
    model: str,
    question: str,
    chunks: list[dict],
    generated_answer: str,
    temperature: float | None = 0.0,
) -> dict:
    max_attempts = 3
    messages = [
        {"role": "system", "content": FAITHFULLNESS_SYSTEM_PROMPT},
        {"role": "user", "content": build_faithfullness_prompt(question, chunks, generated_answer)},
    ]
    completion_tokens = 0
    prompt_tokens = 0
    provider_cost = 0.0
    last_error = ""
    start_time = time.perf_counter()

    for attempt in range(1, max_attempts + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=temperature,
                response_format={"type": "json_object"},
                timeout=30.0,
            )
            if response.usage:
                prompt_tokens += response.usage.prompt_tokens or 0
                completion_tokens += response.usage.completion_tokens or 0
                usage_dict = response.usage.model_dump() if hasattr(response.usage, "model_dump") else {}
                raw_cost = usage_dict.get("cost")
                if raw_cost is not None and float(raw_cost) > 0:
                    provider_cost += float(raw_cost)

            raw_reply = (response.choices[0].message.content or "").strip()
            if raw_reply.startswith("```"):
                lines = raw_reply.splitlines()
                raw_reply = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:]).strip()

            parsed = FaithfulnessResult.model_validate(json.loads(raw_reply))

            total_tokens = prompt_tokens + completion_tokens
            time_taken = time.perf_counter() - start_time
            return {
                "faithful": parsed.faithful,
                "reason": parsed.reason,
                "attempts": attempt,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "cost_usd": round(provider_cost, 6),
                "latency_sec": round(time_taken, 2),
            }
        except (json.JSONDecodeError, ValidationError) as parse_err:
            last_error = f"Parse/Validation error: {parse_err}"
            messages.append({"role": "assistant", "content": raw_reply})
            messages.append({
                "role": "user",
                "content": 'Invalid JSON. Reply ONLY with: {"faithful": 1 or 0, "reason": "one sentence"}',
            })
        except Exception as api_err:
            last_error = f"API error: {api_err}"
            break

    total_tokens = prompt_tokens + completion_tokens
    time_taken = time.perf_counter() - start_time
    return {
        "faithful": None,
        "reason": last_error,
        "attempts": max_attempts,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cost_usd": round(provider_cost, 6),
        "latency_sec": round(time_taken, 2),
    }


def main():
    load_dotenv()

    api_key = os.getenv("OPENAI_API_KEY")
    base_url = os.getenv("OPENAI_BASE_URL")
    model = os.getenv("DESK_MODEL_1")
    client = OpenAI(base_url=base_url, api_key=api_key)

    golden_path = Path(GOLDEN_SET_PATH)
    dataset = json.loads(golden_path.read_text(encoding="utf-8"))

    collections = ["policies_metadata"]
    scores = {col: [] for col in collections}

    for item in dataset:
        qid = item["id"]
        question = item["rewritten_query"]

        for col in collections:
            chunks = item.get(f"generated_chunk_{col}")
            answer = item.get(f"generated_answer_{col}")
            if not chunks or answer is None:
                continue

            result = faithfullness_agent(
                client=client,
                model=model,
                question=question,
                chunks=chunks,
                generated_answer=answer,
            )
            item[f"faithfulness_{col}"] = result

            if result["faithful"] is not None:
                scores[col].append(result["faithful"])

            print(f"[{qid} | {col}] faithful={result['faithful']} | {result['reason']}")

    # Save updated results back to disk
    golden_path.write_text(json.dumps(dataset, indent=2), encoding="utf-8")

    # Print final summary
    print("\n=== Answer Faithfulness Summary ===")
    for col in collections:
        total = len(scores[col])
        passed = sum(scores[col])
        rate = (passed / total) if total else 0.0
        print(f"{col:<15} : {passed}/{total} ({rate:.2%})")


if __name__ == "__main__":
    main()