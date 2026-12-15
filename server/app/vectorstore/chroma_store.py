"""
vectorstore/chroma_store.py
---------------------------
ChromaDB Vector Store interface for Phase 3.

WHAT IS A VECTOR DATABASE?
--------------------------
A standard database (like SQL) lets you search for exact words or numbers:
  SELECT * FROM documents WHERE text LIKE '%leave%'

A vector database stores high-dimensional vectors and lets you search
by MATHEMATICAL SIMILARITY rather than keyword matching:
  "Find the 3 chunks whose vectors are closest to the user's question vector"

HOW DOES SIMILARITY WORK?
-------------------------
We configure ChromaDB with `hnsw:space: "cosine"`.
ChromaDB computes the cosine distance $d$ between vectors.
Cosine distance ranges from 0.0 (identical vectors) to 2.0 (opposite).

We convert distance into a similarity score from 0.0 to 1.0:
  similarity = max(0.0, min(1.0, 1.0 - (distance / 2.0)))
Or for normalized vectors:
  similarity = 1.0 - distance (clamped to 0.0 .. 1.0)
"""

from pathlib import Path
from typing import List, Dict, Any, Optional
import threading

# ── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parents[2]   # server/
CHROMA_DATA_DIR = BASE_DIR / "data" / "chroma"
CHROMA_DATA_DIR.mkdir(parents=True, exist_ok=True)

COLLECTION_NAME = "enterprise_knowledge_base"

_client_instance = None
_client_lock = threading.Lock()


def get_chroma_client():
    """Return a persistent ChromaDB client singleton."""
    global _client_instance
    if _client_instance is None:
        with _client_lock:
            if _client_instance is None:
                import chromadb
                from chromadb.config import Settings
                _client_instance = chromadb.PersistentClient(
                    path=str(CHROMA_DATA_DIR),
                    settings=Settings(anonymized_telemetry=False)
                )
    return _client_instance


def get_collection():
    """
    Get or create the enterprise knowledge base collection.
    We configure cosine distance for vector comparison.
    """
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}
    )


def add_document_chunks(
    document_id: str,
    filename: str,
    chunks: List[Dict[str, Any]],
    embeddings: List[List[float]],
    page_number: Optional[int] = None,
    domain: Optional[str] = None,
    security_status: str = "CLEAN",
    trust_level: str = "untrusted_evidence",
) -> int:
    """
    Index a list of chunks into ChromaDB along with their embedding vectors and domain metadata.

    Args:
        document_id: UUID of the parent document.
        filename: Original file name (e.g. "leave-policy.pdf").
        chunks: List of chunk dicts (each with 'id' and 'text').
        embeddings: List of 384-dimensional float vectors matching the chunks.
        page_number: Optional page number if extracted from a specific page.
        domain: Customer domain category (HR, Finance, IT).

    Returns:
        The number of chunks successfully indexed.
    """
    if not chunks or not embeddings:
        return 0

    if len(chunks) != len(embeddings):
        raise ValueError("Number of chunks and embeddings must match.")

    collection = get_collection()

    # ChromaDB requires lists of ids, embeddings, documents (texts), and metadatas
    ids = []
    documents = []
    metadatas = []

    for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
        chunk_id = chunk.get("id", f"{document_id}-{idx:03d}")
        text = chunk.get("text", "")
        # ChromaDB requires unique IDs per vector
        unique_id = f"{document_id}_{chunk_id}"

        metadata = {
            "document_id": document_id,
            "filename": filename,
            "chunk_id": chunk_id,
            "chunk_index": idx,
            "domain": domain or "General",
            "security_status": security_status,
            "trust_level": trust_level,
        }
        # Per-chunk page takes precedence over document-level fallback
        effective_page = chunk.get("page") if chunk.get("page") is not None else page_number
        if effective_page is not None and int(effective_page) > 0:
            metadata["page"] = int(effective_page)

        ids.append(unique_id)
        documents.append(text)
        metadatas.append(metadata)

    # Upsert (insert or update) into ChromaDB
    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas
    )

    return len(ids)


