import re
from rank_bm25 import BM25Okapi
from ingestion import client, query_chunks  # import your Chroma client as well
from reranker import compute_re_rank

def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9$-]+", text.lower())


def build_bm25_from_collection(collection_name: str):
    """Loads all chunks from ChromaDB so BM25 uses the exact same IDs as vector search."""
    collection = client.get_or_create_collection(name=collection_name)
    data = collection.get(include=["documents", "metadatas"])

    chunks = []
    for i in range(len(data["ids"])):
        chunks.append({
            "id": data["ids"][i],
            "document_name": data["metadatas"][i]["document_name"],
            "text": data["documents"][i],
        })

    tokenized_corpus = [tokenize(c["text"]) for c in chunks]
    bm25 = BM25Okapi(tokenized_corpus)
    return bm25, chunks


def search_bm25(query: str, bm25: BM25Okapi, chunks: list[dict]) -> list[dict]:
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


def hybrid_search(collection_name: str, question: str, top_k: int = 2) -> list[dict]:
    # 1. Vector search (ChromaDB)
    ranks_vector = query_chunks(collection_name=collection_name, question=question)

    # 2. BM25 search over the same ChromaDB chunks
    bm25, chunks = build_bm25_from_collection(collection_name)
    ranks_bm25 = search_bm25(query=question, bm25=bm25, chunks=chunks)

    # 3. Combine with RRF and return final top_k
    return rrf_merge(ranks_vector, ranks_bm25, k=60, top_k=top_k)


def re_rank_search(collection_name: str, question: str, top_k: int = 5) -> list[dict]:
    hybrid_results = hybrid_search(collection_name, question, top_k=20)
    print("hybrid_results:{}".format(len(hybrid_results)))
    re_rank_results = compute_re_rank(
        question=question,
        hybrid_results=hybrid_results,
        top_k=top_k,
    )
    print("re_rank_results:{}".format(len(re_rank_results)))
    return re_rank_results

