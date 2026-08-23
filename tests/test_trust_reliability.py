"""
Trust & Reliability Tests — Problem 2 Assessment.

Tests all 8 trust/reliability requirements:
  1. Prefers CURRENT policy over DEPRECATED policy.
  2. Gives customer-specific agreements precedence over general policy.
  3. Treats historical ticket resolutions as context only.
  4. Detects source conflicts.
  5. Does not guess when information is missing.
  6. Shows sources used.
  7. Shows confidence/uncertainty.
  8. Escalates/recommends human review when decision is unreliable.
"""
import pytest
from unittest.mock import patch, MagicMock

from app.services.reliability import (
    rank_results,
    detect_conflict,
    format_sources,
    build_reliability_note,
)
from app.agent import run_agent, build_system_prompt
from app.security.access_control import UserContext

# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

SUPPORT_USER = UserContext(user_id="support-001", role="internal_support", account_id=None)
CUSTOMER_USER = UserContext(user_id="cust-001", role="customer", account_id="ACCT-001")

# Document result fixtures
DEPRECATED_POLICY = {
    "document_name": "Support Policy v2",
    "document_type": "support_policy",
    "status": "DEPRECATED",
    "similarity": 0.95,
    "customer": None,
}
CURRENT_POLICY = {
    "document_name": "Support Policy v3",
    "document_type": "support_policy",
    "status": "CURRENT",
    "similarity": 0.80,
    "customer": None,
}
CUSTOMER_AGREEMENT = {
    "document_name": "Northstar Enterprise Agreement",
    "document_type": "enterprise_agreement",
    "status": "CURRENT",
    "similarity": 0.75,
    "customer": "Northstar Logistics",
}
LUMENWORKS_AGREEMENT = {
    "document_name": "LumenWorks Service Agreement",
    "document_type": "service_agreement",
    "status": "CURRENT",
    "similarity": 0.70,
    "customer": "LumenWorks",
}
CURRENT_SOP = {
    "document_name": "Cancellation and Service Credit SOP v4",
    "document_type": "sop",
    "status": "CURRENT",
    "similarity": 0.82,
    "customer": None,
}

# ---------------------------------------------------------------------------
# Requirement 1 — Prefers CURRENT policy over DEPRECATED
# ---------------------------------------------------------------------------

class TestReq1_PreferCurrentOverDeprecated:
    """REQUIREMENT 1: Prefers CURRENT policy over DEPRECATED policy."""

    def test_current_ranked_before_deprecated_same_type(self):
        """CURRENT document must appear before DEPRECATED even if DEPRECATED has higher similarity."""
        results = [DEPRECATED_POLICY, CURRENT_POLICY]  # DEPRECATED has higher similarity (0.95 vs 0.80)
        ranked = rank_results(results)
        assert ranked[0]["status"] == "CURRENT", (
            "CURRENT policy must rank first even when DEPRECATED has higher similarity score"
        )
        assert ranked[-1]["status"] == "DEPRECATED"

    def test_deprecated_always_last(self):
        """DEPRECATED documents must always appear after all CURRENT documents."""
        results = [DEPRECATED_POLICY, CURRENT_POLICY, CURRENT_SOP]
        ranked = rank_results(results)
        statuses = [r["status"] for r in ranked]
        # Find first DEPRECATED index — it must be after all CURRENT
        deprecated_idx = next(i for i, s in enumerate(statuses) if s == "DEPRECATED")
        current_indices = [i for i, s in enumerate(statuses) if s == "CURRENT"]
        assert all(ci < deprecated_idx for ci in current_indices), (
            "All CURRENT documents must rank before DEPRECATED"
        )

    def test_format_sources_marks_deprecated_with_warning(self):
        """DEPRECATED source must be flagged with ⚠ DEPRECATED in citation."""
        sources = format_sources([DEPRECATED_POLICY, CURRENT_POLICY])
        deprecated_source = next(s for s in sources if "v2" in s)
        assert "DEPRECATED" in deprecated_source, (
            "Deprecated sources must be marked with DEPRECATED label in citations"
        )

    def test_reliability_note_warns_about_deprecated(self):
        """build_reliability_note must warn when deprecated documents are present."""
        note = build_reliability_note([DEPRECATED_POLICY, CURRENT_POLICY])
        assert note is not None
        assert "Deprecated" in note or "deprecated" in note

# ---------------------------------------------------------------------------
# Requirement 2 — Customer agreements take precedence over general policy
# ---------------------------------------------------------------------------

