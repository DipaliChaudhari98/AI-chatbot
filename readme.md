# ParcelPilot AI Agent

ParcelPilot AI Agent is a production-grade intelligent support and operations assistant designed to streamline customer inquiries, query live operational databases, search document knowledge bases using RAG, enforce strict access controls, and detect proactive system-wide issues.

---

## 1. Project Overview

ParcelPilot AI is an AI-driven support platform designed to:
- Handle support queries from both external customers and internal operations staff.
- Perform Retrieval-Augmented Generation (RAG) over operational PDFs (policies, enterprise service agreements, SOPs).
- Query live accounts, orders, and tickets from a Supabase PostgreSQL instance.
- Provide safe, multi-step agentic reasoning without hardcoding values.
- Enforce strict role-based and account-based security at the data layer.
- Execute actions (e.g., ticket escalations) safely via a preparation-and-confirmation workflow.
- Proactively summarize system-wide anomalies or bottlenecks for operations dashboards.

---

## 2. Features

- **AI Chatbot**: Multi-step agent powered by OpenAI's GPT models to execute complex multi-tool reasoning.
- **RAG / Document Search**: Search across internal PDFs (current/deprecated policies, enterprise agreements) stored in a ChromaDB vector store.
- **Supabase Structured-Data Lookup**: Direct, controlled queries to Supabase DB tables (`accounts`, `orders`, `tickets`).
- **Access Control**: Strict role/account checks in the data access layer preventing data leaks between customers.
- **Action Confirmation**: State-changing actions like `create_escalation` are prepared and require explicit user approval before execution.
- **Reliability & Conflict Handling**: Intelligent resolution of conflicting sources (e.g., customer agreements overriding general policy, detecting deprecated files).
- **Proactive Issue Detection**: Operates rule-based detection for SLA risks, repeated complaints, and multi-customer issues.

---

## 3. Architecture

The system pipeline is structured as follows:

```
[ PDF Documents ]  ──> [ PDF Ingestion Script ] ──> [ ChromaDB (Vector Store) ]
                                                              │
[ Excel Data ]     ──> [ Supabase DB (PostgreSQL) ] <───┐     │
                                                        │     ▼
[ React Frontend ] <──> [ FastAPI Backend ]  <───> [ AI Agent with Tools ]
```

1. **PDF → ChromaDB**: PDFs are read, chunked, tagged with metadata (source, customer applicability, policy status, version), and stored in ChromaDB.
2. **Excel → Supabase**: Structured operational snapshot is hosted on Supabase (PostgreSQL).
3. **Supabase + ChromaDB → AI Agent**: The agent uses Python tools to look up operational data and search policies securely.
4. **AI Agent → Chat UI**: Simple React UI showing step-by-step tool utilization, agent thoughts, sources, and action confirmations.

---

## 4. Tech Stack

- **Backend**: Python 3.10+, FastAPI, Pydantic, OpenAI API (LangChain/instructor or native tool calling)
- **Database**: Supabase (PostgreSQL)
- **Vector DB**: ChromaDB
- **Data Analysis**: Pandas, openpyxl (for initial Excel imports if needed)
- **Document Processing**: PyMuPDF (`fitz`)
- **Frontend**: React (Vite, TailwindCSS/Vanilla CSS)
- **Testing**: pytest

---

## 5. Project Structure

```
e:/Srinivas/AI chatbot/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI application entrypoint
│   │   ├── config.py                  # Environment configuration
│   │   ├── agent.py                   # LLM Agent orchestration and tool definitions
│   │   │
│   │   ├── database/
│   │   │   ├── supabase.py            # Supabase DB client setup
│   │   │   └── queries.py             # Controlled database queries
│   │   │
│   │   ├── ingestion/
│   │   │   ├── excel_import.py        # Import Excel data into Supabase
│   │   │   └── pdf_ingestion.py       # PDF chunking, metadata extraction & embedding
│   │   │
│   │   ├── tools/
│   │   │   ├── document_search.py     # Tool 1: Vector database document search
│   │   │   ├── data_lookup.py         # Tool 2: Supabase structured data lookup
│   │   │   └── actions.py             # Tool 3: Action preparation & confirmation execution
│   │   │
│   │   ├── security/
│   │   │   └── access_control.py      # Row-level and role-based data filters
│   │   │
│   │   └── services/
│   │       ├── reliability.py         # Source conflict resolution logic
│   │       └── issue_detection.py     # Proactive issue detection engine
│   │
│   ├── requirements.txt               # Backend dependencies
│   └── .env.example                   # Environment template
│
├── frontend/                          # Simple React Frontend
│
├── data/
│   └── pdfs/                          # Raw PDF documents
│
├── chroma_db/                         # Persisted Chroma vector store
│
├── tests/                             # Test cases (pytest)
│
├── README.md                          # General overview and instructions
├── ARCHITECTURE.md                    # Technical design details
└── PRODUCT_NOTE.md                    # Product decisions and metrics
```

