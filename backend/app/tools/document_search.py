"""
Tool 1: Document Search
Searches ChromaDB for relevant policy/SOP/agreement content.
Never invents information — returns only what is in the vector store.
"""
import logging
from typing import Optional, List
from app.ingestion.pdf_ingestion import get_chroma_collection

log = logging.getLogger("document_search")

MAX_RESULTS = 5


def search_documents(
    query: str,
    n_results: int = MAX_RESULTS,
    status_filter: Optional[str] = None,
    customer_filter: Optional[str] = None,
    document_type_filter: Optional[str] = None,
) -> dict:
    """
    Search ChromaDB for relevant document chunks.

    Args:
        query: Natural-language search query.
        n_results: Number of results to return.
        status_filter: "CURRENT" or "DEPRECATED" — if set, restrict to that status.
        customer_filter: Customer name — if set, restrict to that customer's documents.
        document_type_filter: e.g. "support_policy", "sop", "enterprise_agreement".

    Returns:
        dict with 'results' list and 'total_found' count.
        Each result contains: text, source, metadata, relevance_score.
    """
    try:
        collection = get_chroma_collection()
    except Exception as exc:
        log.error("ChromaDB connection failed: %s", exc)
        return {"results": [], "total_found": 0, "error": str(exc)}

    # Build optional where filter
    where: dict = {}
    conditions = []

    if status_filter:
        conditions.append({"status": {"$eq": status_filter}})
    if customer_filter:
        conditions.append({"customer": {"$eq": customer_filter}})
    if document_type_filter:
        conditions.append({"document_type": {"$eq": document_type_filter}})

    if len(conditions) == 1:
        where = conditions[0]
    elif len(conditions) > 1:
        where = {"$and": conditions}

    try:
        query_kwargs = {
            "query_texts": [query],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            query_kwargs["where"] = where

        raw = collection.query(**query_kwargs)
    except Exception as exc:
        log.error("ChromaDB query failed: %s", exc)
        return {"results": [], "total_found": 0, "error": str(exc)}

    results = []
    docs = raw.get("documents", [[]])[0]
    metas = raw.get("metadatas", [[]])[0]
    distances = raw.get("distances", [[]])[0]

    for doc, meta, dist in zip(docs, metas, distances):
        # Cosine distance → similarity score (0–1, higher = more similar)
        similarity = round(1 - dist, 4)

        status = meta.get("status", "UNKNOWN")
        is_deprecated = status == "DEPRECATED"

        results.append({
            "text": doc,
            "source": meta.get("source", "unknown"),
            "document_name": meta.get("document_name", ""),
            "document_type": meta.get("document_type", ""),
            "customer": meta.get("customer", "") or None,
            "status": status,
            "version": meta.get("version", ""),
            "is_deprecated": is_deprecated,
            "similarity": similarity,
        })

    log.info(
        "search_documents query='%s' filter=%s → %d results",
        query[:60],
        where or "none",
        len(results),
    )
    return {
        "results": results,
        "total_found": len(results),
        "query": query,
    }


def search_current_documents(query: str, n_results: int = MAX_RESULTS) -> dict:
    """Convenience wrapper: search only CURRENT (non-deprecated) documents."""
    return search_documents(query, n_results=n_results, status_filter="CURRENT")


def search_customer_documents(
    query: str, customer: str, n_results: int = MAX_RESULTS
) -> dict:
    """Convenience wrapper: search documents for a specific customer."""
    return search_documents(query, n_results=n_results, customer_filter=customer)