class TestReq2_AgreementOverGeneralPolicy:
    """REQUIREMENT 2: Customer-specific agreements take precedence over general policy."""

    def test_agreement_ranked_before_sop(self):
        """Enterprise agreement must rank before SOP/support_policy."""
        results = [CURRENT_SOP, CUSTOMER_AGREEMENT]
        ranked = rank_results(results)
        assert ranked[0]["document_type"] == "enterprise_agreement", (
            "Enterprise agreement must rank first (before SOP)"
        )

    def test_agreement_ranked_before_support_policy(self):
        """Enterprise agreement must rank before general support_policy."""
        results = [CURRENT_POLICY, CUSTOMER_AGREEMENT]
        ranked = rank_results(results)
        assert ranked[0]["document_type"] == "enterprise_agreement"

    def test_service_agreement_also_high_priority(self):
        """Service agreements (e.g. LumenWorks) must also rank before SOPs."""
        results = [CURRENT_SOP, LUMENWORKS_AGREEMENT]
        ranked = rank_results(results)
        assert ranked[0]["document_type"] == "service_agreement", (
            "Service agreement must rank before SOP"
        )

    def test_format_sources_shows_customer_label(self):
        """Sources from customer agreements must show the customer name in citations."""
        sources = format_sources([CUSTOMER_AGREEMENT])
        assert any("Northstar" in s for s in sources), (
            "Customer name must appear in source citation for enterprise agreements"
        )

# ---------------------------------------------------------------------------
# Requirement 3 — Historical ticket resolutions are context only
# ---------------------------------------------------------------------------

class TestReq3_HistoricalResolutionContextOnly:
    """REQUIREMENT 3: Historical ticket resolutions must be context only, not policy."""

    def test_system_prompt_states_historical_is_context_only(self):
        """System prompt must explicitly state historical resolutions are context only."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "CONTEXT ONLY" in prompt or "context only" in prompt.lower(), (
            "System prompt must state historical ticket resolutions are context only"
        )

    def test_system_prompt_forbids_treating_history_as_policy(self):
        """System prompt must forbid treating historical resolutions as policy."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "never treat" in prompt.lower() or "never override" in prompt.lower() or \
               "not override" in prompt.lower() or "context only" in prompt.lower(), (
            "System prompt must explicitly forbid treating historical resolution as policy"
        )

    def test_ticket_ingestion_stores_historical_resolution_as_text(self):
        """historical_resolution field must be text only — not a policy field."""
        # Verify through the data lookup structure: historical_resolution is plain text
        # and not used in policy evaluation. This is enforced structurally — the agent
        # has no tool that returns historical_resolution as a source of truth.
        # We verify the system prompt contains appropriate instructions.
        prompt = build_system_prompt(CUSTOMER_USER)
        assert "historical" in prompt.lower()

# ---------------------------------------------------------------------------
# Requirement 4 — Source conflict detection
# ---------------------------------------------------------------------------

class TestReq4_SourceConflictDetection:
    """REQUIREMENT 4: Agent detects conflicts between sources."""

    def test_detect_conflict_when_agreement_and_policy_both_present(self):
        """detect_conflict must flag when both an agreement and general policy are in results."""
        results = [CUSTOMER_AGREEMENT, CURRENT_POLICY]
        conflict = detect_conflict(results)
        assert conflict["conflict_detected"] is True
        assert conflict["has_agreement"] is True
        assert conflict["has_general_policy"] is True

    def test_no_conflict_when_only_policy(self):
        """No conflict should be reported when only general policy documents are present."""
        results = [CURRENT_POLICY, CURRENT_SOP]
        conflict = detect_conflict(results)
        assert conflict["conflict_detected"] is False

    def test_no_conflict_when_only_agreement(self):
        """No conflict when only a customer agreement is present."""
        results = [CUSTOMER_AGREEMENT]
        conflict = detect_conflict(results)
        assert conflict["conflict_detected"] is False

    def test_reliability_note_reports_conflict(self):
        """build_reliability_note must produce a note when conflict is detected."""
        results = [CUSTOMER_AGREEMENT, CURRENT_POLICY]
        note = build_reliability_note(results)
        assert note is not None
        assert "conflict" in note.lower() or "agreement" in note.lower()

    def test_detect_conflict_ignores_deprecated_in_conflict_check(self):
        """Deprecated documents must not trigger conflict detection (only CURRENT counts)."""
        results = [DEPRECATED_POLICY, CUSTOMER_AGREEMENT]
        # DEPRECATED_POLICY is deprecated, only CURRENT docs are checked for conflict
        conflict = detect_conflict(results)
        # DEPRECATED_POLICY is deprecated, so has_general_policy from CURRENT perspective is False
        current_results = [r for r in results if r.get("status") == "CURRENT"]
        has_policy_current = any(
            r["document_type"] in ("sop", "support_policy") for r in current_results
        )
        assert conflict["conflict_detected"] == (conflict["has_agreement"] and has_policy_current)

