"""
PDF → ChromaDB RAG ingestion pipeline.

Uses sentence-transformers for embeddings (runs locally, no API key required).
Claude API is used for chat — NOT for embeddings.

Processes 6 PDF documents from data/pdfs/:
  1. 01_Support_Policy_v3_CURRENT.pdf            → status=CURRENT
  2. 02_Support_Policy_v2_DEPRECATED.pdf          → status=DEPRECATED
  3. 03_Cancellation_and_Service_Credit_SOP_v4.pdf → status=CURRENT
  4. 04_Product_Operations_Guide_and_Known_Issues.pdf → status=CURRENT
  5. 05_Northstar_Logistics_Enterprise_Agreement.pdf  → status=CURRENT, customer=Northstar Logistics
  6. 06_LumenWorks_Service_Agreement.pdf              → status=CURRENT, customer=LumenWorks

Pipeline:
  PDF → text extraction (PyMuPDF) → cleaning → chunking
      → embeddings (sentence-transformers/all-MiniLM-L6-v2) → ChromaDB

Safe to run multiple times (re-ingests each document from scratch).
"""
import sys
import logging
import re
import hashlib
from pathlib import Path
from typing import List

# backend/ must be on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import fitz  # PyMuPDF
import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("pdf_ingestion")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# parents[3] from backend/app/ingestion/pdf_ingestion.py  →  AI chatbot/
REPO_ROOT = Path(__file__).resolve().parents[3]
PDF_DIR = REPO_ROOT / "data" / "pdfs"
CHROMA_PATH = REPO_ROOT / "chroma_db"

log.info("REPO_ROOT resolved to: %s", REPO_ROOT)
log.info("PDF_DIR: %s (exists=%s)", PDF_DIR, PDF_DIR.exists())
log.info("CHROMA_PATH: %s", CHROMA_PATH)

COLLECTION_NAME = "parcelpilot_docs"

# Embedding model — runs 100% locally, no API key required
EMBEDDING_MODEL = "all-MiniLM-L6-v2"

# ---------------------------------------------------------------------------
# Document metadata catalogue
# ---------------------------------------------------------------------------
DOCUMENT_CATALOGUE = [
    {
        "filename": "01_Support_Policy_v3_CURRENT.pdf",
        "document_name": "Support Policy v3",
        "document_type": "support_policy",
        "customer": "",
        "status": "CURRENT",
        "version": "v3",
    },
    {
        "filename": "02_Support_Policy_v2_DEPRECATED.pdf",
        "document_name": "Support Policy v2",
        "document_type": "support_policy",
        "customer": "",
        "status": "DEPRECATED",
        "version": "v2",
    },
    {
        "filename": "03_Cancellation_and_Service_Credit_SOP_v4.pdf",
        "document_name": "Cancellation and Service Credit SOP v4",
        "document_type": "sop",
        "customer": "",
        "status": "CURRENT",
        "version": "v4",
    },
    {
        "filename": "04_Product_Operations_Guide_and_Known_Issues.pdf",
        "document_name": "Product Operations Guide and Known Issues",
        "document_type": "operations_guide",
        "customer": "",
        "status": "CURRENT",
        "version": "v1",
    },
    {
        "filename": "05_Northstar_Logistics_Enterprise_Agreement.pdf",
        "document_name": "Northstar Logistics Enterprise Agreement",
        "document_type": "enterprise_agreement",
        "customer": "Northstar Logistics",
        "status": "CURRENT",
        "version": "v1",
    },
    {
        "filename": "06_LumenWorks_Service_Agreement.pdf",
        "document_name": "LumenWorks Service Agreement",
        "document_type": "service_agreement",
        "customer": "LumenWorks",
        "status": "CURRENT",
        "version": "v1",
    },
]

# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

def extract_text_from_pdf(pdf_path: Path) -> str:
    """Extract and lightly clean text from a PDF using PyMuPDF."""
    doc = fitz.open(str(pdf_path))
    pages = []
    for page in doc:
        text = page.get_text("text")
        # Collapse excessive blank lines
        text = re.sub(r"\n{3,}", "\n\n", text)
        pages.append(text.strip())
    doc.close()
    return "\n\n".join(pages)


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def chunk_text(text: str, chunk_size: int = 900, overlap: int = 150) -> List[str]:
    """
    Split text into overlapping chunks, preferring paragraph boundaries.
    Removes chunks shorter than 60 characters (headers/noise).
    """
    paragraphs = [p.strip() for p in re.split(r"\n\n+", text) if p.strip()]
    chunks: List[str] = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 <= chunk_size:
            current = (current + "\n\n" + para).strip() if current else para
        else:
            if current:
                chunks.append(current)
                # Start next chunk with overlap tail
                overlap_text = current[-overlap:].strip()
                current = (overlap_text + "\n\n" + para).strip()
            else:
                # Paragraph alone exceeds chunk_size — hard split
                for i in range(0, len(para), chunk_size - overlap):
                    chunks.append(para[i: i + chunk_size])
                current = ""

    if current:
        chunks.append(current)

    # Filter noise
    return [c for c in chunks if len(c) >= 60]


