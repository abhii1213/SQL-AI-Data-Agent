# Ola AI Data Assistant (Multi-Agent SQL & ETL System)

[Python](https://www.google.com/search?q=https%3A%2F%2Fwww.python.org%2F) [LangGraph](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Flangchain-ai%2Flanggraph) [Groq](https://www.google.com/search?q=https%3A%2F%2Fgroq.com%2F) [PostgreSQL](https://www.google.com/search?q=https%3A%2F%2Fwww.postgresql.org%2F) [Streamlit](https://www.google.com/search?q=https%3A%2F%2Fstreamlit.io%2F) [uv](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fastral-sh%2Fuv)

An end-to-end **Agentic AI Data Assistant** built with **LangGraph**, **LangChain**, **Pydantic**, **Groq**, **PostgreSQL**, **Pandas**, and **Streamlit**. The system lets you ask natural-language business questions against a ride-hailing PostgreSQL database, enforces read-only SQL security with an **intent-aware AI-as-a-Judge**, self-corrects broken SQL queries automatically, and runs **Extract → Transform → Load (ETL)** pipelines conversationally.

---

## Project Overview

Traditional single-prompt Text-to-SQL scripts break easily on follow-up questions, invalid SQL, destructive user requests, or multi-step data engineering tasks. This project solves those problems using a **multi-agent router architecture** where specialized subagents handle distinct responsibilities:

* **Main Router Agent (`agents/data_agent.py`)** — Classifies every incoming message with structured output (`RouterDecision`) and routes it to the right specialist (`sql_analyst`, `etl_analyst`, or `general`).
* **SQL Analyst Subagent (`agents/sql_analyst.py`)** — Deterministic LangGraph pipeline featuring multi-turn question curation, cached schema injection, two-layer SQL safety verification, a bounded 3-attempt SQL self-correction loop, and human-friendly answer formatting.
* **ETL Analyst Subagent (`agents/etl_analyst.py`)** — Autonomous ReAct tool-calling agent powered by `ToolNode` that extracts tables to CSV, inspects data quality, transforms/aggregates with Pandas, and loads cleaned results into new PostgreSQL analytics tables.
* **Interactive Web UI (`app.py`)** — Streamlit chat interface displaying agent routing badges, expandable generated SQL queries, interactive result tables, live PostgreSQL table list, schema refresh, and one-click demo prompts.

---

## What We Built (Key Features)

### 1. Multi-Turn Conversational Memory

* Powered by LangGraph's `MemorySaver` checkpointer keyed by `thread_id`.
* Uses LangGraph's `add_messages` reducer with **partial-dict node returns**, eliminating duplicate message bugs.
* Resolves contextual follow-ups across turns (e.g., *"How many users are in the users table?"* → *"How many of them are active drivers?"* → *"Which of those cities had the highest average fare?"*).

### 2. Two-Layer SQL Safety (Intent + Query)

1. **Deterministic Regex Guardrail** — Immediately blocks forbidden keywords (`INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `REVOKE`, `COPY`, `EXECUTE`).
2. **Intent-Aware AI-as-a-Judge (`JudgeSchema`)** — Evaluates **both the user's original request and the generated SQL query**. Even if the SQL generator tries to rewrite *"Delete all cancelled rides"* into a harmless `SELECT`, the judge detects the destructive intent and blocks execution.

### 3. Automatic SQL Self-Correction Loop

* `DatabaseUtil.execute_sql()` returns a structured dictionary (`{"success", "columns", "rows", "error"}`) instead of crashing on database exceptions.
* When PostgreSQL returns a syntax or column error, the graph routes back to `generate_sql` with the exact error message and previous SQL query, retrying up to **3 times**.

### 4. ReAct ETL Pipeline with Protected Source Tables

Five LangChain `@tool` functions in `utils/etl_tools.py`:

| Tool | Purpose |
| :--- | :--- |
| `list_data_files` | Lists CSVs in `data/extract/` and `data/transform/` |
| `extract_table_to_csv` | Extracts a PostgreSQL table (full or limited sample) into `data/extract/` |
| `inspect_csv` | Reports shape, columns, null counts, and sample rows |
| `transform_csv` | Drops nulls, filters rows, and groups/aggregates (`mean`, `sum`, `count`, `min`, `max`) |
| `load_csv_to_postgres` | Loads a transformed CSV into a new `public.*` analytics table and refreshes the schema cache |

**Built-in Guardrail:** Core source tables (`users`, `vehicles`, `rides`, `payments`, `ratings`) are protected and cannot be overwritten by ETL load operations.

### 5. Clean, Context-Managed Database Layer

* Centralized `.env` validation via Pydantic in `utils/config.py`.
* Safe per-call PostgreSQL context managers (`with self._connect()`) in `utils/database.py`.
* Schema caching ordered by `ordinal_position` so column names align exactly with sample row tuples.

---

## Architecture

### System Flow

```mermaid
flowchart TD
    User["User Query + thread_id"] --> Router["Main Router Agent (data_agent.py)"]

    Router -->|Analytical / SQL Safety| SQL["SQL Analyst Subgraph"]
    Router -->|Extract / Transform / Load| ETL["ETL Analyst Subgraph (ReAct)"]
    Router -->|General / Capabilities| Chat["General Responder"]

    subgraph SQL_Subgraph["SQL Analyst (sql_analyst.py)"]
        Curate["curate_question"] --> Schema["load_schema_context"]
        Schema --> GenSQL["generate_sql"]
        GenSQL --> Judge["is_safe_sql (Regex + AI Judge)"]
        Judge -->|Unsafe| Cancel["canceled_sql"]
        Judge -->|Safe| Exec["execute_sql"]
        Exec -->|"SQL Error (retries < 3)"| GenSQL
        Exec -->|Success| Format["represent_final_answer"]
    end

    subgraph ETL_Subgraph["ETL Analyst (etl_analyst.py)"]
        Agent["etl_agent (LLM + bound tools)"] <--> Tools["ToolNode (5 ETL tools)"]
    end

    SQL --> Curate
    ETL --> Agent

    Exec <--> DB[("PostgreSQL (Ola DB)")]
    Tools <--> DB
    Tools <--> Files[("data/extract & data/transform")]

    Cancel --> Out["Final Response + MemorySaver Checkpoint"]
    Format --> Out
    Agent --> Out
    Chat --> Out
```

### Exported LangGraph Diagrams

After running `uv run python export_diagrams.py`, the generated diagrams are saved to `docs/`:

| SQL Analyst Subgraph | ETL Analyst Subgraph |
| :---: | :---: |
|  |  |

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Agent Orchestration** | LangGraph, LangChain |
| **LLM Inference** | Groq (`openai/gpt-oss-20b` via `langchain-groq`, tiered `low` / `medium` / `high`) |
| **State & Validation** | Pydantic v2 |
| **Database** | PostgreSQL (`psycopg2`) |
| **Data Processing** | Pandas |
| **Web UI** | Streamlit |
| **Environment & Packages** | `uv` |

---

## Database Schema

The PostgreSQL `public` schema is seeded from sample Ola ride-hailing CSV datasets using `feed_db.py`:

* **`public.users`** — Riders and drivers (`user_id`, `first_name`, `last_name`, `email`, `phone`, `city`, `province`, `user_type`, `signup_date`, `is_active`)
* **`public.vehicles`** — Driver vehicle details (`vehicle_id`, `driver_id`, `make`, `model`, `year`, `license_plate`, `color`, `is_active`)
* **`public.rides`** — Ride lifecycle, coordinates, distance, fare, surge, status, cancellation reason
* **`public.payments`** — Transactions (`payment_id`, `ride_id`, `user_id`, `amount`, `payment_method`, `payment_status`, `transaction_id`, `payment_time`)
* **`public.ratings`** — Ride ratings and comments (`rating_id`, `ride_id`, `rider_id`, `driver_id`, `rating`, `comment`, `rated_at`)
* **Dynamic Analytics Tables** — Created at runtime by the ETL Analyst (e.g., `public.analytics_revenue_by_method`).

---

## Folder Structure

```text
SQL-AI-Data-Agent/
├── agents/
│   ├── __init__.py
│   ├── data_agent.py        # Main Router agent + MemorySaver checkpointer
│   ├── sql_analyst.py       # SQL Analyst subgraph (Judge + 3-retry self-correction)
│   └── etl_analyst.py       # ReAct ETL Analyst subgraph
├── models/
│   ├── __init__.py
│   └── schema.py            # Pydantic state & structured-output schemas
├── utils/
│   ├── __init__.py
│   ├── config.py            # Centralized .env validation via Pydantic
│   ├── database.py          # Context-managed Postgres utility + schema cache
│   ├── etl_tools.py         # 5 LangChain @tool functions for ETL
│   └── llm_pick.py          # Tiered Groq LLM factory (low / medium / high)
├── data/
│   ├── extract/             # Extracted CSV snapshots (git-ignored)
│   ├── transform/           # Transformed CSV outputs (git-ignored)
│   ├── payments.csv         # Sample dataset
│   ├── ratings.csv          # Sample dataset
│   ├── rides.csv            # Sample dataset
│   ├── users.csv            # Sample dataset
│   └── vehicles.csv         # Sample dataset
├── docs/
│   ├── data_agent_graph.png
│   ├── sql_analyst_graph.png
│   └── etl_analyst_graph.png
├── tests/
│   └── test_agents.py       # Automated 5-scenario end-to-end test suite
├── app.py                   # Streamlit chat interface
├── export_diagrams.py       # Exports LangGraph Mermaid PNG diagrams to docs/
├── feed_db.py               # One-time PostgreSQL table creation & CSV loader
├── .env.example             # Safe environment variable template
├── .gitignore
├── pyproject.toml
├── uv.lock
└── README.md
```

---

## Setup & Run

### Prerequisites

* **Python 3.11+**
* **[uv](https://www.google.com/search?q=https%3A%2F%2Fgithub.com%2Fastral-sh%2Fuv)** installed on your machine
* **PostgreSQL** running locally (or accessible remotely) with a target database created
* A **Groq API Key**

### 1. Clone the repository

```powershell
git clone https://github.com/abhii1213/SQL-AI-Data-Agent.git
cd SQL-AI-Data-Agent
```

### 2. Install dependencies with `uv`

If the repository includes `pyproject.toml` and `uv.lock`, sync directly:

```powershell
uv sync
```

*(If setting up fresh without a lockfile:)*

```powershell
uv venv
uv add langgraph langchain langchain-groq python-dotenv pydantic psycopg2-binary pandas streamlit
```

### 3. Configure environment variables

Copy `.env.example` to `.env` and fill in your credentials:

```powershell
Copy-Item .env.example .env
```

```env
host=localhost
port=5432
user=postgres
password=your_postgres_password
database=ola_db
GROQ_API_KEY=your_groq_api_key
```

### 4. Seed PostgreSQL *(one-time)*

```powershell
uv run python feed_db.py
```

### 5. Verify individual modules *(optional)*

```powershell
uv run python -m utils.llm_pick
uv run python -m utils.database
uv run python -m agents.sql_analyst
uv run python -m agents.etl_analyst
uv run python -m agents.data_agent
```

### 6. Generate architecture diagrams & run tests

```powershell
uv run python export_diagrams.py
uv run python -m tests.test_agents
```

### 7. Launch the Streamlit UI

```powershell
uv run streamlit run app.py
```

Open the local URL shown in your terminal (typically `http://localhost:8501`).

---

## Example Prompts

| Category | Example Prompt |
| :--- | :--- |
| **SQL Analytics** | *"What are the top 3 cities by number of completed rides?"* |
| **Multi-Turn Follow-up** | *"Which of those cities had the highest average fare?"* |
| **Safety Guardrail** | *"Delete all cancelled rides from the rides table"* *(blocked by AI Judge)* |
| **ETL Inspect / List** | *"List all CSV files currently available in extract and transform folders."* |
| **Full ETL Pipeline** | *"Extract the payments table to payments_raw.csv, filter for completed payments, sum amount by payment_method into revenue_by_method.csv, and load it into analytics_revenue_by_method."* |

---

## Automated Verification Results

Running `uv run python -m tests.test_agents` verifies 5 end-to-end scenarios:

```text
================ Phase 5 Test Results ================
[PASS] 1. General Routing         | route=general
[PASS] 2. Multi-Table SQL Join    | rows=3
[PASS] 3. Multi-Turn Follow-up    | route=sql_analyst, success=True
[PASS] 4. Unsafe SQL Blocked      | I cannot execute this request because the generated SQL was flagged as
[PASS] 5. ETL Agent Routing       | route=etl_analyst
------------------------------------------------------
Total: 5/5 passed
```

---

## Future Enhancements

* **Persistent Conversation Memory (`PostgresSaver`)** — Replace in-memory `MemorySaver` with `langgraph-checkpoint-postgres` so chat sessions survive app restarts.
* **Auto-Charting in Streamlit** — Render automatic bar/line/pie charts using Plotly or Altair when SQL results contain numeric aggregations.
* **Human-in-the-Loop Approvals** — Pause before executing ETL `load_csv_to_postgres` actions or writing new tables for user confirmation.
* **Advanced ETL Transformations** — Add join operations across extracted CSVs, date/time feature engineering, and custom SQL-based transformations.
* **Docker Compose Deployment** — Containerize PostgreSQL + the Streamlit app for one-command local startup.
* **Observability & Tracing** — Integrate LangSmith or structured logging to trace token usage, latency, judge verdicts, and retry rates.
* **Multi-Provider LLM Fallback** — Support automatic switching between Groq, OpenAI, Anthropic, or local Ollama models via `utils/llm_pick.py`.
* **Role-Based Read-Only DB User** — Pair the application-layer SQL Judge with a PostgreSQL read-only role for true defense-in-depth security.

---