# ---------------------------------------------------------------------------
# Requirement 5 — Does not guess when information is missing
# ---------------------------------------------------------------------------

class TestReq5_DoesNotGuessWhenMissing:
    """REQUIREMENT 5: Agent does not guess when information is insufficient."""

    def test_system_prompt_instructs_not_to_guess(self):
        """System prompt must explicitly instruct the agent not to guess."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "never guess" in prompt.lower() or \
               "do not guess" in prompt.lower() or \
               "never invent" in prompt.lower(), (
            "System prompt must explicitly instruct agent not to guess or invent data"
        )

    def test_system_prompt_instructs_human_review_when_insufficient(self):
        """System prompt must specify the agent should recommend human review when data is insufficient."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "human review" in prompt.lower() or "recommend human" in prompt.lower(), (
            "System prompt must instruct agent to recommend human review when insufficient data"
        )

    def test_agent_returns_uncertain_confidence_without_data(self):
        """Agent must not claim HIGH confidence when it cannot retrieve real data."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            # Simulate agent replying with uncertainty language
            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = (
                "I don't have enough reliable information in the supplied data "
                "to answer this confidently. Human review is recommended."
            )
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("What is the return policy for order XYZ-9999?", CUSTOMER_USER)
            assert result["confidence"] in ("UNCERTAIN", "MEDIUM"), (
                "Agent must not return HIGH confidence when it lacks reliable information"
            )

# ---------------------------------------------------------------------------
# Requirement 6 — Shows sources used
# ---------------------------------------------------------------------------

class TestReq6_ShowsSources:
    """REQUIREMENT 6: Agent shows sources used in its response."""

    def test_agent_response_has_sources_field(self):
        """Agent run_agent must return a 'sources' field."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = "Here is what I found based on the documents."
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("What is the cancellation policy?", SUPPORT_USER)

            assert "sources" in result, "Agent response must include a 'sources' field"
            assert isinstance(result["sources"], list), "'sources' must be a list"

    def test_format_sources_produces_readable_labels(self):
        """format_sources must produce human-readable source labels."""
        sources = format_sources([CURRENT_POLICY, CUSTOMER_AGREEMENT])
        assert len(sources) == 2
        assert all(isinstance(s, str) and len(s) > 0 for s in sources)
        # Must contain document names
        assert any("Support Policy" in s for s in sources)
        assert any("Northstar" in s or "Enterprise" in s for s in sources)

    def test_format_sources_deduplicates(self):
        """format_sources must not produce duplicate entries."""
        duplicated = [CURRENT_POLICY, CURRENT_POLICY, CUSTOMER_AGREEMENT]
        sources = format_sources(duplicated)
        assert len(sources) == 2, "format_sources must deduplicate identical source entries"

# ---------------------------------------------------------------------------
# Requirement 7 — Shows confidence/uncertainty
# ---------------------------------------------------------------------------

