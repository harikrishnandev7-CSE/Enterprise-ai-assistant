"""
services/document_processor.py
--------------------------------
The document processing & indexing pipeline for Phase 2 & Phase 3.

Pipeline steps:
  1. File validation  (type, size)
  2. Text extraction  (PDF via pypdf with page tracking, TXT via UTF-8)
  3. Text cleaning    (whitespace, blank lines)
  4. Chunking         (via chunker.py)
  5. JSON storage     (saved to data/processed/)
  6. Embedding        (via embedding_service.py)
  7. Vector Indexing  (via chroma_store.py)
  8. Status: "indexed"

WHAT IS pypdf?
--------------
pypdf is a Python library that parses the binary internal structures of PDF files
and extracts the clean textual content across all pages.
"""

import re
import json
import uuid
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

from pypdf import PdfReader

from app.services.chunker import create_chunks, create_page_aware_chunks, make_document_slug
from app.services.embedding_service import get_embeddings
from app.services.bm25_service import invalidate_bm25_cache
from app.services.document_security_scanner import scan_document_text
from app.services.storage_utils import atomic_write_bytes, atomic_write_text
from app.vectorstore.chroma_store import add_document_chunks, delete_document_vectors

logger = logging.getLogger("enterprise_ai.documents")

# ── File constraints ──────────────────────────────────────────────────────────
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024   # 10 MB
ALLOWED_EXTENSIONS  = {".pdf", ".txt"}
ALLOWED_MIME_TYPES  = {"application/pdf", "text/plain"}

# ── Storage paths ─────────────────────────────────────────────────────────────
BASE_DIR       = Path(__file__).resolve().parents[2]   # server/
UPLOADS_DIR    = BASE_DIR / "data" / "uploads"
PROCESSED_DIR  = BASE_DIR / "data" / "processed"

# Ensure the directories exist
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# ── Public interface ──────────────────────────────────────────────────────────

def deduce_domain_from_filename(filename: str) -> str:
    """
    Intelligently deduce customer knowledge domain (HR, Finance, IT)
    from document filename or content heuristics.
    """
    f = (filename or "").lower()
    if any(k in f for k in ["leave", "handbook", "remote-work", "remote_work", "hr", "conduct", "employee"]):
        return "HR"
    elif any(k in f for k in ["expense", "travel", "finance", "reimbursement", "per_diem", "stipend"]):
        return "Finance"
    elif any(k in f for k in ["security", "password", "device", "it", "guideline", "manual", "tech", "network", "vpn"]):
        return "IT"
    return "HR"


