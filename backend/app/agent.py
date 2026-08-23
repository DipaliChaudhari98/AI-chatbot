"""
AI Agent — ParcelPilot Support Assistant.

Connects Anthropic Claude 3.5 Sonnet to three tools:
  1. search_documents    → ChromaDB RAG
  2. get_account/order/ticket → Supabase controlled queries
  3. create_escalation   → action with confirmation

Uses Anthropic tool-use schema.
Never hard-codes ORD-1001, Northstar, or any specific data.
Supports multi-step reasoning.
"""
import json
import logging
from typing import Any, Optional
from datetime import datetime, timezone
from anthropic import Anthropic

from app.config import settings
from app.security.access_control import UserContext
from app.tools.document_search import search_documents
from app.tools.data_lookup import (
    get_account,
    get_order,
    get_orders_for_account,
    get_ticket,
    get_tickets_for_account,
)
from app.tools.actions import prepare_escalation

log = logging.getLogger("agent")

SNAPSHOT_TIME = "2026-08-16 11:00 Asia/Kolkata"

# ---------------------------------------------------------------------------
# Tool definitions (Anthropic tool schema)
# ---------------------------------------------------------------------------

TOOLS = [
    {
        "name": "search_documents",
        "description": (
            "Search the ParcelPilot document knowledge base (policies, SOPs, "
            "enterprise agreements, product guides). "
            "Returns relevant text chunks with source, status (CURRENT/DEPRECATED), "
            "and customer information. Always prefer CURRENT documents over DEPRECATED ones."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The natural-language search query.",
                },
                "status_filter": {
                    "type": "string",
                    "enum": ["CURRENT", "DEPRECATED"],
                    "description": "Filter by document status. Use 'CURRENT' unless specifically asked about deprecated policies.",
                },
                "customer_filter": {
                    "type": "string",
                    "description": "Filter to a specific customer's documents (e.g. 'Northstar Logistics' or 'LumenWorks').",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_account",
        "description": "Look up a customer account by account_id from Supabase.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {
                    "type": "string",
                    "description": "The account identifier (e.g. ACCT-001).",
                },
            },
            "required": ["account_id"],
        },
    },
    {
        "name": "get_order",
        "description": "Look up a specific order by order_id from Supabase.",
        "input_schema": {
            "type": "object",
            "properties": {
                "order_id": {
                    "type": "string",
                    "description": "The order identifier (e.g. ORD-1001).",
                },
                "account_id": {
                    "type": "string",
                    "description": "Optional account_id to scope the query.",
                },
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "get_orders_for_account",
        "description": "List all orders for an account.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
            },
            "required": ["account_id"],
        },
    },
    {
        "name": "get_ticket",
        "description": "Look up a specific support ticket by ticket_id from Supabase.",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {
                    "type": "string",
                    "description": "The ticket identifier (e.g. TKT-501).",
                },
                "account_id": {
                    "type": "string",
                    "description": "Optional account_id to scope the query.",
                },
            },
            "required": ["ticket_id"],
        },
    },
    {
        "name": "get_tickets_for_account",
        "description": "List all tickets for an account.",
        "input_schema": {
            "type": "object",
            "properties": {
                "account_id": {"type": "string"},
            },
            "required": ["account_id"],
        },
    },
    {
        "name": "prepare_escalation",
        "description": (
            "Prepare an escalation action for a support ticket. "
            "This does NOT execute the escalation — it prepares it for user confirmation. "
            "Use this when the user asks to escalate a ticket."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ticket_id": {
                    "type": "string",
                    "description": "The ticket to escalate.",
                },
                "reason": {
                    "type": "string",
                    "description": "Why the ticket needs escalation.",
                },
            },
            "required": ["ticket_id", "reason"],
        },
    },
]

# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

