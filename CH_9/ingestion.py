import chromadb
from sentence_transformers import SentenceTransformer
from dotenv import load_dotenv
import os
from config import SCRIPT_DIR
from pathlib import Path
import json
import re



load_dotenv(dotenv_path=SCRIPT_DIR.parent / ".env")

EMBEDDING_MODEL= os.getenv("EMBEDDING_MODEL")

# 1. Load open-source embedding model
model = SentenceTransformer(EMBEDDING_MODEL)

# 2. Initialize persistent Chroma client (saves to a local folder)
client = chromadb.PersistentClient(path=str(SCRIPT_DIR / "policies_store"))



def clear_collection(collection_name: str = "policies") -> None:
    """Deletes all chunks in a ChromaDB collection and recreates it empty."""
    try:
        client.delete_collection(name=collection_name)
        print(f"[Chroma] Deleted collection '{collection_name}'.")
    except Exception:
        print(f"[Chroma] Collection '{collection_name}' did not exist.")

    client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )
    print(f"[Chroma] Recreated empty collection '{collection_name}'.")


def view_collection(collection_name: str = "policies") -> None:
    """Prints the exact raw structure stored in ChromaDB without any modification."""
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )
    data = collection.get(include=["documents", "metadatas"])
    print(json.dumps(data, indent=2, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))

def get_existing_documents(collection_name: str) -> set[str]:
    """Returns a set of document_names already stored in the collection."""
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )
    existing = collection.get(include=["metadatas"])
    return {
        meta["document_name"]
        for meta in existing["metadatas"]
        if meta and "document_name" in meta
    }


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    """Splits text into overlapping character chunks."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end].strip())
        start += chunk_size - overlap
    return [c for c in chunks if c]

def sac_chunk(text: str):
    sections = re.split(r"\n+(?=## )", text.strip())
    heading, details = re.split(r"\n+", sections[0], maxsplit=1)
    subheadings = [f"{heading}\n\n{details}\n\n{s.strip()}" for s in sections[1:]]
    return subheadings

def metadata_extraction(details):
    metadata = {}
    for part in details.split("|"):
        clean_part = part.replace("**", "")
        if ":" in clean_part:
            key, value = clean_part.split(":", 1)  
            metadata[key.strip()] = value.strip()
    return metadata

def sac_chunk_with_metadata(text: str):
    sections = re.split(r"\n+(?=## )", text.strip())
    heading, details = re.split(r"\n+", sections[0], maxsplit=1)
    subheadings = [f"{heading}\n\n{details}\n\n{s.strip()}" for s in sections[1:]]

    return subheadings, metadata_extraction(details=details)


def store_chunks(collection_name: str, chunks: list[dict]) -> None:
    """
    Encodes and upserts document chunks into a ChromaDB collection.
    
    Each item in `chunks` should be a dict with keys:
    'id', 'text', and 'document_name'.
    """
    if not chunks:
        return

    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"}
    )

    texts = [c["text"] for c in chunks]
    chunk_embeddings = model.encode(texts, normalize_embeddings=True).tolist()

    if collection_name == "policies_metadata":
        metadata_keys = ("document_name", "document_id", "version", "effective_date", "owner")
    else:
        metadata_keys = ("document_name",)

    collection.upsert(
        ids=[c["id"] for c in chunks],
        embeddings=chunk_embeddings,
        documents=texts,
        metadatas=[
            {k: c[k] for k in metadata_keys if k in c and c[k] is not None}
            for c in chunks
        ],
    )


def query_chunks(collection_name: str, question: str, top_k: int = 2) -> list[dict]:
    """
    Converts a user question to a vector and retrieves the top_k matching chunks.
    """
    collection = client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"}
    )

    if collection.count() == 0:
        return []
    
    query_vector = model.encode([question], normalize_embeddings=True).tolist()
    if collection_name in ("policies_hybrid", "policies_rerank", "policies_rewrite", "policies_metadata"):
        results = collection.query(
            query_embeddings=query_vector,
            n_results=collection.count(),
            include=["documents", "metadatas", "distances"]
        )
    else:
        results = collection.query(
                query_embeddings=query_vector,
                n_results=top_k,
                include=["documents", "metadatas", "distances"]
            )

    matches = []
    for i in range(len(results["ids"][0])):
        match_data = {
            "rank": i + 1,
            "id": results["ids"][0][i],
            "document_name": results["metadatas"][0][i]["document_name"],
            "text": results["documents"][0][i],
            "similarity": round(1 - results["distances"][0][i], 4)
        }
        if collection_name == "policies_metadata":
            match_data["effective_date"] = results["metadatas"][0][i]["effective_date"]
            match_data["document_id"] = results["metadatas"][0][i]["document_id"]
        matches.append(match_data)
    return matches


def ingest_documents(docs_dir: Path, collection_name: str = "policies") -> None:
    """Scans docs_dir for new files, chunks them, and stores them in ChromaDB."""
    if not docs_dir.exists():
        print(f"[Ingest] Folder not found: {docs_dir}")
        return

    # existing_docs = get_existing_documents(collection_name)
    existing_docs = set()

    # Scan for .txt and .md files (extendable to .pdf if needed)
    files = [f for f in docs_dir.iterdir() if f.is_file() and f.suffix.lower() in {".txt", ".md"}]
    new_files = [f for f in files if f.name not in existing_docs]

    if not new_files:
        print("[Ingest] No new documents found.")
        return

    new_chunks = []
    for file_path in new_files:
        content = file_path.read_text(encoding="utf-8")
        metadata= None
        if collection_name== 'policies':
            parts = chunk_text(content)
        elif collection_name== 'policies_metadata':
            parts, metadata = sac_chunk_with_metadata(content)
        else:
            parts = sac_chunk(content)
        

        for idx, part in enumerate(parts, start=1):
            append_data = {
                "id": f"{file_path.stem}_chunk_{idx:03d}",
                "text": part.strip(),
                "document_name": file_path.name,
            }
            
            if collection_name == "policies_metadata" and metadata:
                append_data.update({
                    "document_id": metadata.get("Document ID", ""),
                    "version": metadata.get("Version", ""),
                    "effective_date": metadata.get("Effective date", ""),
                    "owner": metadata.get("Owner", ""),
                })
                
            new_chunks.append(append_data)


    store_chunks(collection_name=collection_name, chunks=new_chunks)
    print(f"[Ingest] Ingested {len(new_files)} new document(s) ({len(new_chunks)} chunks) into '{collection_name}'.")

