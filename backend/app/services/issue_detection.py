"""
Proactive Issue Detection — rule-based analysis of Supabase data.
Detects SLA risks, repeated complaints, high-severity tickets,
multi-customer issues, and unusual patterns.
"""
import logging
from datetime import datetime, timezone, timedelta
from collections import defaultdict
from app.database.queries import db_get_all_tickets, db_get_all_orders

log = logging.getLogger("issue_detection")

# Dataset snapshot time — treat as "now" for time-based calculations
SNAPSHOT_TIME = datetime(2026, 8, 16, 5, 30, 0, tzinfo=timezone.utc)  # 11:00 IST = 05:30 UTC

# SLA thresholds
SLA_WARNING_HOURS = 4    # warn if SLA deadline is within 4 hours
SLA_BREACH_HOURS = 0     # breached if deadline has passed

# Repeated complaint threshold
REPEATED_COMPLAINT_COUNT = 2  # 2+ tickets from same account = repeated

HIGH_PRIORITY_VALUES = {"high", "urgent", "critical"}


def _parse_dt(val) -> datetime | None:
    """Parse a datetime string to a timezone-aware datetime."""
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(str(val))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def detect_issues() -> dict:
    """
    Run all detection rules against live Supabase data.
    Returns a structured summary for the internal dashboard.
    """
    try:
        tickets = db_get_all_tickets()
        orders = db_get_all_orders()
    except Exception as exc:
        log.error("Failed to fetch data for issue detection: %s", exc)
        return {"error": str(exc), "issues": []}

    issues = []

    # -----------------------------------------------------------------------
    # 1. SLA risks and breaches
    # -----------------------------------------------------------------------
    sla_risk_tickets = []
    sla_breached_tickets = []

    for t in tickets:
        if t.get("status") in ("closed", "resolved"):
            continue
        sla_dl = _parse_dt(t.get("sla_deadline"))
        if not sla_dl:
            continue
        time_remaining = (sla_dl - SNAPSHOT_TIME).total_seconds() / 3600

        if time_remaining < 0:
            sla_breached_tickets.append({**t, "hours_overdue": abs(time_remaining)})
        elif time_remaining <= SLA_WARNING_HOURS:
            sla_risk_tickets.append({**t, "hours_remaining": time_remaining})

    if sla_breached_tickets:
        issues.append({
            "type": "SLA_BREACH",
            "severity": "CRITICAL",
            "title": f"SLA Breached — {len(sla_breached_tickets)} ticket(s)",
            "description": f"{len(sla_breached_tickets)} open ticket(s) have exceeded their SLA deadline.",
            "affected_tickets": [t["ticket_id"] for t in sla_breached_tickets],
            "affected_accounts": list({t["account_id"] for t in sla_breached_tickets}),
            "evidence": [
                f"{t['ticket_id']}: {t.get('hours_overdue', 0):.1f}h overdue"
                for t in sla_breached_tickets
            ],
            "recommended_action": "Immediately review and escalate these tickets.",
            "count": len(sla_breached_tickets),
        })

    if sla_risk_tickets:
        issues.append({
            "type": "SLA_RISK",
            "severity": "HIGH",
            "title": f"SLA At Risk — {len(sla_risk_tickets)} ticket(s)",
            "description": f"{len(sla_risk_tickets)} open ticket(s) are approaching their SLA deadline (within {SLA_WARNING_HOURS}h).",
            "affected_tickets": [t["ticket_id"] for t in sla_risk_tickets],
            "affected_accounts": list({t["account_id"] for t in sla_risk_tickets}),
            "evidence": [
                f"{t['ticket_id']}: {t.get('hours_remaining', 0):.1f}h remaining"
                for t in sla_risk_tickets
            ],
            "recommended_action": "Prioritise and respond to these tickets immediately.",
            "count": len(sla_risk_tickets),
        })

    # -----------------------------------------------------------------------
    # 2. High-priority tickets
    # -----------------------------------------------------------------------
    high_priority = [
        t for t in tickets
        if str(t.get("priority", "")).lower() in HIGH_PRIORITY_VALUES
        and t.get("status") not in ("closed", "resolved")
    ]

    if high_priority:
        issues.append({
            "type": "HIGH_PRIORITY_TICKETS",
            "severity": "HIGH",
            "title": f"High-Priority Open Tickets — {len(high_priority)}",
            "description": f"{len(high_priority)} ticket(s) are marked high/urgent/critical and remain open.",
            "affected_tickets": [t["ticket_id"] for t in high_priority],
            "affected_accounts": list({t["account_id"] for t in high_priority}),
            "evidence": [
                f"{t['ticket_id']}: priority={t.get('priority')} subject={t.get('subject', '')[:60]}"
                for t in high_priority
            ],
            "recommended_action": "Review and assign high-priority tickets.",
            "count": len(high_priority),
        })

    # -----------------------------------------------------------------------
    # 3. Repeated complaints — same account, multiple open tickets
    # -----------------------------------------------------------------------
    account_ticket_count: defaultdict[str, list] = defaultdict(list)
    for t in tickets:
        if t.get("status") not in ("closed", "resolved"):
            account_ticket_count[t["account_id"]].append(t)

    repeated_accounts = {
        acc_id: tks
        for acc_id, tks in account_ticket_count.items()
        if len(tks) >= REPEATED_COMPLAINT_COUNT
    }

    if repeated_accounts:
        all_repeated_tickets = [t for tks in repeated_accounts.values() for t in tks]
        issues.append({
            "type": "REPEATED_COMPLAINTS",
            "severity": "MEDIUM",
            "title": f"Repeated Complaints — {len(repeated_accounts)} account(s)",
            "description": (
                f"{len(repeated_accounts)} account(s) have {REPEATED_COMPLAINT_COUNT}+ "
                "open tickets simultaneously, suggesting a recurring issue."
            ),
            "affected_tickets": [t["ticket_id"] for t in all_repeated_tickets],
            "affected_accounts": list(repeated_accounts.keys()),
            "evidence": [
                f"Account {acc}: {len(tks)} open tickets"
                for acc, tks in repeated_accounts.items()
            ],
            "recommended_action": "Proactively contact accounts with multiple open tickets.",
            "count": len(all_repeated_tickets),
        })

    # -----------------------------------------------------------------------
    # 4. Multi-customer issues — same category affecting multiple accounts
    # -----------------------------------------------------------------------
    category_accounts: defaultdict[str, set] = defaultdict(set)
    for t in tickets:
        cat = str(t.get("category", "")).strip()
        if cat and t.get("status") not in ("closed", "resolved"):
            category_accounts[cat].add(t["account_id"])

    multi_customer = {
        cat: accs
        for cat, accs in category_accounts.items()
        if len(accs) > 1 and cat
    }

    if multi_customer:
        for cat, accs in multi_customer.items():
            issues.append({
                "type": "MULTI_CUSTOMER_ISSUE",
                "severity": "MEDIUM",
                "title": f"Issue Affecting Multiple Customers — {cat}",
                "description": (
                    f"Category '{cat}' has open tickets from {len(accs)} different accounts, "
                    "suggesting a potential systemic issue."
                ),
                "affected_tickets": [
                    t["ticket_id"]
                    for t in tickets
                    if t.get("category") == cat and t.get("status") not in ("closed", "resolved")
                ],
                "affected_accounts": list(accs),
                "evidence": [f"Accounts affected: {', '.join(sorted(accs))}"],
                "recommended_action": "Investigate whether this is a systemic product or carrier issue.",
                "count": len(accs),
            })

    # -----------------------------------------------------------------------
    # 5. Delayed orders — carrier fault patterns
    # -----------------------------------------------------------------------
    delayed_by_carrier: defaultdict[str, list] = defaultdict(list)
    for o in orders:
        delay_reason = str(o.get("delay_reason", "")).lower()
        carrier = o.get("carrier") or "unknown"
        if "carrier" in delay_reason and o.get("delay_minutes", 0) and float(o.get("delay_minutes", 0)) > 0:
            delayed_by_carrier[carrier].append(o)

    for carrier, del_orders in delayed_by_carrier.items():
        if len(del_orders) >= 2:
            issues.append({
                "type": "CARRIER_DELAY_PATTERN",
                "severity": "MEDIUM",
                "title": f"Carrier Delay Pattern — {carrier}",
                "description": (
                    f"{len(del_orders)} order(s) with carrier-fault delays detected for carrier '{carrier}'."
                ),
                "affected_tickets": [],
                "affected_accounts": list({o["account_id"] for o in del_orders}),
                "evidence": [
                    f"{o['order_id']}: {o.get('delay_minutes')}min delay ({o.get('delay_reason')})"
                    for o in del_orders
                ],
                "recommended_action": f"Review SLA obligations and escalate with carrier '{carrier}'.",
                "count": len(del_orders),
            })

    # -----------------------------------------------------------------------
    # Summary
    # -----------------------------------------------------------------------
    summary = {
        "generated_at": SNAPSHOT_TIME.isoformat(),
        "total_issues": len(issues),
        "total_open_tickets": len([t for t in tickets if t.get("status") not in ("closed", "resolved")]),
        "total_orders": len(orders),
        "severity_counts": {
            "CRITICAL": sum(1 for i in issues if i["severity"] == "CRITICAL"),
            "HIGH": sum(1 for i in issues if i["severity"] == "HIGH"),
            "MEDIUM": sum(1 for i in issues if i["severity"] == "MEDIUM"),
            "LOW": sum(1 for i in issues if i["severity"] == "LOW"),
        },
        "issues": issues,
    }

    log.info("Issue detection complete: %d issues found", len(issues))
    return summary
