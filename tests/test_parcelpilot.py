"""
Automated tests for ParcelPilot AI backend.
Tests access control, data lookup, document search, action confirmation,
issue detection, and API endpoints.

Uses mocking so tests pass without live Supabase/OpenAI connections.
"""
import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from app.main import app
from app.security.access_control import UserContext, AccessDeniedError, require_account_access, get_effective_account_id
from app.tools.data_lookup import get_account, get_order, get_ticket, get_orders_for_account
from app.tools.actions import prepare_escalation, execute_confirmed_action, cancel_action
from app.services.reliability import rank_results, detect_conflict, format_sources

client = TestClient(app)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

CUSTOMER_USER = UserContext(user_id="customer-001", role="customer", account_id="ACCT-001")
OTHER_CUSTOMER = UserContext(user_id="customer-002", role="customer", account_id="ACCT-002")
SUPPORT_USER = UserContext(user_id="support-001", role="internal_support", account_id=None)

MOCK_ACCOUNT = {
    "account_id": "ACCT-001",
    "company_name": "Northstar Logistics",
    "tier": "enterprise",
    "status": "active",
}

MOCK_ORDER = {
    "order_id": "ORD-1001",
    "account_id": "ACCT-001",
    "status": "in_transit",
    "carrier": "FastShip",
    "delay_minutes": 180,
    "delay_reason": "carrier fault",
}

MOCK_ORDER_ACCT2 = {
    "order_id": "ORD-2001",
    "account_id": "ACCT-002",
    "status": "delivered",
}

MOCK_TICKET = {
    "ticket_id": "TKT-501",
    "account_id": "ACCT-001",
    "subject": "Delayed pickup",
    "status": "open",
    "priority": "high",
}


# ---------------------------------------------------------------------------
# 1. Health endpoint
# ---------------------------------------------------------------------------

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# 2. Access Control
# ---------------------------------------------------------------------------

def test_require_account_access_same_account():
    # Should not raise
    require_account_access(CUSTOMER_USER, "ACCT-001")


def test_require_account_access_different_account():
    with pytest.raises(AccessDeniedError):
        require_account_access(CUSTOMER_USER, "ACCT-002")


def test_require_account_access_internal_support():
    # Internal support should always pass
    require_account_access(SUPPORT_USER, "ACCT-001")
    require_account_access(SUPPORT_USER, "ACCT-002")
    require_account_access(SUPPORT_USER, "ACCT-999")


def test_get_effective_account_id_customer():
    # Customer always gets their own account_id regardless of request
    effective = get_effective_account_id(CUSTOMER_USER, "ACCT-002")
    assert effective == "ACCT-001"


def test_get_effective_account_id_support():
    # Support gets whatever was requested
    effective = get_effective_account_id(SUPPORT_USER, "ACCT-002")
    assert effective == "ACCT-002"


# ---------------------------------------------------------------------------
# 3. Account Lookup
# ---------------------------------------------------------------------------

@patch("app.tools.data_lookup.db_get_account", return_value=MOCK_ACCOUNT)
def test_get_account_own_account(mock_db):
    result = get_account("ACCT-001", CUSTOMER_USER)
    assert result["account_id"] == "ACCT-001"
    assert result["company_name"] == "Northstar Logistics"


@patch("app.tools.data_lookup.db_get_account", return_value=None)
def test_get_account_access_denied_different_account(mock_db):
    result = get_account("ACCT-002", CUSTOMER_USER)
    assert result["error"] == "ACCESS_DENIED"