def process_document(filename: str, file_bytes: bytes, content_type: str, domain: Optional[str] = None) -> dict:
    """
    Full pipeline: validate -> duplicate check -> save -> extract -> clean -> chunk -> store -> embed -> index.

    Args:
        filename:     Original filename from user upload.
        file_bytes:   Raw bytes of the file.
        content_type: MIME type sent by browser.
        domain:       Optional customer knowledge domain (HR, Finance, IT).

    Returns:
        A dict representing the processed and indexed document with domain metadata.
    """
    # 1. Validate
    _validate_file(filename, file_bytes, content_type)

    # 2. Duplicate Document Replacement Policy
    # If a document with the same filename was previously uploaded, replace it
    # to prevent duplicate knowledge and conflicting context.
    existing_docs = list_documents(sync=False)
    replaced_id = None
    for doc in existing_docs:
        if doc.get("filename") == filename:
            replaced_id = doc.get("document_id")
            delete_document(replaced_id)
            logger.info("Replaced existing document '%s' (previous ID: %s)", filename, replaced_id)
            break

    # Determine domain (user-specified or auto-deduced)
    effective_domain = str(domain).strip() if (domain and str(domain).strip()) else deduce_domain_from_filename(filename)

    # 3. Assign unique ID and metadata
    document_id = str(uuid.uuid4())
    extension   = Path(filename).suffix.lower()          # ".pdf" or ".txt"
    file_type   = extension.lstrip(".")                  # "pdf" or "txt"
    uploaded_at = datetime.now(timezone.utc).isoformat()

    # 4. Save original file atomically
    safe_filename = f"{document_id}{extension}"
    upload_path   = UPLOADS_DIR / safe_filename
    atomic_write_bytes(upload_path, file_bytes)

    # 5. Extract raw text (page-aware for PDFs)
    try:
        raw_pages, page_count = _extract_pages_and_meta(upload_path, file_type, file_bytes)
    except ValueError:
        upload_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        upload_path.unlink(missing_ok=True)
        if file_type == "pdf":
            raise RuntimeError("Unable to process this PDF.") from exc
        raise RuntimeError(f"Text extraction failed: {exc}") from exc

    # 6. Clean text & 7. Chunk text (preserving page provenance for PDFs)
    document_slug = make_document_slug(filename)
    if file_type == "pdf":
        cleaned_pages = [(p_num, _clean_text(p_text)) for p_num, p_text in raw_pages]
        cleaned_pages = [(p_num, p_text) for p_num, p_text in cleaned_pages if p_text.strip()]
        if not cleaned_pages:
            upload_path.unlink(missing_ok=True)
            raise ValueError("The document does not contain usable text.")
        chunks = create_page_aware_chunks(cleaned_pages, document_slug)
    else:
        cleaned_text = _clean_text(raw_pages[0][1]) if raw_pages else ""
        if not cleaned_text.strip():
            upload_path.unlink(missing_ok=True)
            raise ValueError("The document does not contain usable text.")
        chunks = create_chunks(cleaned_text, document_slug)

    if not chunks:
        upload_path.unlink(missing_ok=True)
        raise ValueError("The document was too short to produce any chunks.")

    # 7b. Scan extracted text for indirect prompt injection (preserves original text)
    full_extracted_text = "\n\n".join(c["text"] for c in chunks)
    security_scan = scan_document_text(full_extracted_text, filename=filename)
    security_status = security_scan["security_status"]
    trust_level = security_scan["trust_level"]

    # 8. Generate Embeddings & Index in Vector DB (preserving per-chunk page & security metadata)
    chunk_texts = [c["text"] for c in chunks]
    try:
        embeddings = get_embeddings(chunk_texts)
        add_document_chunks(
            document_id=document_id,
            filename=filename,
            chunks=chunks,
            embeddings=embeddings,
            domain=effective_domain,
            security_status=security_status,
            trust_level=trust_level,
        )
        status_value = "indexed"
    except Exception as exc:
        # If vector indexing fails, keep chunked data but note status
        logger.warning("Vector indexing exception: %s", exc)
        status_value = "processed"

    indexed_at = datetime.now(timezone.utc).isoformat() if status_value == "indexed" else None

    # 8. Build full processed document record
    processed = {
        "document_id": document_id,
        "filename":    filename,
        "source":      filename,
        "domain":      effective_domain,
        "file_type":   file_type,
        "chunk_count": len(chunks),
        "status":      status_value,
        "security_status": security_status,
        "trust_level": trust_level,
        "security_reason_codes": security_scan["reason_codes"],
        "uploaded_at": uploaded_at,
        "indexed_at":  indexed_at,
        "page_count":  page_count,
        "chunks":      chunks,
    }

    # 9. Atomically save to data/processed/<document_id>.json and invalidate BM25 cache
    processed_path = PROCESSED_DIR / f"{document_id}.json"
    atomic_write_text(processed_path, json.dumps(processed, indent=2, ensure_ascii=False))
    invalidate_bm25_cache()

    return processed


KNOWLEDGE_BASE_DIR = BASE_DIR.parent / "knowledge-base"


def sync_knowledge_base_directory():
    """
    Scan knowledge-base directory and automatically ingest and index
    any txt or pdf documents that are not yet processed.
    """
    if not KNOWLEDGE_BASE_DIR.exists():
        return

    existing_filenames = set()
    for json_file in PROCESSED_DIR.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            if data.get("filename"):
                existing_filenames.add(data["filename"])
        except Exception:
            pass

    for file_path in KNOWLEDGE_BASE_DIR.glob("*"):
        if file_path.is_file() and file_path.suffix.lower() in ALLOWED_EXTENSIONS:
            if file_path.name not in existing_filenames:
                try:
                    ctype = "text/plain" if file_path.suffix.lower() == ".txt" else "application/pdf"
                    domain = deduce_domain_from_filename(file_path.name)
                    process_document(file_path.name, file_path.read_bytes(), ctype, domain=domain)
                    logger.info("Auto-indexed knowledge base document (%s): %s", domain, file_path.name)
                except Exception as exc:
                    logger.warning("Auto-indexing skipped for %s: %s", file_path.name, exc)


