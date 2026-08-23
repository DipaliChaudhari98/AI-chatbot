"""
Source Reliability and Trust Layer.

Provides utilities to:
1. Score and rank document sources by reliability.
2. Detect conflicts between sources.
3. Format source citations for responses.
4. Generate confidence and uncertainty signals.
"""
from typing import List


PRIORITY_ORDER = {
    "enterprise_agreement": 1,
    "service_agreement": 1,
    "sop": 2,
    "support_policy": 3,
    "operations_guide": 4,
}


def rank_results(results: List[dict]) -> List[dict]:
    """
    Re-rank document search results by:
    1. CURRENT before DEPRECATED
    2. Customer agreements before general policies
    3. Similarity score within the same tier
    """
    def sort_key(r):
        is_deprecated = 1 if r.get("status") == "DEPRECATED" else 0
        type_priority = PRIORITY_ORDER.get(r.get("document_type", ""), 99)
        similarity = -(r.get("similarity", 0))  # negative for descending sort
        return (is_deprecated, type_priority, similarity)

    return sorted(results, key=sort_key)


def detect_conflict(results: List[dict]) -> dict:
    """
    Check if multiple CURRENT sources have conflicting information.
    Returns a conflict report.
    """
    current_results = [r for r in results if r.get("status") == "CURRENT"]

    # Simple heuristic: if we have both a customer agreement and a general policy
    # on the same topic, flag potential conflict for the AI to resolve.
    has_agreement = any(
        r.get("document_type") in ("enterprise_agreement", "service_agreement")
        for r in current_results
    )
    has_general_policy = any(
        r.get("document_type") in ("sop", "support_policy")
        for r in current_results
    )

    conflict_detected = has_agreement and has_general_policy

    return {
        "conflict_detected": conflict_detected,
        "has_agreement": has_agreement,
        "has_general_policy": has_general_policy,
        "note": (
            "Customer-specific agreement may override general policy. "
            "Verify which terms apply to this customer."
        ) if conflict_detected else None,
    }


def format_sources(results: List[dict]) -> List[str]:
    """Format source list for display in the chat UI."""
    seen = set()
    sources = []
    for r in results:
        name = r.get("document_name") or r.get("source", "Unknown")
        status = r.get("status", "")
        key = f"{name}|{status}"
        if key not in seen:
            seen.add(key)
            label = f"✓ {name}"
            if status == "DEPRECATED":
                label += " ⚠ DEPRECATED"
            elif r.get("customer"):
                label += f" (Customer: {r['customer']})"
            sources.append(label)
    return sources


def build_reliability_note(results: List[dict]) -> str | None:
    """
    Return a reliability note to include in the response if warranted.
    Returns None if no note is needed.
    """
    deprecated_sources = [r for r in results if r.get("status") == "DEPRECATED"]
    conflict = detect_conflict(results)

    notes = []
    if deprecated_sources:
        names = list({r.get("document_name", r.get("source")) for r in deprecated_sources})
        notes.append(f"⚠ Deprecated document(s) found: {', '.join(names)}. Information may be outdated.")

    if conflict["conflict_detected"]:
        notes.append(
            "⚠ Source conflict detected: a customer-specific agreement and a general policy "
            "both apply. The agreement likely takes precedence, but human review is recommended."
        )

    return "\n".join(notes) if notes else None
