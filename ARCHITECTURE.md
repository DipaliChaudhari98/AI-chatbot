# ParcelPilot AI Architecture

This document describes the design, tools, database model, reliability systems, and access controls of the ParcelPilot AI Agent support system.

---

## 1. System Architecture Diagram

```
                +---------------------+
                |    React Chat UI    |
                +----------+----------+
                           | HTTP / JSON (mock auth in headers)
                           v
                +---------------------+
                |   FastAPI Backend   |
                +----------+----------+
                           |
            +--------------+--------------+
            |                             |
            v                             v
  +--------------------+        +-------------------+
  |  AI Agent (GPT-4o) |        | Proactive Issue   |
  +---------+----------+        | Detection Engine  |
            |                   +---------+---------+
   +--------+--------+                    |
   |                 |                    | SQL queries
   v                 v                    v
+--+-------+     +---+--------+      +----+-------+
| ChromaDB |     |  Supabase  | <----+  Supabase  |
|  (RAG)   |     | (Postgres) |      | (Postgres) |
+----------+     +------------+      +------------+
```

---

## 2. Component Design

### 2.1 AI Agent
The core agent is powered by OpenAI's API. It uses tool-calling to fetch information incrementally. The agent is structured to support multi-step reasoning, where output from one tool (e.g., retrieving an order's account name) is used to feed the next tool (e.g., searching for that customer's specific enterprise agreement).

### 2.2 Tool Design
The agent is equipped with three key Python tools:
1. **Document Search (`search_documents`)**:
   Queries ChromaDB containing semantic chunks of our support documents. Returns relevant text chunks and their metadata (status: `CURRENT` or `DEPRECATED`, customer, version).
2. **Structured Data Lookup (`get_account`, `get_order`, `get_ticket`)**:
   Python wrapper functions that invoke Supabase client queries. Raw SQL string construction is prevented, mitigating SQL injection risks.
3. **State-Changing Actions (`create_escalation`, `update_ticket`)**:
   Implements a two-phase commit:
   - **Phase 1 (Preparation)**: The agent computes parameters, generates the action proposal, and yields a payload to the UI.
   - **Phase 2 (Execution)**: The system prompts the user. Only when the client hits `/actions/confirm` does the API execute the state change in Supabase.

---

## 3. Data Model (Supabase PostgreSQL)

We mirror the structured sheets from the Excel data:

### `accounts` Table
- `account_id` (Text, Primary Key)
- `company_name` (Text)
- `tier` (Text)
- `created_at` (Timestamp)

### `orders` Table
- `order_id` (Text, Primary Key)
- `account_id` (Text, Foreign Key references `accounts.account_id`)
- `status` (Text)
- `carrier` (Text)
- `pickup_time` (Timestamp)
- `delivery_time` (Timestamp)
- `cancellation_fee` (Numeric)

### `tickets` Table
- `ticket_id` (Text, Primary Key)
- `account_id` (Text, Foreign Key references `accounts.account_id`)
- `order_id` (Text, Foreign Key references `orders.order_id`, Nullable)
- `issue_description` (Text)
- `status` (Text)
- `created_at` (Timestamp)
- `sla_deadline` (Timestamp)

---

## 4. ChromaDB RAG Vector Store

PDFs are processed as follows:
- **Parser**: PyMuPDF extracts raw text and document structure.
- **Chunker**: Recursive character splitting (chunk size ~1000 characters, overlap ~150).
- **Metadata Tagging**: Each chunk is annotated with:
  - `source`: Filename (e.g., `05_Northstar_Logistics_Enterprise_Agreement.pdf`)
  - `customer`: Customer constraint if document is specific to an account (e.g., `Northstar`)
  - `status`: `CURRENT` or `DEPRECATED`
  - `version`: Version string parsed from text (e.g., `v3`, `v4`)
- **Query Filter**: Pre-filtering query scope to search only current policies unless historical evaluation is explicitly requested.

---

## 5. Security & Access Control

Access control is strictly applied at the data layer to prevent cross-customer data leaks.
- Every API endpoint extracts user session data (representing the caller's identity) from headers:
  - `X-User-Id`
  - `X-User-Role` (`customer` or `internal_support`)
  - `X-Account-Id`
- **Data Filtering**: The data lookup functions query Supabase with `account_id` filters enforced. If a user with role `customer` and `X-Account-Id = ACCT-001` queries `get_order(order_id="ORD-999")`, the python data access layer checks if `ORD-999` belongs to `ACCT-001`. If not, an `AccessDeniedError` is thrown, and the agent conveys a generic access-denied error.

---

## 6. Source Reliability & Conflict Resolution

The backend implements custom conflict-handling guidelines:
1. **Agreement Precedence**: Enterprise agreements take priority over general support policies.
2. **Current Policy Only**: Unless explicitly asked for history, deprecated documents are excluded from active retrieval context.
3. **Ticket Precedent Isolation**: Historical resolutions found in Supabase ticket tables (`tickets`) are labeled as "past instances" rather than current company policy. The agent is instructed never to generalize past errors as active policy.
4. **Escalation Trigger**: If agreements/policies are found to have conflicting rules, the system fails-safe: it informs the user of the conflict and requests human review.

---

## 7. Proactive Issue Detection

A rule-based detection service runs queries over the operational database:
- **Repeated Complaints**: Detects if the same `account_id` has opened > 3 tickets within the last 72 hours.
- **SLA Breach Risk**: Flags unresolved tickets within 2 hours of their `sla_deadline`.
- **Systemic Outages**: Detects if multiple orders related to a single `carrier` are flagged late, identifying potential carrier-specific downtime.