def list_documents(sync: bool = True) -> list[dict]:
    """
    Return a list of all processed/indexed documents (metadata only).
    Automatically checks and ingests any new files in the knowledge-base folder.
    """
    if sync:
        sync_knowledge_base_directory()

    documents = []
    for json_file in sorted(PROCESSED_DIR.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            domain = data.get("domain") or deduce_domain_from_filename(data.get("filename", ""))
            documents.append({
                "document_id": data["document_id"],
                "filename":    data["filename"],
                "source":      data.get("source", data["filename"]),
                "domain":      domain,
                "file_type":   data["file_type"],
                "chunk_count": data["chunk_count"],
                "status":      data.get("status", "indexed"),
                "uploaded_at": data.get("uploaded_at", ""),
                "indexed_at":  data.get("indexed_at", None),
                "page_count":  data.get("page_count", None),
            })
        except Exception:
            continue
    return documents


def get_document(document_id: str) -> dict | None:
    """Return the full processed document with all chunks by ID."""
    json_file = PROCESSED_DIR / f"{document_id}.json"
    if not json_file.exists():
        return None
    data = json.loads(json_file.read_text(encoding="utf-8"))
    if "domain" not in data:
        data["domain"] = deduce_domain_from_filename(data.get("filename", ""))
    return data


def delete_document(document_id: str) -> bool:
    """
    Delete processed JSON, source upload file, AND vector embeddings from ChromaDB.
    """
    json_file = PROCESSED_DIR / f"{document_id}.json"
    if not json_file.exists():
        return False

    try:
        data      = json.loads(json_file.read_text(encoding="utf-8"))
        file_type = data.get("file_type", "")
        extension = f".{file_type}" if file_type else ""
    except Exception:
        extension = ""

    # 1. Delete ChromaDB vector embeddings
    delete_document_vectors(document_id)

    # 2. Remove processed JSON
    json_file.unlink(missing_ok=True)

    # 3. Remove original uploaded file
    upload_path = UPLOADS_DIR / f"{document_id}{extension}"
    upload_path.unlink(missing_ok=True)
    invalidate_bm25_cache()

    return True


def ensure_all_documents_indexed():
    """
    Helper to check all saved processed documents and index any unindexed ones into ChromaDB.
    Also backfills domain metadata on any legacy documents and syncs knowledge-base folder.
    """
    try:
        sync_knowledge_base_directory()
    except Exception as exc:
        logger.warning("Knowledge base directory auto-sync warning: %s", exc)

    for json_file in sorted(PROCESSED_DIR.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            doc_id = data.get("document_id")
            filename = data.get("filename", "")
            domain = data.get("domain") or deduce_domain_from_filename(filename)
            data["domain"] = domain
            data["source"] = filename

            chunks = data.get("chunks", [])
            needs_save = False

            if "domain" not in data or data.get("status") != "indexed":
                needs_save = True

            if chunks and (data.get("status") != "indexed" or "domain" not in data):
                chunk_texts = [c["text"] for c in chunks]
                embeddings = get_embeddings(chunk_texts)
                add_document_chunks(
                    document_id=doc_id,
                    filename=filename,
                    chunks=chunks,
                    embeddings=embeddings,
                    domain=domain
                )
                data["status"] = "indexed"
                data["indexed_at"] = datetime.now(timezone.utc).isoformat()
                needs_save = True

            if needs_save:
                json_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
                invalidate_bm25_cache()
        except Exception as exc:
            logger.warning("ensure_all_documents_indexed warning on %s: %s", json_file.name, exc)
            continue


# ── Private helpers ───────────────────────────────────────────────────────────

def _validate_file(filename: str, file_bytes: bytes, content_type: str) -> None:
    """Validate file extension, MIME type, size, and actual content signature (magic bytes/encoding)."""
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported document type. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )

    if content_type and content_type not in ALLOWED_MIME_TYPES:
        if content_type != "application/octet-stream":
            raise ValueError(
                f"Unsupported document type: unexpected content type '{content_type}' for a {extension} file."
            )

    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise ValueError(f"File exceeds maximum size of {mb} MB.")

    if len(file_bytes) == 0:
        raise ValueError("The document does not contain usable text.")

    if extension == ".pdf":
        if not file_bytes.lstrip().startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file: missing %PDF- header signature.")
    elif extension == ".txt":
        if b"\x00" in file_bytes:
            raise ValueError("Invalid text file: binary null bytes detected.")
        try:
            file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                file_bytes.decode("latin-1")
            except Exception as exc:
                raise ValueError("Invalid text file: unsupported character encoding.") from exc


def _extract_pages_and_meta(file_path: Path, file_type: str, file_bytes: bytes) -> tuple[list[tuple[int, str]], Optional[int]]:
    """Extract (page_number, text) pairs and total page count from PDF or TXT."""
    if file_type == "pdf":
        try:
            reader = PdfReader(str(file_path))
            num_pages = len(reader.pages)
        except Exception as exc:
            raise RuntimeError("Unable to process this PDF.") from exc

        if num_pages == 0:
            raise ValueError("The document does not contain usable text.")

        page_entries: list[tuple[int, str]] = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                t = page.extract_text()
                if t and t.strip():
                    page_entries.append((idx, t))
            except Exception:
                continue

        if not page_entries:
            raise ValueError("The document does not contain usable text.")

        return page_entries, num_pages
    elif file_type == "txt":
        try:
            text = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = file_bytes.decode("latin-1")
            except Exception:
                raise ValueError("The document does not contain usable text.")
        if not text.strip():
            raise ValueError("The document does not contain usable text.")
        return [(1, text)], None
    else:
        raise ValueError(f"Unsupported document type: {file_type}")


def _clean_text(text: str) -> str:
    """Normalize extracted text whitespace and formatting."""
    # Collapse multiple inline spaces
    text = re.sub(r'[^\S\n]+', ' ', text)
    # Collapse 3+ newlines into 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    # Strip trailing whitespace on each line
    lines = [line.rstrip() for line in text.splitlines()]
    text  = '\n'.join(lines)
    return text.strip()
