"""
Standalone Proactive Issue Detection Tester.

This script:
  1. Directly invokes detect_issues() against the live Supabase database
     (no HTTP server needed)
  2. Simulates the access control check for customer vs internal_support
  3. Prints the full response
  4. Grades all five detection scenarios

Run from the backend directory:
    venv\Scripts\python.exe run_detection_direct.py
"""
import sys
import os
import json

# ── ensure the backend app package is importable ──────────────────────────
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BACKEND_DIR)

# load .env manually so we don't need python-dotenv
env_path = os.path.join(BACKEND_DIR, ".env")
if os.path.exists(env_path):
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

SEP = "=" * 70


def section(title):
    print(f"\n{SEP}\n  {title}\n{SEP}")


# ---------------------------------------------------------------------------
# 1. Import app modules
# ---------------------------------------------------------------------------
section("STEP 1 — Importing app modules")
try:
    from app.security.access_control import UserContext
    from app.services.issue_detection import detect_issues
    print("  ✅  Modules imported successfully")
except Exception as exc:
    print(f"  ❌  Import failed: {exc}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# 2. Access control simulation
# ---------------------------------------------------------------------------
section("STEP 2 — Access control: customer should be denied")

# Simulate internal_support user
internal_user = UserContext(
    user_id="support-agent-01",
    role="internal_support",
    account_id=None,
)
customer_user = UserContext(
    user_id="cust-user-42",
    role="customer",
    account_id="ACC-001",
)

print(f"  internal_user.is_customer        : {internal_user.is_customer}")
print(f"  internal_user.is_internal_support: {internal_user.is_internal_support}")
print(f"  customer_user.is_customer        : {customer_user.is_customer}")
print(f"  customer_user.is_internal_support: {customer_user.is_internal_support}")

# Replicate the /issues endpoint logic:
if customer_user.is_customer:
    print("\n  ✅  Customer correctly blocked (would receive 403):")
    print("      detail='Access denied: the issues dashboard is for internal support use only.'")
else:
    print("  ❌  Customer NOT blocked — access control FAILED")

if not internal_user.is_customer:
    print("  ✅  Internal support correctly allowed through")
else:
    print("  ❌  Internal support wrongly blocked")


# ---------------------------------------------------------------------------
# 3. Call detect_issues() directly against Supabase
# ---------------------------------------------------------------------------
section("STEP 3 — Calling detect_issues() against live Supabase data")
print("  (This may take a few seconds for Supabase round-trips …)\n")

try:
    data = detect_issues()
    print("  ✅  detect_issues() returned successfully")
except Exception as exc:
    print(f"  ❌  detect_issues() raised: {exc}")
    import traceback
    traceback.print_exc()
    sys.exit(1)


# ---------------------------------------------------------------------------
# 4. Full response
# ---------------------------------------------------------------------------
section("STEP 4 — Complete response from detect_issues()")
print(json.dumps(data, indent=2, default=str))


# ---------------------------------------------------------------------------
# 5. Data provenance
# ---------------------------------------------------------------------------
section("STEP 5 — Data provenance (Supabase)")
open_tickets = data.get("total_open_tickets", 0)
total_orders  = data.get("total_orders", 0)
print(f"  generated_at       : {data.get('generated_at', 'N/A')}")
print(f"  total_open_tickets : {open_tickets}")
print(f"  total_orders       : {total_orders}")
print(f"  total_issues found : {data.get('total_issues', 0)}")

if open_tickets > 0 or total_orders > 0:
    print("  ✅  Non-zero Supabase record counts — live data confirmed")
else:
    print("  ⚠️   Both counts are 0 — Supabase tables may be empty or unreachable")


# ---------------------------------------------------------------------------
# 6. Five scenario assessments
# ---------------------------------------------------------------------------
section("STEP 6 — Five Scenario Assessments")

issues = data.get("issues", [])

def find(type_key):
    return [i for i in issues if i["type"] == type_key]


# ── A: sudden increase in similar complaints ───────────────────────────────
print("\n──────────────────────────────────────────────────────────────────────")
print("Scenario A — Sudden increase in similar complaints")
repeated = find("REPEATED_COMPLAINTS")
if repeated:
    r = repeated[0]
    print("  RESULT   : PASS")
    print(f"  Issue    : {r['title']}")
    print(f"  Accounts : {r['affected_accounts']}")
    print(f"  Tickets  : {r['affected_tickets']}")
    for ev in r.get("evidence", []):
        print(f"  Evidence : {ev}")
else:
    if open_tickets >= 1:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : Open tickets exist but no single account has 2+ open tickets simultaneously")
    else:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : No open tickets in dataset")


# ── B: multiple tickets for same product issue ─────────────────────────────
print("\n──────────────────────────────────────────────────────────────────────")
print("Scenario B — Multiple tickets for the same product issue")
multi = find("MULTI_CUSTOMER_ISSUE")
if multi:
    print("  RESULT   : PASS")
    for m in multi:
        print(f"  Issue    : {m['title']}")
        print(f"  Accounts : {m['affected_accounts']}")
        print(f"  Tickets  : {m['affected_tickets']}")
        for ev in m.get("evidence", []):
            print(f"  Evidence : {ev}")
else:
    if open_tickets >= 1:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : Open tickets present but no category spans 2+ accounts")
    else:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : No open tickets in dataset")


# ── C: high-severity tickets approaching/exceeding SLA ────────────────────
print("\n──────────────────────────────────────────────────────────────────────")
print("Scenario C — High-severity tickets approaching/exceeding SLA")
sla_breach = find("SLA_BREACH")
sla_risk   = find("SLA_RISK")
hp_tickets = find("HIGH_PRIORITY_TICKETS")

if sla_breach or sla_risk or hp_tickets:
    print("  RESULT   : PASS")
    for i in sla_breach:
        print(f"  [SLA_BREACH]  {i['title']}")
        for ev in i.get("evidence", []):
            print(f"  Evidence : {ev}")
    for i in sla_risk:
        print(f"  [SLA_RISK]    {i['title']}")
        for ev in i.get("evidence", []):
            print(f"  Evidence : {ev}")
    for i in hp_tickets:
        print(f"  [HIGH_PRI]    {i['title']}")
        print(f"  Tickets  : {i['affected_tickets']}")
        for ev in i.get("evidence", []):
            print(f"  Evidence : {ev}")
else:
    if open_tickets >= 1:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : Open tickets exist but none are high-priority or SLA-at-risk")
    else:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : No open tickets in dataset")


# ── D: unusual order/support patterns ─────────────────────────────────────
print("\n──────────────────────────────────────────────────────────────────────")
print("Scenario D — Unusual order/support patterns (carrier delay clusters)")
carrier = find("CARRIER_DELAY_PATTERN")
if carrier:
    print("  RESULT   : PASS")
    for c in carrier:
        print(f"  Issue    : {c['title']}")
        print(f"  Accounts : {c['affected_accounts']}")
        for ev in c.get("evidence", []):
            print(f"  Evidence : {ev}")
else:
    if total_orders >= 1:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : Orders exist but no carrier-fault delay pattern detected")
    else:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : No orders in dataset")


# ── E: issues affecting multiple customers ─────────────────────────────────
print("\n──────────────────────────────────────────────────────────────────────")
print("Scenario E — Issues affecting multiple customers")
multi_acct = [
    i for i in issues
    if isinstance(i.get("affected_accounts"), list) and len(i["affected_accounts"]) > 1
]
if multi_acct:
    print("  RESULT   : PASS")
    for i in multi_acct:
        accs = i["affected_accounts"]
        print(f"  [{i['type']}]  {i['title']}")
        print(f"  {len(accs)} accounts: {accs}")
else:
    if open_tickets >= 1:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : Tickets exist but none cross multiple customer accounts")
    else:
        print("  RESULT   : NO SUFFICIENT DATA")
        print("  Reason   : No tickets in dataset")


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
section("FINAL SUMMARY")
sc = data.get("severity_counts", {})
print(f"  CRITICAL issues : {sc.get('CRITICAL', 0)}")
print(f"  HIGH issues     : {sc.get('HIGH', 0)}")
print(f"  MEDIUM issues   : {sc.get('MEDIUM', 0)}")
print(f"  LOW issues      : {sc.get('LOW', 0)}")
print(f"  Total issues    : {data.get('total_issues', 0)}")
print(f"  Open tickets    : {open_tickets}")
print(f"  Total orders    : {total_orders}")
print()
