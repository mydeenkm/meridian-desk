import json
from collections import defaultdict
from pathlib import Path
import sys
from config import GOLDEN_SET_PATH, COLLECTION_NAME
from ingestion import query_chunks
from hybrid_search import hybrid_search, re_rank_search
import re

COLLECTION_NAME = "policies_rewrite"
TOP_K = 5




def is_match(chunk: dict, target: dict) -> bool:
    return (
        chunk["document_name"] == target["document"]
        and target["must_contain"].lower() in chunk["text"].lower()
    )


def evaluate_retrieval(collection_name: str,golden_path: Path = GOLDEN_SET_PATH, top_k: int = TOP_K) -> None:
    dataset = json.loads(golden_path.read_text(encoding="utf-8"))

    recalls = []
    mrrs = []
    by_category = defaultdict(lambda: {"recalls": [], "mrrs": []})
    misses = []

    

    for item in dataset:
        targets = item["expected_sources"]
        if not targets:
            # Out-of-scope questions are scored in the faithfulness eval, not retrieval
            continue
        if collection_name == "policies_hybrid":
            retrieved = hybrid_search(
                collection_name=collection_name,
                question=item["question"],
                top_k=top_k,
            )
        elif collection_name in "policies_rerank":
            retrieved = re_rank_search(
                            collection_name=collection_name,
                            question=item["question"],
                            top_k=top_k,
                        )
        elif collection_name in ("policies_rewrite", "policies_metadata"):
            retrieved = re_rank_search(
                                        collection_name=collection_name,
                                        question=item["rewritten_query"],
                                        top_k=top_k,
                                    )
        else:
            retrieved = query_chunks(
                            collection_name=collection_name,
                            question=item["question"],
                            top_k=top_k,
                        )


   
        # Recall@K: fraction of expected sources found in top_k
        hits = 0
        for target in targets:
            if any(is_match(chunk, target) for chunk in retrieved):
                hits += 1
        recall = hits / len(targets)

        # MRR: 1 / rank of the FIRST relevant chunk
        rr = 0.0
        for rank, chunk in enumerate(retrieved, start=1):
            if any(is_match(chunk, target) for target in targets):
                rr = 1.0 / rank
                break

        recalls.append(recall)
        mrrs.append(rr)
        by_category[item["category"]]["recalls"].append(recall)
        by_category[item["category"]]["mrrs"].append(rr)

        if recall < 1.0:
            misses.append((item["id"], item["category"], item["question"], recall, rr))

    overall_recall = sum(recalls) / len(recalls)
    overall_mrr = sum(mrrs) / len(mrrs)

    print(f"\n=== Retrieval {collection_name} (top_k={top_k}, n={len(recalls)} in-scope queries) ===")
    print(f"Overall Recall@{top_k} : {overall_recall:.4f}")
    print(f"Overall MRR          : {overall_mrr:.4f}\n")

    print(f"{'Category':<15} | {'Count':<5} | {f'Recall@{top_k}':<10} | {'MRR':<8}")
    print("-" * 47)
    for cat, vals in sorted(by_category.items()):
        c_rec = sum(vals["recalls"]) / len(vals["recalls"])
        c_mrr = sum(vals["mrrs"]) / len(vals["mrrs"])
        print(f"{cat:<15} | {len(vals['recalls']):<5} | {c_rec:<10.4f} | {c_mrr:<8.4f}")

    if misses:
        print(f"\nMissed / Partial Queries ({len(misses)}):")
        for qid, cat, q, rec, rr in misses:
            print(f"  - [{qid} | {cat}] Recall={rec:.2f}, MRR={rr:.2f} | {q}")



if __name__ == "__main__":
    evaluate_retrieval(collection_name='policies_metadata')