import re
import sys
from datetime import date, datetime

from rank_bm25 import BM25Okapi

from ingestion import client, query_chunks  # import your Chroma client as well
from reranker import compute_re_rank


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9$-]+", text.lower())


def build_bm25_from_collection(collection_name: str):
    """Loads all chunks from ChromaDB so BM25 uses the exact same IDs as vector search."""
    collection = client.get_or_create_collection(name=collection_name)
    data = collection.get(include=["documents", "metadatas"])

    ids = data.get("ids") or []
    docs = data.get("documents") or []
    metas = data.get("metadatas") or []

    chunks = []
    for i in range(len(ids)):
        doc_text = docs[i] if i < len(docs) else ""
        if not doc_text:
            continue
        meta = (metas[i] if i < len(metas) else None) or {}
        chunk_data = {
            "id": ids[i],
            "document_name": meta.get("document_name", ""),
            "text": doc_text,
        }
        if collection_name == "policies_metadata":
            chunk_data["effective_date"] = meta.get("effective_date", "")
            chunk_data["document_id"] = meta.get("document_id", "")
        chunks.append(chunk_data)

    if collection_name == "policies_metadata":
        chunks = remove_duplicates_by_effective_date(chunks)

    if not chunks:
        return None, []

    tokenized_corpus = [tokenize(c["text"]) for c in chunks]
    if not any(tokenized_corpus):
        return None, chunks

    bm25 = BM25Okapi(tokenized_corpus)
    return bm25, chunks


def search_bm25(query: str, bm25: BM25Okapi | None, chunks: list[dict]) -> list[dict]:
    if bm25 is None or not chunks:
        return []

    scores = bm25.get_scores(tokenize(query))
    ranked = sorted(zip(scores, chunks), key=lambda x: x[0], reverse=True)

    matches = []
    for i, (score, chunk) in enumerate(ranked):
        if score == 0:
            continue  # skip chunks with zero keyword overlap
        matches.append({
            "rank": i + 1,
            "id": chunk["id"],
            "document_name": chunk["document_name"],
            "text": chunk["text"],
        })
    return matches


def rrf_merge(vector_results: list[dict], bm25_results: list[dict], k: int = 60, top_k: int = 2) -> list[dict]:
    rrf_scores = {}
    chunk_lookup = {}

    for results in (vector_results, bm25_results):
        for item in results:
            doc_id = item["id"]
            chunk_lookup[doc_id] = item
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (1.0 / (k + item["rank"]))

    sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

    merged = []
    for i, doc_id in enumerate(sorted_ids[:top_k]):
        chunk = chunk_lookup[doc_id]
        merged.append({
            "rank": i + 1,
            "id": doc_id,
            "document_name": chunk["document_name"],
            "text": chunk["text"],
            "rrf_score": round(rrf_scores[doc_id], 6),
        })
    return merged


def parse_date(date_val: str | None) -> date | None:
    if not date_val:
        return None
    try:
        return datetime.strptime(str(date_val).strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def remove_duplicates_by_effective_date(chunks: list[dict]) -> list[dict]:
    # Pass 1: Build mapping {document_id: max(effective_date)} as date objects
    max_dates: dict[str, date] = {}
    for chunk in chunks:
        doc_id = chunk.get("document_id")
        eff_date = parse_date(chunk.get("effective_date"))

        if doc_id and eff_date:
            if doc_id not in max_dates or eff_date > max_dates[doc_id]:
                max_dates[doc_id] = eff_date

    # Pass 2: Remove chunks with same document_id if effective_date is older
    filtered_chunks: list[dict] = []
    for chunk in chunks:
        doc_id = chunk.get("document_id")
        eff_date = parse_date(chunk.get("effective_date"))

        # Keep if document_id wasn't tracked OR its date matches the max date
        if doc_id not in max_dates or eff_date == max_dates[doc_id]:
            filtered_chunks.append(chunk)

    # Re-index rank sequentially (1, 2, 3...) for RRF
    for idx, chunk in enumerate(filtered_chunks, start=1):
        if "rank" in chunk:
            chunk["rank"] = idx

    return filtered_chunks


def hybrid_search(collection_name: str, question: str, top_k: int = 2) -> list[dict]:
    # 1. Vector search (ChromaDB)
    ranks_vector = query_chunks(collection_name=collection_name, question=question)

    if collection_name == "policies_metadata":
        ranks_vector = remove_duplicates_by_effective_date(ranks_vector)
    print(f"[hybrid_search] vector hits: {len(ranks_vector)}", file=sys.stderr)

    # 2. BM25 search over the same ChromaDB chunks
    bm25, chunks = build_bm25_from_collection(collection_name)
    ranks_bm25 = search_bm25(query=question, bm25=bm25, chunks=chunks)

    # 3. Combine with RRF and return final top_k
    return rrf_merge(ranks_vector, ranks_bm25, k=60, top_k=top_k)


def re_rank_search(collection_name: str, question: str, top_k: int = 5) -> list[dict]:
    hybrid_results = hybrid_search(collection_name, question, top_k=20)
    print(f"hybrid_results:{len(hybrid_results)}", file=sys.stderr)
    re_rank_results = compute_re_rank(
        question=question,
        hybrid_results=hybrid_results,
        top_k=top_k,
    )
    print(f"re_rank_results:{len(re_rank_results)}", file=sys.stderr)
    return re_rank_results


if __name__ == "__main__":
    results = re_rank_search(
        "policies_metadata",
        "How long does it take for out-of-stock items with zero stock to ship?",
        5,
    )
    print(results)