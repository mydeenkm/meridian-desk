from sentence_transformers import CrossEncoder
from dotenv import load_dotenv
import os
from config import SCRIPT_DIR

load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")

ENCODER_MODEL = os.getenv("ENCODER_MODEL")
model = CrossEncoder(ENCODER_MODEL)


def compute_re_rank(question: str, hybrid_results: list[dict], top_k: int = 5) -> list[dict]:
    if not hybrid_results:
        return []

    pairs = [(question, result["text"]) for result in hybrid_results]
    scores = model.predict(pairs)

    reranked = []
    for result, score in zip(hybrid_results, scores):
        item = result.copy()
        item["rerank_score"] = round(float(score), 4)
        reranked.append(item)

    reranked.sort(key=lambda x: x["rerank_score"], reverse=True)

    final = reranked[:top_k]
    for i, item in enumerate(final, start=1):
        item["rank"] = i

    return final