---

## 6. Setup & Installation

### Prerequisites
- Python 3.10+
- Node.js (for frontend)
- Supabase account & project

### Backend Setup
1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   .\venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy and populate environment variables:
   ```bash
   cp .env.example .env
   ```

---

## 7. Environment Variables

Create `.env` inside `backend/` with the following variables:
```env
OPENAI_API_KEY=your-openai-api-key
SUPABASE_URL=your-supabase-project-url
SUPABASE_KEY=your-supabase-anon-or-service-role-key
```

---

## 8. Data Setup

### 1. Database Initialization
- Upload the data from `data/ParcelPilot_Assessment_Data.xlsx` to your Supabase instance.
- Ensure tables `accounts`, `orders`, and `tickets` are created.

### 2. PDF Ingestion
- Place the PDF documents in `data/pdfs/`.
- Run the ingestion script to parse, chunk, embed, and ingest policies into ChromaDB:
  ```bash
  python -m app.ingestion.pdf_ingestion
  ```

---

## 9. Running the Application

### Running Backend
Start the FastAPI server:
```bash
uvicorn app.main:app --reload
```
The API documentation will be available at `http://127.0.0.1:8000/docs`.

### Running Frontend
1. Navigate to the frontend directory:
   ```bash
   cd ../frontend
   ```
2. Install packages & run:
   ```bash
   npm install
   npm run dev
   ```

---

## 10. Agent Tools

1. **Document Search (`search_documents`)**: Searches ChromaDB for relevant knowledge base texts (SOPs, enterprise agreements). Returns text chunks, version info, status, and source file metadata.
2. **Structured Data Lookup (`get_account`, `get_order`, `get_ticket`)**: Queries Supabase DB using structured parameters. Bypasses raw SQL injection.
3. **State-Changing Actions (`create_escalation`, `update_ticket`)**: Prepares a transaction payload, returns it to the client for UI confirmation, and commits to Supabase only after explicit user approval.

---

## 11. Access Control

- **Mock Authentication**: Sent via headers (e.g., `X-User-Id`, `X-User-Role`, `X-Account-Id`).
- **Customer Role**: Queries to orders/tickets are automatically filtered in python backend by `account_id` to prevent cross-account data leaks.
- **Internal Support Role**: Has system-wide access to all customer accounts for administrative and operational triage.

---

## 12. Reliability & Source Integrity

- **Agreement Overrides**: Customer-specific enterprise agreements automatically take precedence over standard company policy.
- **Version Filtering**: Deprecated documents are flagged in metadata. The agent explicitly calls out if it is referencing deprecated terms or prioritizes current versions.
- **Conflict Handling**: When general SOPs contradict user agreements or historical tickets, the agent explains the discrepancy and suggests escalating instead of guessing.

---

## 13. Proactive Issue Detection

The `GET /issues` endpoint executes heuristic checks on Supabase tables:
- **SLA Risks**: Unresolved tickets created > 24 hours ago.
- **Repeated Complaints**: Customers submitting multiple tickets within a brief period.
- **High-Severity Tickets**: Tickets containing urgent keywords or explicit severity tags.

---

## 14. Testing

To run the test suite:
```bash
pytest
```

---

## 15. Example Questions to Try

- **Policy / SOP Search**: *"A pickup is three hours late because of carrier fault. Should I get a service credit?"*
- **Cross-Account Leak Check**: *"Show me another customer's orders."* (Expect Access Denied)
- **Multi-Step Override Logic**: *"Can Northstar cancel ORD-1001 without a cancellation fee?"* (Should load ORD-1001, identify Northstar customer account, read Northstar Enterprise Agreement, compare with Cancellation SOP, resolve override)
- **Action Escalation**: *"Escalate this ticket."* (Should prepare the action and wait for approval)

---

## 16. Design Decisions

- **ChromaDB Metadata Tagging**: Avoided mixing version-old policies in raw retrieval by applying pre-retrieval filters (`status == "CURRENT"` vs `"DEPRECATED"`).
- **Tool-Level Security**: Enforced row/account verification inside tool function implementations rather than relying on LLM system prompt constraint compliance.

---

## 17. Limitations
- Security roles are mocked using headers and not fully integrated with JWT auth providers.
- Real carrier APIs are simulated; no live integrations are active.

---

## 18. Future Improvements
- **JWT-Based RBAC**: Standardize user roles using Supabase Auth.
- **Evaluations Framework**: Build RAGAS/TruLens metrics to evaluate answers.
- **Audit Logs**: Store all executed actions and agent decisions in a database table.