def query_vector_store(
    query_embedding: List[float],
    top_k: int = 3,
    domain: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Query the vector store with a question embedding and return the top-K matches,
    optionally filtered by knowledge domain.

    Args:
        query_embedding: The vector representation of the user question.
        top_k: Number of nearest neighbors to retrieve.
        domain: Optional knowledge domain filter (HR, Finance, IT).

    Returns:
        List of dicts with score, distance, chunk details, and domain metadata.
    """
    collection = get_collection()
    count = collection.count()

    if count == 0:
        return []

    # top_k cannot exceed the number of elements in the collection
    actual_k = min(top_k, count)
    # Query Chroma with broad candidate pool to allow deduplication of repeated document uploads
    candidate_k = min(count, max(actual_k * 10, 50))

    query_kwargs: Dict[str, Any] = {
        "query_embeddings": [query_embedding],
        "n_results": candidate_k,
        "include": ["documents", "metadatas", "distances"]
    }

    # Apply Chroma where filter if domain specified and not "All"
    if domain and str(domain).strip().lower() not in ["", "all", "none"]:
        query_kwargs["where"] = {"domain": str(domain).strip()}

    try:
        results = collection.query(**query_kwargs)
    except Exception as exc:
        if "where" in query_kwargs:
            raise RuntimeError(f"Metadata filter query failed for domain '{domain}': {exc}") from exc
        raise exc

    formatted_results = []
    deferred_results = []
    seen_keys = set()
    doc_chunk_counts = {}

    if results and results.get("ids") and results["ids"][0]:
        ids = results["ids"][0]
        documents = results["documents"][0] if results.get("documents") else []
        metadatas = results["metadatas"][0] if results.get("metadatas") else []
        distances = results["distances"][0] if results.get("distances") else []

        for i in range(len(ids)):
            metadata = metadatas[i] if i < len(metadatas) else {}
            # Never return BLOCKED documents from retrieval
            if str(metadata.get("security_status", "")).upper() == "BLOCKED":
                continue

            text = documents[i] if i < len(documents) else ""
            dist = distances[i] if i < len(distances) else 1.0

            doc_id = metadata.get("document_id", "")
            chunk_id = metadata.get("chunk_id", ids[i])
            dedup_key = (doc_id, chunk_id) if (doc_id or chunk_id) else ids[i]
            if dedup_key in seen_keys:
                continue
            seen_keys.add(dedup_key)

            # In Chroma cosine space: distance is 1 - cosine_similarity
            # Therefore similarity score = max(0.0, 1.0 - dist)
            similarity_score = max(0.0, min(1.0, 1.0 - dist))
            rounded_score = round(similarity_score, 4)

            entry = {
                "chunk_id": metadata.get("chunk_id", ids[i]),
                "source": metadata.get("filename", "Unknown document"),
                "document_id": metadata.get("document_id", ""),
                "domain": metadata.get("domain", "General"),
                "page": metadata.get("page", None),
                "security_status": metadata.get("security_status", "LEGACY_UNSCANNED"),
                "trust_level": metadata.get("trust_level", "untrusted_evidence"),
                "score": rounded_score,
                "distance": round(dist, 4),
                "text": text
            }

            source_name = entry["source"]
            # To ensure multi-source diversity when top_k > 2, cap at 2 chunks per doc on first pass
            if actual_k > 2 and doc_chunk_counts.get(source_name, 0) >= 2:
                deferred_results.append(entry)
                continue

            doc_chunk_counts[source_name] = doc_chunk_counts.get(source_name, 0) + 1
            formatted_results.append(entry)

            if len(formatted_results) >= actual_k:
                break

        # If not enough unique docs to fill actual_k, pull from deferred results
        for entry in deferred_results:
            if len(formatted_results) >= actual_k:
                break
            formatted_results.append(entry)

    # Sort descending by similarity score
    formatted_results.sort(key=lambda x: x["score"], reverse=True)
    return formatted_results


def delete_document_vectors(document_id: str) -> bool:
    """
    Remove all chunk vectors belonging to a given document_id from ChromaDB.
    """
    try:
        collection = get_collection()
        collection.delete(where={"document_id": document_id})
        return True
    except Exception:
        return False


def get_vector_store_stats() -> Dict[str, Any]:
    """Return stats about the vector database."""
    try:
        collection = get_collection()
        return {
            "collection_name": COLLECTION_NAME,
            "total_chunks_indexed": collection.count(),
            "storage_path": str(CHROMA_DATA_DIR)
        }
    except Exception as exc:
        return {
            "collection_name": COLLECTION_NAME,
            "total_chunks_indexed": 0,
            "error": str(exc)
        }
