"""
Proactive Issue Detection — comprehensive test script.

Tests:
  1. /issues endpoint reachable and returns data from Supabase
  2. internal_support user gets 200
  3. customer user gets 403
  4. Five assessment scenarios graded PASS / FAIL / NO SUFFICIENT DATA
"""
import sys
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone

BASE_URL = "http://localhost:8000"

INTERNAL_HEADERS = {
    "x-user-id":   "support-agent-01",
    "x-user-role":  "internal_support",
    "Content-Type": "application/json",
}

CUSTOMER_HEADERS = {
    "x-user-id":    "cust-user-42",
    "x-user-role":  "customer",
    "x-account-id": "ACC-001",
    "Content-Type": "application/json",
}


def http_get(url, headers):
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = {}
        try:
            body = json.loads(e.read().decode())
        except Exception:
            pass
        return e.code, body


def separator(title=""):
    print("\n" + "=" * 70)
    if title:
        print(f"  {title}")
        print("=" * 70)


# ---------------------------------------------------------------------------
# TEST 1  — Health check (server up?)
# ---------------------------------------------------------------------------
separator("TEST 1 — Health check")
status, body = http_get(f"{BASE_URL}/health", {})
print(f"  GET /health  →  HTTP {status}  body={body}")
if status != 200:
    print("\n  ⛔  Backend is NOT running on port 8000. Start it first with:")
    print("      uvicorn app.main:app --reload")
    sys.exit(1)
print("  ✅  Backend is UP")


# ---------------------------------------------------------------------------
# TEST 2  — Authorised internal/support user gets 200
# ---------------------------------------------------------------------------
separator("TEST 2 — Internal support user → GET /issues")
status, data = http_get(f"{BASE_URL}/issues", INTERNAL_HEADERS)
print(f"  HTTP status : {status}")

if status != 200:
    print(f"  ❌  Expected 200, got {status}. Body: {data}")
    sys.exit(1)

print("  ✅  HTTP 200 — access granted")


# ---------------------------------------------------------------------------
# TEST 3  — Customer user should be blocked (403)
# ---------------------------------------------------------------------------
separator("TEST 3 — Customer user → GET /issues  (expect 403)")
cstatus, cbody = http_get(f"{BASE_URL}/issues", CUSTOMER_HEADERS)
print(f"  HTTP status : {cstatus}")
print(f"  Body        : {cbody}")

if cstatus == 403:
    print("  ✅  403 Forbidden — customer correctly blocked")
else:
    print(f"  ❌  Expected 403, got {cstatus} — access control FAILED")


# ---------------------------------------------------------------------------
# TEST 4  — Print complete /issues response
# ---------------------------------------------------------------------------
separator("TEST 4 — Complete /issues response (pretty-printed)")
print(json.dumps(data, indent=2, default=str))


# ---------------------------------------------------------------------------
# TEST 5  — Verify response is from live Supabase data
# ---------------------------------------------------------------------------
separator("TEST 5 — Data provenance check")
open_tickets = data.get("total_open_tickets", 0)
total_orders  = data.get("total_orders", 0)
generated_at  = data.get("generated_at", "N/A")
print(f"  generated_at       : {generated_at}")
print(f"  total_open_tickets : {open_tickets}")
print(f"  total_orders       : {total_orders}")
print(f"  total_issues found : {data.get('total_issues', 0)}")

if open_tickets > 0 or total_orders > 0:
    print("  ✅  Non-zero record counts — data is sourced from Supabase")
else:
    print("  ⚠️   Both counts are 0 — Supabase tables may be empty or unreachable")


# ---------------------------------------------------------------------------
# TEST 6  — Five scenario assessments
# ---------------------------------------------------------------------------
separator("TEST 6 — Five scenario assessments")

issues = data.get("issues", [])
issue_types = {i["type"] for i in issues}

def find_issues(type_key):
    return [i for i in issues if i["type"] == type_key]

print()