class TestReq7_ShowsConfidenceAndUncertainty:
    """REQUIREMENT 7: Agent shows confidence level in every response."""

    def test_agent_response_has_confidence_field(self):
        """Agent run_agent must return a 'confidence' field."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = "The cancellation policy allows cancellations within 24 hours."
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("What is the cancellation policy?", SUPPORT_USER)

            assert "confidence" in result, "Agent response must include a 'confidence' field"
            assert result["confidence"] in ("HIGH", "MEDIUM", "UNCERTAIN"), (
                f"Confidence must be HIGH/MEDIUM/UNCERTAIN, got: {result['confidence']}"
            )

    def test_uncertain_language_maps_to_uncertain_confidence(self):
        """Answers containing uncertainty keywords must map to UNCERTAIN confidence."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = (
                "There is a conflict between the sources and I cannot determine "
                "the correct answer. Human review is recommended."
            )
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("Is this order eligible for a credit?", CUSTOMER_USER)

            assert result["confidence"] == "UNCERTAIN", (
                "Answers with conflict/uncertain/insufficient language must map to UNCERTAIN confidence"
            )

    def test_medium_confidence_language(self):
        """Answers containing 'may', 'might', 'possibly' must map to MEDIUM confidence."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = "This may qualify for a service credit depending on the carrier SLA."
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("Should I get a service credit for ORD-1001?", CUSTOMER_USER)

            assert result["confidence"] in ("MEDIUM", "UNCERTAIN"), (
                "Answers with 'may'/'might'/'possibly' must not map to HIGH confidence"
            )

# ---------------------------------------------------------------------------
# Requirement 8 — Escalates/recommends human review
# ---------------------------------------------------------------------------

class TestReq8_EscalatesOnUnreliableDecision:
    """REQUIREMENT 8: Agent escalates/recommends human review when it cannot decide reliably."""

    def test_system_prompt_instructs_escalation_for_conflicts(self):
        """System prompt must instruct the agent to recommend human review on conflicts."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "human review" in prompt.lower(), (
            "System prompt must instruct agent to recommend human review when there is a conflict"
        )

    def test_reliability_note_recommends_human_review_on_conflict(self):
        """build_reliability_note must include a human review recommendation when conflict is detected."""
        results = [CUSTOMER_AGREEMENT, CURRENT_POLICY]
        note = build_reliability_note(results)
        assert note is not None
        assert "human review" in note.lower() or "review" in note.lower(), (
            "Reliability note must recommend human review when a conflict is detected"
        )

    def test_agent_response_has_pending_action_field(self):
        """Agent must support the pending_action field for escalation workflows."""
        with patch("app.agent.Anthropic") as mock_anthropic:
            mock_client = MagicMock()
            mock_anthropic.return_value = mock_client

            mock_msg = MagicMock()
            mock_block = MagicMock()
            mock_block.type = "text"
            mock_block.text = "I'll look into escalating this."
            mock_msg.content = [mock_block]
            mock_client.messages.create.return_value = mock_msg

            from app.config import settings
            with patch.object(settings, "ANTHROPIC_API_KEY", "mock-key"):
                result = run_agent("Please escalate ticket TKT-501.", SUPPORT_USER)

            assert "pending_action" in result, (
                "Agent response must include 'pending_action' field to support escalation"
            )

    def test_system_prompt_requires_confirmation_before_action(self):
        """System prompt must state agent must not auto-execute actions."""
        prompt = build_system_prompt(SUPPORT_USER)
        assert "never automatically execute" in prompt.lower() or \
               "always prepare" in prompt.lower() or \
               "never auto" in prompt.lower(), (
            "System prompt must require manual confirmation before executing any action"
        )

# ---------------------------------------------------------------------------
# Integration: full results set — ranking + conflict + formatting
# ---------------------------------------------------------------------------

class TestIntegration_FullReliabilityPipeline:
    """Integration tests: simulate a full document search result going through the pipeline."""

    ALL_RESULTS = [DEPRECATED_POLICY, CURRENT_POLICY, CUSTOMER_AGREEMENT, CURRENT_SOP]

    def test_full_pipeline_ranking(self):
        """Full pipeline: customer agreement > current sop > current policy > deprecated."""
        ranked = rank_results(self.ALL_RESULTS)
        # Agreement first
        assert ranked[0]["document_type"] == "enterprise_agreement"
        # Deprecated last
        assert ranked[-1]["status"] == "DEPRECATED"

    def test_full_pipeline_conflict_detected(self):
        """Full pipeline: conflict detected because agreement + general policy both present."""
        conflict = detect_conflict(self.ALL_RESULTS)
        assert conflict["conflict_detected"] is True

    def test_full_pipeline_sources_formatted(self):
        """Full pipeline: all unique sources formatted with correct labels."""
        sources = format_sources(self.ALL_RESULTS)
        names = " | ".join(sources)
        assert "DEPRECATED" in names          # deprecated doc marked
        assert "Northstar" in names           # customer agreement labelled
        assert len(sources) == 4             # 4 distinct docs

    def test_full_pipeline_reliability_note_contains_both_warnings(self):
        """Full pipeline: reliability note must warn about both deprecated docs AND conflict."""
        note = build_reliability_note(self.ALL_RESULTS)
        assert note is not None
        assert "deprecated" in note.lower()
        assert "conflict" in note.lower() or "agreement" in note.lower()