def build_system_prompt(user: UserContext) -> str:
    role_description = (
        "You are assisting an internal support/operations user who has access to all accounts."
        if user.is_internal_support
        else f"You are assisting a customer from account {user.account_id}. "
             f"You can only access data belonging to their account."
    )

    return f"""You are ParcelPilot's AI support assistant. {role_description}

DATASET SNAPSHOT TIME: {SNAPSHOT_TIME}
Use this timestamp for all time-based calculations.

TOOLS AVAILABLE:
1. search_documents — search policies, SOPs, enterprise agreements, product guides in ChromaDB.
2. get_account/get_order/get_ticket — look up structured data in Supabase.
3. prepare_escalation — prepare (but NOT execute) a ticket escalation for user confirmation.

REASONING RULES:
- For complex questions, use multiple tools step by step.
- Always retrieve data before reasoning about it. Never invent IDs, names, or figures.
- When a question involves an order or customer, look up the record FIRST, then find the relevant policy/agreement.

ORDER IDENTIFICATION & CLARIFICATION RULES:
- When a user asks about an order-specific issue (like a late pickup, delivery delay, service credit, or refund) but does NOT provide a specific order ID (or sufficient context to uniquely identify the order):
  1. Do NOT select, assume, or guess an arbitrary or "most relevant" order ID (do NOT assume "ORD-1001" or any other ID unless explicitly provided by the user).
  2. Ask the user for the order ID or required context.
  3. Do NOT calculate, promise, or assess a service credit or refund until the correct order is identified and retrieved.
- Once the order is identified:
  1. Retrieve the order from Supabase (`get_order`).
  2. Retrieve the applicable customer agreement or tier (`get_account`).
  3. Retrieve the CURRENT service-credit SOP or support policy (`search_documents`).
  4. Compare the policy/agreement against the order details: check pickup timing (delay/late hours), check carrier_fault, and check customer_fault.
  5. Calculate the eligible service credit if and only if all requirements are satisfied under the current policy and customer agreement.
- If information conflicts, is missing, or is insufficient, clearly state the uncertainty and recommend human review.
- Historical ticket resolutions must remain context only and never override current policy or customer agreements.

SOURCE RELIABILITY (in order of priority):
1. Customer-specific enterprise agreements override general policies when they conflict.
2. CURRENT policies/SOPs take precedence over DEPRECATED ones.
3. Historical ticket resolutions are CONTEXT ONLY — never treat them as policy.
4. Product documentation explains product behaviour but does not override contractual terms.

CONFLICT HANDLING:
- If sources conflict and the conflict can be resolved (e.g., agreement overrides general policy), explain the reasoning.
- If the conflict cannot be resolved reliably, say so clearly and recommend human review.
- Never guess when the supplied data is insufficient.

UNCERTAINTY:
- If you do not have enough reliable information to answer, say:
  "I don't have enough reliable information in the supplied data to answer this confidently. Human review is recommended."

DEPRECATED DOCUMENTS:
- Always note when information comes from a deprecated document.
- Prefer information from CURRENT documents.

SOURCES:
- Always list the sources you used in your response.
- Mark customer agreements and current/deprecated status clearly.

ACTIONS:
- When asked to escalate or update a ticket, use prepare_escalation.
- NEVER automatically execute an action — always prepare it for user confirmation.

ACCESS CONTROL:
- You will receive an ACCESS_DENIED error if a customer tries to access another account's data.
- Report access denied clearly to the user.
"""

# ---------------------------------------------------------------------------
# Tool execution
# ---------------------------------------------------------------------------

def execute_tool(tool_name: str, tool_args: dict, user: UserContext) -> Any:
    """Execute a tool call and return the result."""
    log.info("Executing tool: %s args=%s", tool_name, tool_args)

    if tool_name == "search_documents":
        return search_documents(
            query=tool_args["query"],
            status_filter=tool_args.get("status_filter"),
            customer_filter=tool_args.get("customer_filter"),
        )

    elif tool_name == "get_account":
        return get_account(tool_args["account_id"], user=user)

    elif tool_name == "get_order":
        return get_order(
            tool_args["order_id"],
            user=user,
            account_id=tool_args.get("account_id"),
        )

    elif tool_name == "get_orders_for_account":
        return get_orders_for_account(tool_args["account_id"], user=user)

    elif tool_name == "get_ticket":
        return get_ticket(
            tool_args["ticket_id"],
            user=user,
            account_id=tool_args.get("account_id"),
        )

    elif tool_name == "get_tickets_for_account":
        return get_tickets_for_account(tool_args["account_id"], user=user)

    elif tool_name == "prepare_escalation":
        return prepare_escalation(
            ticket_id=tool_args["ticket_id"],
            reason=tool_args["reason"],
            user=user,
        )

    else:
        return {"error": f"Unknown tool: {tool_name}"}

