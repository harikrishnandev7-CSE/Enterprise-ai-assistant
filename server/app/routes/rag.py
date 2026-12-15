"""
routes/rag.py
-------------
API routes for Phase 3 RAG Retrieval Pipeline.

Provides:
  POST /rag/search  (and /api/rag/search)  - Retrieve relevant chunks for a question
  GET  /rag/stats   (and /api/rag/stats)   - Get vector store & embedding metadata
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from typing import List, Optional, Any

from app.services.auth_service import require_role

from app.services.retrieval_service import search_knowledge_base, DEFAULT_SIMILARITY_THRESHOLD, DEFAULT_TOP_K
from app.services.customer_config_service import get_customer_config
from app.services.embedding_service import get_model_info
from app.vectorstore.chroma_store import get_vector_store_stats

from app.models.errors import ErrorCode

router = APIRouter(tags=["RAG Retrieval Pipeline"])


# ── Request / Response Pydantic Schemas ──────────────────────────────────────

class SearchRequest(BaseModel):
    query: str = Field(..., description="The natural language question to search the knowledge base for.", min_length=1)
    top_k: Optional[int] = Field(default=None, ge=1, le=20, description="Number of top relevant chunks to retrieve.")
    threshold: Optional[float] = Field(default=None, ge=0.0, le=1.0, description="Minimum cosine similarity score (0.0 to 1.0).")
    domain: Optional[str] = Field(default=None, description="Optional knowledge domain filter: HR, Finance, IT, or All")


class SearchResultChunk(BaseModel):
    chunk_id: str
    source: str
    domain: Optional[str] = "General"
    document_id: Optional[str] = None
    page: Optional[int] = None
    score: float
    dense_score: Optional[float] = None
    bm25_score: Optional[float] = None
    rrf_score: Optional[float] = None
    retrieval_method: Optional[str] = None
    distance: Optional[float] = None
    text: str


class SearchResponse(BaseModel):
    success: bool = True
    query: str
    domain: Optional[str] = None
    top_k: int
    threshold: float
    total_found: int
    results: List[SearchResultChunk]
    message: Optional[str] = None


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post(
    "/search",
    response_model=SearchResponse,
    summary="Retrieve semantically relevant chunks from the knowledge base",
    description="Embeds the user question, performs cosine similarity search in ChromaDB with optional domain filtering, and returns top-K matching chunks."
)
async def search_endpoint(payload: SearchRequest, _user: dict = Depends(require_role("admin", "user"))):
    """
    Search knowledge base for chunks relevant to the given query.
    """
    try:
        results = search_knowledge_base(
            query=payload.query,
            top_k=payload.top_k,
            threshold=payload.threshold,
            domain=payload.domain,
        )
        return results
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": ErrorCode.INVALID_INPUT, "message": str(exc)}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": ErrorCode.RAG_SEARCH_ERROR, "message": "Failed to search the knowledge base. Please try again."}
        )


@router.get(
    "/stats",
    summary="Get RAG vector database & embedding model metadata"
)
async def stats_endpoint(_user: dict = Depends(require_role("admin", "user"))):
    """
    Return statistics about indexed chunks and the local embedding model.
    """
    config = get_customer_config()
    return {
        "embedding_model": get_model_info(),
        "vector_store": get_vector_store_stats(),
        "default_threshold": config.get("grounding_threshold", DEFAULT_SIMILARITY_THRESHOLD),
        "default_top_k": config.get("rag_top_k", DEFAULT_TOP_K),
        "phase": "1 - Advanced Hybrid RAG (Dense + BM25 + RRF)"
    }