@patch("app.tools.data_lookup.db_get_account", return_value=None)
def test_get_account_not_found(mock_db):
    result = get_account("ACCT-999", SUPPORT_USER)
    assert result["error"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# 4. Order Lookup
# ---------------------------------------------------------------------------

@patch("app.tools.data_lookup.db_get_order", return_value=MOCK_ORDER)
def test_get_order_own_account(mock_db):
    result = get_order("ORD-1001", CUSTOMER_USER)
    assert result["order_id"] == "ORD-1001"


@patch("app.tools.data_lookup.db_get_order", return_value=None)
def test_get_order_another_account_denied(mock_db):
    """Customer ACCT-001 trying to access ORD-2001 (ACCT-002) — must be denied."""
    result = get_order("ORD-2001", CUSTOMER_USER)
    assert result["error"] == "ACCESS_DENIED"


@patch("app.tools.data_lookup.db_get_order", return_value=MOCK_ORDER_ACCT2)
def test_get_order_support_can_access_any(mock_db):
    result = get_order("ORD-2001", SUPPORT_USER)
    assert result["order_id"] == "ORD-2001"


@patch("app.tools.data_lookup.db_get_order", return_value=None)
def test_get_order_not_found_support(mock_db):
    result = get_order("ORD-9999", SUPPORT_USER)
    assert result["error"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# 5. Ticket Lookup
# ---------------------------------------------------------------------------

@patch("app.tools.data_lookup.db_get_ticket", return_value=MOCK_TICKET)
def test_get_ticket_own_account(mock_db):
    result = get_ticket("TKT-501", CUSTOMER_USER)
    assert result["ticket_id"] == "TKT-501"


@patch("app.tools.data_lookup.db_get_ticket", return_value=None)
def test_get_ticket_another_account_denied(mock_db):
    result = get_ticket("TKT-601", CUSTOMER_USER)
    assert result["error"] == "ACCESS_DENIED"


# ---------------------------------------------------------------------------
# 6. Action: Prepare Escalation
# ---------------------------------------------------------------------------

@patch("app.tools.actions.db_get_ticket", return_value=MOCK_TICKET)
def test_prepare_escalation_returns_pending(mock_db):
    result = prepare_escalation("TKT-501", "SLA about to be breached", CUSTOMER_USER)
    assert result["status"] == "pending_confirmation"
    assert result["action_type"] == "create_escalation"
    assert result["ticket_id"] == "TKT-501"
    assert "Do you want me to create this escalation" in result["confirmation_message"]


@patch("app.tools.actions.db_get_ticket", return_value=None)
def test_prepare_escalation_access_denied(mock_db):
    result = prepare_escalation("TKT-999", "reason", CUSTOMER_USER)
    assert result["error"] == "ACCESS_DENIED"


# ---------------------------------------------------------------------------
# 7. Action: Execute Confirmed
# ---------------------------------------------------------------------------

@patch("app.tools.actions.db_create_escalation", return_value={"id": "esc-001"})
def test_execute_confirmed_escalation(mock_db):
    pending = {
        "action_type": "create_escalation",
        "ticket_id": "TKT-501",
        "account_id": "ACCT-001",
        "reason": "SLA breach risk",
        "created_by": "customer-001",
    }
    result = execute_confirmed_action(pending, CUSTOMER_USER)
    assert result["status"] == "executed"
    assert result["action_type"] == "create_escalation"


def test_cancel_action():
    pending = {
        "pending_action_id": "test-001",
        "action_type": "create_escalation",
        "ticket_id": "TKT-501",
    }
    result = cancel_action(pending, CUSTOMER_USER)
    assert result["status"] == "cancelled"
    assert "No changes were made" in result["message"]


# ---------------------------------------------------------------------------
# 8. Source Reliability
# ---------------------------------------------------------------------------

MOCK_RESULTS = [
    {
        "document_name": "Support Policy v2",
        "document_type": "support_policy",
        "status": "DEPRECATED",
        "similarity": 0.9,
        "customer": None,
    },
    {
        "document_name": "Support Policy v3",
        "document_type": "support_policy",
        "status": "CURRENT",
        "similarity": 0.85,
        "customer": None,
    },
    {
        "document_name": "Northstar Enterprise Agreement",
        "document_type": "enterprise_agreement",
        "status": "CURRENT",
        "similarity": 0.8,
        "customer": "Northstar Logistics",
    },
]


def test_rank_results_current_before_deprecated():
    ranked = rank_results(MOCK_RESULTS)
    # First result should be CURRENT
    assert ranked[0]["status"] == "CURRENT"
    # DEPRECATED last
    assert ranked[-1]["status"] == "DEPRECATED"


def test_rank_results_agreement_before_policy():
    ranked = rank_results(MOCK_RESULTS)
    # Agreement should come before general support_policy
    agreement_idx = next(i for i, r in enumerate(ranked) if r["document_type"] == "enterprise_agreement")
    policy_idx = next(i for i, r in enumerate(ranked) if r["document_type"] == "support_policy" and r["status"] == "CURRENT")
    assert agreement_idx < policy_idx


def test_detect_conflict_agreement_and_policy():
    conflict = detect_conflict(MOCK_RESULTS)
    assert conflict["conflict_detected"] is True
    assert conflict["has_agreement"] is True
    assert conflict["has_general_policy"] is True


def test_detect_conflict_no_conflict():
    only_policy = [r for r in MOCK_RESULTS if r["document_type"] == "support_policy"]
    conflict = detect_conflict(only_policy)
    assert conflict["conflict_detected"] is False


def test_format_sources_marks_deprecated():
    sources = format_sources(MOCK_RESULTS)
    deprecated_sources = [s for s in sources if "DEPRECATED" in s]
    assert len(deprecated_sources) >= 1


# ---------------------------------------------------------------------------
# 9. Issues Dashboard — access control
# ---------------------------------------------------------------------------

def test_issues_endpoint_customer_denied():
    response = client.get(
        "/issues",
        headers={"x-user-id": "customer-001", "x-user-role": "customer", "x-account-id": "ACCT-001"},
    )
    assert response.status_code == 403


@patch("app.main.detect_issues", return_value={"total_issues": 0, "issues": []})
def test_issues_endpoint_support_allowed(mock_issues):
    response = client.get(
        "/issues",
        headers={"x-user-id": "support-001", "x-user-role": "internal_support"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "issues" in data


# ---------------------------------------------------------------------------
# 10. API endpoint: /actions/confirm
# ---------------------------------------------------------------------------

def test_confirm_action_endpoint_invalid_payload():
    response = client.post(
        "/actions/confirm",
        json={"pending_action": {}, "confirmed": True},
        headers={"x-user-id": "support-001", "x-user-role": "internal_support"},
    )
    assert response.status_code == 400


@patch("app.main.execute_confirmed_action", return_value={"status": "executed"})
def test_confirm_action_endpoint_valid(mock_exec):
    response = client.post(
        "/actions/confirm",
        json={
            "pending_action": {
                "action_type": "create_escalation",
                "ticket_id": "TKT-501",
                "account_id": "ACCT-001",
                "reason": "urgent",
                "created_by": "support-001",
            },
            "confirmed": True,
        },
        headers={"x-user-id": "support-001", "x-user-role": "internal_support"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "executed"


@patch("app.main.cancel_action", return_value={"status": "cancelled", "message": "No changes were made."})
def test_cancel_action_endpoint(mock_cancel):
    response = client.post(
        "/actions/confirm",
        json={
            "pending_action": {
                "action_type": "create_escalation",
                "ticket_id": "TKT-501",
                "account_id": "ACCT-001",
                "reason": "test",
                "created_by": "support-001",
            },
            "confirmed": False,
        },
        headers={"x-user-id": "support-001", "x-user-role": "internal_support"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
