"""
Tool 3: State-Changing Actions with Confirmation.

Flow:
1. Agent PREPARES action → returns a pending_action dict (NOT yet executed).
2. API returns the pending_action to the frontend with confirmation buttons.
3. User clicks Confirm → POST /actions/confirm with the pending_action.
4. Only then is the action executed in Supabase.

Never executes automatically.
"""
import logging
import uuid
from typing import Optional
from datetime import datetime, timezone
from app.security.access_control import UserContext, AccessDeniedError, require_account_access
from app.database.queries import (
    db_get_ticket,
    db_create_escalation,
    db_update_ticket_status,
)

log = logging.getLogger("actions")


# ---------------------------------------------------------------------------
# Pending Action
# ---------------------------------------------------------------------------

def prepare_escalation(
    ticket_id: str,
    reason: str,
    user: UserContext,
) -> dict:
    """
    Prepare (but do NOT execute) an escalation action.

    Returns a pending_action dict that the frontend shows to the user
    before asking for confirmation.
    """
    # Validate ticket access
    effective_account = user.account_id if user.is_customer else None
    ticket = db_get_ticket(ticket_id, account_id=effective_account)

    if ticket is None:
        if user.is_customer:
            return {
                "error": "ACCESS_DENIED",
                "message": f"You are not authorised to escalate ticket '{ticket_id}'.",
            }
        return {
            "error": "NOT_FOUND",
            "message": f"Ticket '{ticket_id}' not found.",
        }

    pending_id = str(uuid.uuid4())
    pending_action = {
        "pending_action_id": pending_id,
        "action_type": "create_escalation",
        "ticket_id": ticket_id,
        "account_id": ticket["account_id"],
        "reason": reason,
        "created_by": user.user_id,
        "status": "pending_confirmation",
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "confirmation_message": (
            f"I have prepared an escalation for ticket **{ticket_id}**.\n\n"
            f"**Reason:** {reason}\n\n"
            f"Do you want me to create this escalation?"
        ),
    }
    log.info(
        "prepare_escalation: user=%s ticket=%s pending_id=%s",
        user.user_id, ticket_id, pending_id,
    )
    return pending_action


def prepare_ticket_update(
    ticket_id: str,
    new_status: str,
    reason: str,
    user: UserContext,
) -> dict:
    """Prepare (but do NOT execute) a ticket status update."""
    effective_account = user.account_id if user.is_customer else None
    ticket = db_get_ticket(ticket_id, account_id=effective_account)

    if ticket is None:
        if user.is_customer:
            return {
                "error": "ACCESS_DENIED",
                "message": f"You are not authorised to update ticket '{ticket_id}'.",
            }
        return {"error": "NOT_FOUND", "message": f"Ticket '{ticket_id}' not found."}

    pending_id = str(uuid.uuid4())
    return {
        "pending_action_id": pending_id,
        "action_type": "update_ticket_status",
        "ticket_id": ticket_id,
        "account_id": ticket["account_id"],
        "new_status": new_status,
        "reason": reason,
        "created_by": user.user_id,
        "status": "pending_confirmation",
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "confirmation_message": (
            f"I have prepared a status update for ticket **{ticket_id}**.\n\n"
            f"**New status:** {new_status}\n"
            f"**Reason:** {reason}\n\n"
            f"Do you want me to apply this change?"
        ),
    }


# ---------------------------------------------------------------------------
# Execute confirmed action
# ---------------------------------------------------------------------------

def execute_confirmed_action(pending_action: dict, user: UserContext) -> dict:
    """
    Execute an action that the user has explicitly confirmed.
    Only called from POST /actions/confirm.
    """
    action_type = pending_action.get("action_type")

    if action_type == "create_escalation":
        try:
            result = db_create_escalation(
                ticket_id=pending_action["ticket_id"],
                account_id=pending_action["account_id"],
                reason=pending_action["reason"],
                created_by=pending_action["created_by"],
            )
            log.info(
                "execute_confirmed_action: escalation created for ticket=%s by user=%s",
                pending_action["ticket_id"], user.user_id,
            )
            return {
                "status": "executed",
                "action_type": "create_escalation",
                "result": result,
                "message": f"Escalation created successfully for ticket {pending_action['ticket_id']}.",
            }
        except Exception as exc:
            log.error("Failed to create escalation: %s", exc)
            return {"status": "error", "message": str(exc)}

    elif action_type == "update_ticket_status":
        try:
            result = db_update_ticket_status(
                ticket_id=pending_action["ticket_id"],
                status=pending_action["new_status"],
                updated_by=pending_action["created_by"],
            )
            log.info(
                "execute_confirmed_action: ticket %s updated to %s",
                pending_action["ticket_id"], pending_action["new_status"],
            )
            return {
                "status": "executed",
                "action_type": "update_ticket_status",
                "result": result,
                "message": f"Ticket {pending_action['ticket_id']} updated to '{pending_action['new_status']}'.",
            }
        except Exception as exc:
            log.error("Failed to update ticket: %s", exc)
            return {"status": "error", "message": str(exc)}

    else:
        return {"status": "error", "message": f"Unknown action type: {action_type}"}


def cancel_action(pending_action: dict, user: UserContext) -> dict:
    """Record that the user cancelled a pending action. Nothing is executed."""
    log.info(
        "cancel_action: user=%s cancelled action_type=%s ticket=%s",
        user.user_id,
        pending_action.get("action_type"),
        pending_action.get("ticket_id"),
    )
    return {
        "status": "cancelled",
        "message": "Action cancelled. No changes were made.",
        "pending_action_id": pending_action.get("pending_action_id"),
    }
