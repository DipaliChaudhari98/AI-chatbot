# Product Note: ParcelPilot AI Operations

This product note describes the business value, metrics, design trade-offs, and future improvements for the ParcelPilot AI Agent.

---

## 1. Additional Client Problem Addressed

### Operations Visibility & Proactive Issue Detection
Customer support is traditionally reactive: customers file complaints, and agents respond. This leads to poor customer retention and high operational friction. 

By building **Proactive Issue Detection**, we empower internal operations teams with a dashboard identifying:
- Systemic carrier outages before they lead to massive ticket queues.
- High-risk SLA breaches where orders are stuck in transit without a ticket being filed.
- Customer account distress signals, such as sudden spikes in complaints.

---

## 2. Main Product Metric

### **Support Resolution Rate (SRR)**

$$\text{SRR} = \frac{\text{Successfully resolved eligible support requests}}{\text{Total eligible support requests}}$$

#### Why this is the core metric:
- **Usefulness**: Measures whether the AI agent is genuinely resolving problems or merely acting as a search interface.
- **Accuracy**: Tracks cases where the user does not have to escalate to human operators because the agent successfully answered or automated the requested changes.
- **Safety**: High SRR must be maintained *without* increasing security leaks or incorrect claim payouts.

---

## 3. What We Would Build for Production

1. **Enterprise Identity & Role-Based Access Control (RBAC)**:
   Migrate from header-based mock session profiles to a JWT authentication flow (e.g., Supabase Auth or Okta) enforcing row-level security (RLS) directly in PostgreSQL.
2. **LLM Evaluation & Guardrails Framework**:
   Set up continuous LLM evaluation pipelines (such as Ragas or TruLens) to monitor hallucination rates, retrieval quality, and response latency.
3. **Interactive Human-in-the-Loop Feedback**:
   Expose an "Approve / Modify / Reject" panel for operations managers to refine agent actions (such as waiver payouts) in real-time.
4. **Audit Logs & Compliance Ledger**:
   Create a tamper-evident audit table capturing the prompt, generated tool calls, executed Supabase records, and RAG sources for every single operation.

---

## 4. What Was Intentionally Left Out

- **Live Carrier API Integrations**: Carrier tracking details and pickup schedules are mocked based on the Supabase dataset instead of calling FedEx, UPS, or DHL APIs.
- **SSO/OAuth Flow**: Implemented simulated user logins (using simplified client-side identity switches) to focus development efforts on the agentic tools, access controls, and reliability logic.
- **Distributed Caching**: A production system would employ Redis to cache frequently searched policies, which is omitted here to keep deployment overhead minimal.
