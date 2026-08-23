"""
Tool 2: Structured Data Lookup
Provides access-controlled wrappers around Supabase queries.
The LLM calls these functions — never raw SQL.
"""
import logging
from typing import Optional
from app.database.queries import (
    db_get_account,
    db_get_order,
    db_get_ticket,
    db_get_orders_for_account,
    db_get_tickets_for_account,
    db_list_accounts,
    db_get_all_tickets,
    db_get_all_orders,
)
from app.security.access_control import (
    UserContext,
    AccessDeniedError,
    require_account_access,
    get_effective_account_id,
)

log = logging.getLogger("data_lookup")


def _access_denied_response(message: str) -> dict:
    return {"error": "ACCESS_DENIED", "message": message}


def _not_found_response(resource: str, resource_id: str) -> dict:
    return {"error": "NOT_FOUND", "message": f"{resource} '{resource_id}' not found."}


# ---------------------------------------------------------------------------
# Account lookup
# ---------------------------------------------------------------------------

def get_account(account_id: str, user: UserContext) -> dict:
    """
    Retrieve an account by account_id.
    Customers can only retrieve their own account.
    """
    try:
        require_account_access(user, account_id)
    except AccessDeniedError as e:
        log.warning("get_account DENIED: user=%s account=%s", user.user_id, account_id)
        return _access_denied_response(str(e))

    result = db_get_account(account_id)
    if result is None:
        return _not_found_response("Account", account_id)

    log.info("get_account OK: user=%s account=%s", user.user_id, account_id)
    return result


# ---------------------------------------------------------------------------
# Order lookup
# ---------------------------------------------------------------------------

def get_order(order_id: str, user: UserContext, account_id: Optional[str] = None) -> dict:
    """
    Retrieve an order by order_id.
    Customers are restricted to their own account's orders.
    If order belongs to another account, returns ACCESS_DENIED.
    """
    # For customer: always use their own account_id
    effective_account = get_effective_account_id(user, account_id)

    if user.is_customer:
        # Query restricted to customer's account
        result = db_get_order(order_id, account_id=effective_account)
    else:
        # Internal support: fetch without account filter, then optionally validate
        result = db_get_order(order_id, account_id=account_id)

    if result is None:
        if user.is_customer:
            # Don't reveal the order exists at all — return access denied
            log.warning(
                "get_order DENIED (not in account): user=%s order=%s account=%s",
                user.user_id, order_id, effective_account,
            )
            return _access_denied_response(
                f"You are not authorised to access order '{order_id}'."
            )
        return _not_found_response("Order", order_id)

    log.info("get_order OK: user=%s order=%s", user.user_id, order_id)
    return result


def get_orders_for_account(account_id: str, user: UserContext) -> dict:
    """
    List all orders for an account.
    Customers can only list their own account's orders.
    """
    try:
        require_account_access(user, account_id)
    except AccessDeniedError as e:
        log.warning("get_orders_for_account DENIED: user=%s", user.user_id)
        return _access_denied_response(str(e))

    orders = db_get_orders_for_account(account_id)
    return {"account_id": account_id, "orders": orders, "count": len(orders)}


# ---------------------------------------------------------------------------
# Ticket lookup
# ---------------------------------------------------------------------------

def get_ticket(ticket_id: str, user: UserContext, account_id: Optional[str] = None) -> dict:
    """
    Retrieve a ticket by ticket_id.
    Customers are restricted to their own account's tickets.
    """
    effective_account = get_effective_account_id(user, account_id)

    if user.is_customer:
        result = db_get_ticket(ticket_id, account_id=effective_account)
    else:
        result = db_get_ticket(ticket_id, account_id=account_id)

    if result is None:
        if user.is_customer:
            log.warning(
                "get_ticket DENIED (not in account): user=%s ticket=%s",
                user.user_id, ticket_id,
            )
            return _access_denied_response(
                f"You are not authorised to access ticket '{ticket_id}'."
            )
        return _not_found_response("Ticket", ticket_id)

    log.info("get_ticket OK: user=%s ticket=%s", user.user_id, ticket_id)
    return result


def get_tickets_for_account(account_id: str, user: UserContext) -> dict:
    """
    List all tickets for an account.
    Customers can only list their own account's tickets.
    """
    try:
        require_account_access(user, account_id)
    except AccessDeniedError as e:
        log.warning("get_tickets_for_account DENIED: user=%s", user.user_id)
        return _access_denied_response(str(e))

    tickets = db_get_tickets_for_account(account_id)
    return {"account_id": account_id, "tickets": tickets, "count": len(tickets)}


# ---------------------------------------------------------------------------
# Internal-only list tools
# ---------------------------------------------------------------------------

def list_all_accounts(user: UserContext) -> dict:
    if user.is_customer:
        return _access_denied_response("Customers cannot list all accounts.")
    accounts = db_list_accounts()
    return {"accounts": accounts, "count": len(accounts)}


def list_all_orders(user: UserContext) -> dict:
    if user.is_customer:
        return _access_denied_response("Customers cannot list all orders.")
    orders = db_get_all_orders()
    return {"orders": orders, "count": len(orders)}


def list_all_tickets(user: UserContext) -> dict:
    if user.is_customer:
        return _access_denied_response("Customers cannot list all tickets.")
    tickets = db_get_all_tickets()
    return {"tickets": tickets, "count": len(tickets)}
