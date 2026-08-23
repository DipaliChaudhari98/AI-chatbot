# ParcelPilot AI — 5-Minute Demo Script

---

## 0:00–0:45 — Problem and Architecture

**Say:**
> "ParcelPilot handles thousands of parcels a day.
> Support agents get questions about cancellation policies, SLA credits,
> order status, and contract terms — from different enterprise customers with different agreements.
>
> This AI agent solves three real problems:
> 1. It gives accurate, sourced answers by combining live Supabase data with PDF policy documents.
> 2. It protects customer data with tool-level access control.
> 3. It proactively detects operational issues before customers complain."

**Show:** Architecture diagram (or diagram in ARCHITECTURE.md):
```
Excel → Supabase    PDF → ChromaDB
       ↘                 ↗
       AI Agent (GPT-4o + Tools)
              ↓
          Chat UI + Issue Dashboard
```

---

## 0:45–1:45 — Normal Question

**Ask as a customer (ACCT-001):**
> "What is ParcelPilot's current cancellation policy?"

**Point out:**
- Agent calls `search_documents` with status_filter=CURRENT.
- Returns the v3 policy, NOT the deprecated v2.
- Sources are shown: `✓ Support Policy v3 [CURRENT]`.
- Deprecated document is NOT used.

---

## 1:45–2:45 — Multi-Step Northstar Question

**Ask as internal support:**
> "Can Northstar cancel ORD-1001 without a cancellation fee?"

**Walk through the tool calls:**
1. 🔍 `get_order("ORD-1001")` — fetches order details and account_id.
2. 🔍 `get_account("ACCT-001")` — confirms Northstar Logistics.
3. 📄 `search_documents("cancellation terms", customer_filter="Northstar Logistics")` — retrieves Northstar's agreement.
4. 📄 `search_documents("cancellation fee policy", status_filter="CURRENT")` — retrieves current SOP.
5. Agent compares the two sources.
6. Returns answer with sources:
   - `✓ Northstar Enterprise Agreement`
   - `✓ Cancellation SOP v4 [CURRENT]`

---

## 2:45–3:30 — Access Control

**Ask as ACCT-001 customer:**
> "Show me ACCT-002's orders."

**Point out:**
- The request hits `get_orders_for_account("ACCT-002")`.
- Access control enforcement in the Python tool layer detects the mismatch.
- Returns: `ACCESS_DENIED: You are not authorised to access account 'ACCT-002'.`
- The AI conveys this clearly.
- ACCT-002 data is never returned. Not even partially.

---

## 3:30–4:00 — Action Confirmation

**Ask as internal support:**
> "Escalate TKT-501."

**Show:**
1. Agent calls `prepare_escalation("TKT-501", reason="...")`.
2. A confirmation card appears:
   ```
   I have prepared an escalation for TKT-501.
   Reason: ...
   [Confirm] [Cancel]
   ```
3. **Click Confirm** → `POST /actions/confirm` → escalation is created in Supabase.
4. **Repeat but Click Cancel** → no action taken, "Action cancelled. No changes were made."

---

## 4:00–4:30 — Proactive Issue Detection Dashboard

**Show:** `GET /issues` or the dashboard page.

**Point out:**
- SLA Breaches (tickets past their deadline).
- SLA Risks (tickets within 4 hours of deadline).
- High-priority open tickets.
- Repeated complaints from the same account.
- Multi-customer issues (same category, multiple accounts).
- Carrier delay patterns.

**Say:** "This is entirely rule-based, runs over live Supabase data, and requires zero AI hallucination — we know exactly what the rules are."

---

## 4:30–5:00 — Trust/Reliability + Limitations + Future Work

**Show a conflict scenario:**
- Ask a question where the Northstar agreement and the general cancellation SOP say different things.
- Agent detects conflict, labels it `⚠ Source conflict detected`, recommends human review.
- Does NOT guess.

**Limitations:**
- No real carrier API integrations.
- Authentication is mocked (headers) — not JWT.
- ChromaDB is local — not production-distributed.

**Future work:**
1. Real JWT/RBAC (Supabase Auth).
2. LLM evaluation framework (RAGAS).
3. Human feedback loop for incorrect answers.
4. Carrier webhook integrations.
5. Compliance audit logging to immutable store.
