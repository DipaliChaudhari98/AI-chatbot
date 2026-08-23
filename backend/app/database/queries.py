"""
Controlled Supabase query functions.
The LLM NEVER executes arbitrary SQL.
All queries are Python functions with typed parameters.
"""
from typing import Optional
from app.database.supabase import get_supabase_client


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

def db_get_account(account_id: str) -> Optional[dict]:
    """Fetch a single account by its account_id."""
    client = get_supabase_client()
    result = (
        client.table("accounts")
        .select("*")
        .eq("account_id", account_id)
        .limit(1)
        .execute()
    )
    data = result.data
    return data[0] if data else None


def db_list_accounts() -> list[dict]:
    """Fetch all accounts (internal use only)."""
    client = get_supabase_client()
    result = client.table("accounts").select("*").execute()
    return result.data or []


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------

def db_get_order(order_id: str, account_id: Optional[str] = None) -> Optional[dict]:
    """
    Fetch a single order by order_id.
    If account_id is provided, the query is restricted to that account
    (used for customer role enforcement).
    """
    client = get_supabase_client()
    query = client.table("orders").select("*").eq("order_id", order_id)
    if account_id:
        query = query.eq("account_id", account_id)
    result = query.limit(1).execute()
    data = result.data
    return data[0] if data else None


def db_get_orders_for_account(account_id: str) -> list[dict]:
    """Fetch all orders belonging to a specific account."""
    client = get_supabase_client()
    result = (
        client.table("orders")
        .select("*")
        .eq("account_id", account_id)
        .execute()
    )
    return result.data or []


# ---------------------------------------------------------------------------
# Tickets
# ---------------------------------------------------------------------------

def db_get_ticket(ticket_id: str, account_id: Optional[str] = None) -> Optional[dict]:
    """
    Fetch a single ticket by ticket_id.
    If account_id is provided, restrict to that account.
    """
    client = get_supabase_client()
    query = client.table("tickets").select("*").eq("ticket_id", ticket_id)
    if account_id:
        query = query.eq("account_id", account_id)
    result = query.limit(1).execute()
    data = result.data
    return data[0] if data else None


def db_get_tickets_for_account(account_id: str) -> list[dict]:
    """Fetch all tickets belonging to a specific account."""
    client = get_supabase_client()
    result = (
        client.table("tickets")
        .select("*")
        .eq("account_id", account_id)
        .execute()
    )
    return result.data or []


def db_get_all_tickets() -> list[dict]:
    """Fetch all tickets (internal support only)."""
    client = get_supabase_client()
    result = client.table("tickets").select("*").execute()
    return result.data or []


def db_get_all_orders() -> list[dict]:
    """Fetch all orders (internal support only)."""
    client = get_supabase_client()
    result = client.table("orders").select("*").execute()
    return result.data or []


# ---------------------------------------------------------------------------
# Escalations / Actions
# ---------------------------------------------------------------------------

def db_create_escalation(
    ticket_id: str,
    account_id: str,
    reason: str,
    created_by: str,
) -> dict:
    """
    Insert a new escalation record into the escalations table.
    Returns the created record.
    """
    client = get_supabase_client()
    payload = {
        "ticket_id": ticket_id,
        "account_id": account_id,
        "reason": reason,
        "created_by": created_by,
        "status": "open",
    }
    result = client.table("escalations").insert(payload).execute()
    data = result.data
    return data[0] if data else payload


def db_update_ticket_status(ticket_id: str, status: str, updated_by: str) -> Optional[dict]:
    """Update the status of a ticket."""
    client = get_supabase_client()
    result = (
        client.table("tickets")
        .update({"status": status, "updated_by": updated_by})
        .eq("ticket_id", ticket_id)
        .execute()
    )
    data = result.data
    return data[0] if data else None
