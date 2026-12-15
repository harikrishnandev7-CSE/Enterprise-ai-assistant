"""
services/retrieval_service.py
------------------------------
The RAG Retrieval Service for Phase 3.

WHAT HAPPENS DURING RETRIEVAL?
------------------------------
When a user asks a question like "How many casual leaves do employees get?":

1. Validate the query (check it is not empty).
2. Pass the question through the Embedding Service to produce a 384-d vector.
3. Query ChromaDB to find the top-K chunks with the closest cosine distance.
4. Calculate similarity scores (from 0.0 to 1.0).
5. Apply a Relevance Threshold:
   - If the closest chunk is below the threshold, it means the knowledge base
     has NO relevant information on this topic.
   - We return an empty list with a clear message rather than feeding irrelevant
     garbage to the future LLM!
6. Return the top relevant chunks with their metadata and scores.

IMPORTANT FOR PHASE 3:
----------------------
We do NOT call an LLM here. We stop at returning the retrieved context chunks.
"""

from typing import List, Dict, Any, Optional
from app.services.embedding_service import get_embedding
from app.vectorstore.chroma_store import query_vector_store, get_vector_store_stats
from app.services.customer_config_service import get_customer_config

# Default threshold for cosine similarity.
# Genuine policy matches score >= 0.50, while unrelated/unknown queries score <= 0.40.
# A threshold of 0.42 cleanly filters out unknown queries (like private jet policies)
# while accepting all genuine HR, Finance, and IT policy questions.
DEFAULT_SIMILARITY_THRESHOLD = 0.42
DEFAULT_TOP_K = 3


def search_knowledge_base(
    query: str,
    top_k: Optional[int] = None,
    threshold: Optional[float] = None,
    domain: Optional[str] = None
) -> Dict[str, Any]:
    """
    Search the vector database for chunks semantically relevant to the user query,
    with optional customer domain filtering (HR, Finance, IT).

    Args:
        query: The user's question or search phrase.
        top_k: Number of chunks to retrieve (e.g. 1 to 10).
        threshold: Minimum cosine similarity score required (0.0 to 1.0).
        domain: Optional customer domain filter (HR, Finance, IT).

    Returns:
        Dict matching RAG specification with results, total_found, and domain metadata.
    """
    # 1. Validate Query
    cleaned_query = (query or "").strip()
    if not cleaned_query:
        raise ValueError("Search query cannot be empty.")

    config = get_customer_config()
    configured_top_k = config.get("rag_top_k", DEFAULT_TOP_K)
    configured_threshold = config.get("grounding_threshold", DEFAULT_SIMILARITY_THRESHOLD)

    target_top_k = top_k if top_k is not None else configured_top_k
    target_threshold = threshold if threshold is not None else configured_threshold

    # Bound top_k to reasonable enterprise limits
    effective_k = max(1, min(20, int(target_top_k)))
    effective_threshold = max(0.0, min(1.0, float(target_threshold)))

    # 2. Convert user question into an embedding vector
    query_vector = get_embedding(cleaned_query)

    # 3. Retrieve nearest neighbors from ChromaDB with optional domain filter
    raw_results = query_vector_store(query_vector, top_k=effective_k, domain=domain)

    # 4. Filter by relevance threshold
    filtered_results = [
        item for item in raw_results
        if item.get("score", 0.0) >= effective_threshold
    ]

    # 5. Build response payload
    if not filtered_results:
        return {
            "success": True,
            "query": cleaned_query,
            "domain": domain,
            "top_k": effective_k,
            "threshold": effective_threshold,
            "total_found": 0,
            "results": [],
            "message": f"No sufficiently relevant information was found in the knowledge base{f' for domain {domain}' if domain else ''}."
        }

    return {
        "success": True,
        "query": cleaned_query,
        "domain": domain,
        "top_k": effective_k,
        "threshold": effective_threshold,
        "total_found": len(filtered_results),
        "results": filtered_results,
        "message": f"Retrieved {len(filtered_results)} relevant chunk(s) from knowledge base."
    }