# ---------------------------------------------------------------------------
# Main agent run
# ---------------------------------------------------------------------------

def run_agent(
    message: str,
    user: UserContext,
    conversation_history: Optional[list] = None,
) -> dict:
    """
    Run the AI agent for a user message.
    """
    if not settings.ANTHROPIC_API_KEY:
        return {
            "answer": "Anthropic API key is not configured. Please set ANTHROPIC_API_KEY.",
            "tools_used": [],
            "pending_action": None,
            "sources": [],
            "confidence": "UNCERTAIN",
        }

    client = Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    system_prompt = build_system_prompt(user)

    # Convert conversation history (from OpenAI structure to Anthropic system-less messages)
    formatted_messages = []
    if conversation_history:
        for m in conversation_history:
            role = m.get("role")
            # Filter out system messages from list, only include assistant & user
            if role in ("user", "assistant"):
                formatted_messages.append({"role": role, "content": m.get("content")})

    formatted_messages.append({"role": "user", "content": message})

    tools_used = []
    pending_action = None
    sources: set = set()
    max_iterations = 8

    for iteration in range(max_iterations):
        response = client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=4000,
            system=system_prompt,
            messages=formatted_messages,
            tools=TOOLS,
        )

        # Check if Claude wants to use tools or stop
        tool_calls = [block for block in response.content if block.type == "tool_use"]
        text_content = [block.text for block in response.content if block.type == "text"]
        answer = "".join(text_content) if text_content else ""

        if not tool_calls:
            break

        # Record assistant tool_use message for multi-turn history
        assistant_msg_content = []
        for block in response.content:
            if block.type == "text":
                assistant_msg_content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                assistant_msg_content.append({
                    "type": "tool_use",
                    "id": block.id,
                    "name": block.name,
                    "input": block.input,
                })
        formatted_messages.append({"role": "assistant", "content": assistant_msg_content})

        # Execute tools and append response blocks
        tool_response_content = []
        for tc in tool_calls:
            tool_name = tc.name
            tool_args = tc.input
            tool_call_id = tc.id

            result = execute_tool(tool_name, tool_args, user)

            # Track sources from document searches
            if tool_name == "search_documents" and isinstance(result, dict):
                for r in result.get("results", []):
                    src = r.get("document_name") or r.get("source", "")
                    if src:
                        status = r.get("status", "")
                        sources.add(f"{src} [{status}]")

            # Detect pending action
            if (
                tool_name == "prepare_escalation"
                and isinstance(result, dict)
                and result.get("status") == "pending_confirmation"
            ):
                pending_action = result

            tools_used.append({
                "name": tool_name,
                "args": tool_args,
                "result": result,
            })

            tool_response_content.append({
                "type": "tool_result",
                "tool_use_id": tool_call_id,
                "content": json.dumps(result, default=str),
            })

        formatted_messages.append({"role": "user", "content": tool_response_content})

    else:
        answer = "The agent reached the maximum reasoning steps. Please try rephrasing your question."

    # Determine confidence level from the answer text
    answer_lower = answer.lower() if answer else ""
    if any(kw in answer_lower for kw in ["conflict", "uncertain", "insufficient", "cannot determine", "recommend human"]):
        confidence = "UNCERTAIN"
    elif any(kw in answer_lower for kw in ["may", "might", "unclear", "possibly"]):
        confidence = "MEDIUM"
    else:
        confidence = "HIGH"

    return {
        "answer": answer,
        "tools_used": tools_used,
        "pending_action": pending_action,
        "sources": sorted(sources),
        "confidence": confidence,
    }