# ---------------------------------------------------------------------------
# ChromaDB setup — local sentence-transformers embeddings
# ---------------------------------------------------------------------------

_chroma_client = None
_chroma_collection = None

def get_chroma_collection():
    """
    Return an ephemeral ChromaDB collection using local sentence-transformers.
    Creates it if it doesn't exist.
    """
    global _chroma_client, _chroma_collection
    
    if _chroma_collection is not None:
        return _chroma_collection
        
    embedding_fn = SentenceTransformerEmbeddingFunction(
        model_name=EMBEDDING_MODEL
    )
    
    if _chroma_client is None:
        _chroma_client = chromadb.EphemeralClient()
        
    _chroma_collection = _chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )
    return _chroma_collection



# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------

def ingest_all_pdfs(force_reingest: bool = True) -> dict:
    """
    Ingest all catalogued PDFs into ChromaDB.

    Args:
        force_reingest: If True, delete existing chunks for each document
                        before re-adding them. Ensures idempotency.
    Returns:
        Summary dict: {filename: chunk_count | "NOT FOUND" | "EMPTY"}
    """
    CHROMA_PATH.mkdir(parents=True, exist_ok=True)
    collection = get_chroma_collection()
    summary = {}

    for doc_meta in DOCUMENT_CATALOGUE:
        pdf_path = PDF_DIR / doc_meta["filename"]

        if not pdf_path.exists():
            log.warning("PDF not found, skipping: %s", pdf_path)
            summary[doc_meta["filename"]] = "NOT FOUND"
            continue

        log.info("Processing: %s", doc_meta["filename"])

        # 1. Extract
        raw_text = extract_text_from_pdf(pdf_path)
        if not raw_text.strip():
            log.warning("Empty text extracted from %s", doc_meta["filename"])
            summary[doc_meta["filename"]] = "EMPTY"
            continue

        # 2. Chunk
        chunks = chunk_text(raw_text)
        log.info("  → %d chunks", len(chunks))

        # 3. Delete existing chunks for this document (idempotency)
        if force_reingest:
            try:
                existing = collection.get(where={"source": doc_meta["filename"]})
                if existing["ids"]:
                    collection.delete(ids=existing["ids"])
                    log.info("  → Deleted %d stale chunks", len(existing["ids"]))
            except Exception as exc:
                log.warning("  → Could not delete existing chunks: %s", exc)

        # 4. Build IDs / documents / metadatas
        ids, documents, metadatas = [], [], []
        for i, chunk in enumerate(chunks):
            chunk_id = hashlib.md5(
                f"{doc_meta['filename']}::chunk::{i}".encode()
            ).hexdigest()
            ids.append(chunk_id)
            documents.append(chunk)
            metadatas.append({
                "source":        doc_meta["filename"],
                "document_name": doc_meta["document_name"],
                "document_type": doc_meta["document_type"],
                "customer":      doc_meta["customer"],   # "" for general docs
                "status":        doc_meta["status"],
                "version":       doc_meta["version"],
                "chunk_index":   i,
            })

        # 5. Upsert in batches of 50
        batch_size = 50
        for start in range(0, len(ids), batch_size):
            end = start + batch_size
            collection.upsert(
                ids=ids[start:end],
                documents=documents[start:end],
                metadatas=metadatas[start:end],
            )

        summary[doc_meta["filename"]] = len(chunks)
        log.info("  ✓ Ingested %d chunks", len(chunks))

    total_chunks = sum(v for v in summary.values() if isinstance(v, int))
    log.info("Ingestion complete. Total chunks: %d", total_chunks)
    return summary


if __name__ == "__main__":
    result = ingest_all_pdfs()
    print("\n=== PDF INGESTION SUMMARY ===")
    for fname, count in result.items():
        status = f"{count} chunks" if isinstance(count, int) else count
        print(f"  {fname}: {status}")
    print()