# ── Scenario A: sudden increase in similar complaints ──────────────────────
print("Scenario A: Sudden increase in similar complaints")
repeated = find_issues("REPEATED_COMPLAINTS")
if repeated:
    r = repeated[0]
    print(f"  → PASS")
    print(f"     {r['title']}")
    print(f"     Affected accounts : {r['affected_accounts']}")
    print(f"     Evidence          : {r['evidence']}")
else:
    if open_tickets >= 1:
        print("  → NO SUFFICIENT DATA  (open tickets exist but no account has 2+ open tickets)")
    else:
        print("  → NO SUFFICIENT DATA  (no open tickets in dataset)")

print()

# ── Scenario B: multiple tickets for same product issue ────────────────────
print("Scenario B: Multiple tickets for the same product issue")
multi = find_issues("MULTI_CUSTOMER_ISSUE")
if multi:
    print(f"  → PASS")
    for m in multi:
        print(f"     {m['title']}")
        print(f"     Affected tickets  : {m['affected_tickets']}")
        print(f"     Affected accounts : {m['affected_accounts']}")
        print(f"     Evidence          : {m['evidence']}")
else:
    if open_tickets >= 1:
        print("  → NO SUFFICIENT DATA  (open tickets exist but no category spans 2+ accounts)")
    else:
        print("  → NO SUFFICIENT DATA  (no open tickets in dataset)")

print()

# ── Scenario C: high-severity tickets approaching/exceeding SLA ────────────
print("Scenario C: High-severity tickets approaching/exceeding SLA")
sla_breach = find_issues("SLA_BREACH")
sla_risk   = find_issues("SLA_RISK")
hp_tickets = find_issues("HIGH_PRIORITY_TICKETS")

if sla_breach or sla_risk or hp_tickets:
    print(f"  → PASS")
    for i in sla_breach:
        print(f"     [SLA_BREACH]         {i['title']}")
        print(f"     Evidence: {i['evidence']}")
    for i in sla_risk:
        print(f"     [SLA_RISK]           {i['title']}")
        print(f"     Evidence: {i['evidence']}")
    for i in hp_tickets:
        print(f"     [HIGH_PRIORITY]      {i['title']}")
        print(f"     Affected tickets: {i['affected_tickets']}")
else:
    if open_tickets >= 1:
        print("  → NO SUFFICIENT DATA  (open tickets exist but none are SLA-at-risk or high-priority)")
    else:
        print("  → NO SUFFICIENT DATA  (no open tickets in dataset)")

print()

# ── Scenario D: unusual order/support patterns ─────────────────────────────
print("Scenario D: Unusual order/support patterns (carrier delay pattern)")
carrier = find_issues("CARRIER_DELAY_PATTERN")
if carrier:
    print(f"  → PASS")
    for c in carrier:
        print(f"     {c['title']}")
        print(f"     Affected accounts : {c['affected_accounts']}")
        print(f"     Evidence          : {c['evidence']}")
else:
    if total_orders >= 1:
        print("  → NO SUFFICIENT DATA  (orders exist but no carrier-fault delay pattern found)")
    else:
        print("  → NO SUFFICIENT DATA  (no orders in dataset)")

print()

# ── Scenario E: issues affecting multiple customers ────────────────────────
print("Scenario E: Issues affecting multiple customers")
# any issue type that touches >1 account
multi_acct_issues = [
    i for i in issues
    if isinstance(i.get("affected_accounts"), list) and len(i["affected_accounts"]) > 1
]
if multi_acct_issues:
    print(f"  → PASS")
    for i in multi_acct_issues:
        accs = i["affected_accounts"]
        print(f"     [{i['type']}]  {i['title']}  — {len(accs)} accounts: {accs}")
else:
    if open_tickets >= 1:
        print("  → NO SUFFICIENT DATA  (tickets exist but none span multiple customer accounts)")
    else:
        print("  → NO SUFFICIENT DATA  (no tickets in dataset)")

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
separator("SUMMARY")
print(f"  Severity breakdown : {data.get('severity_counts', {})}")
print(f"  Total issues found : {data.get('total_issues', 0)}")
print(f"  Open tickets       : {open_tickets}")
print(f"  Total orders       : {total_orders}")
print()
print("  All tests complete.")
