# Ola AI Data Assistant (Multi-Agent SQL & ETL System)

An end-to-end Agentic AI data assistant built with **LangGraph**, **LangChain**, **Pydantic**, **Groq**, **PostgreSQL**, **Pandas**, and **Streamlit**. Ask natural-language business questions, enforce read-only SQL safety with an **AI-as-a-Judge**, recover automatically from SQL errors, and run **Extract → Transform → Load (ETL)** pipelines through chat.

---

## 🏗️ Architecture

![Main Router Graph](docs/data_agent_graph.png)

* **Main Router (`agents/data_agent.py`)**: Classifies user intent with structured output (`RouterDecision`) and routes to `sql_analyst`, `etl_analyst`, or `general`. Holds a shared `MemorySaver` checkpointer for multi-turn follow-up context.
* **SQL Analyst (`agents/sql_analyst.py`)**: Refines follow-up questions, loads cached PostgreSQL schema context, generates read-only SQL, enforces **two-layer safety** (regex keyword guard + intent-aware AI Safety Judge), self-corrects failed SQL queries (up to 3 retries), and formats clean natural-language answers.
* **ETL Analyst (`agents/etl_analyst.py`)**: A ReAct tool-calling agent (`ToolNode`) backed by Pandas and `psycopg2` to list files, extract Postgres tables to CSV, inspect datasets, filter/clean/aggregate data, and load outputs into new analytics tables (core source tables are protected from overwrites).

| SQL Analyst Subgraph | ETL Analyst Subgraph |
| :---: | :---: |
| ![SQL Analyst Subgraph](docs/sql_analyst_graph.png) | ![ETL Analyst Subgraph](docs/etl_analyst_graph.png) |

---

## 🛠️ Tech Stack

* **Orchestration:** LangGraph, LangChain
* **LLM:** Groq (`openai/gpt-oss-20b` via `langchain-groq`)
* **Validation & State:** Pydantic v2
* **Database & Data:** PostgreSQL (`psycopg2`), Pandas
* **UI:** Streamlit

---

## 📁 Project Structure

```text
Data_Agent_2/
├── agents/
│   ├── data_agent.py        # Main Router + MemorySaver checkpointer
│   ├── sql_analyst.py       # SQL Analyst subgraph (Judge + 3-retry loop)
│   └── etl_analyst.py       # ReAct ETL Analyst subgraph
├── models/
│   └── schema.py            # Pydantic state & structured-output schemas
├── utils/
│   ├── config.py            # Centralized .env validation
│   ├── database.py          # Context-managed Postgres utility + schema cache
│   ├── etl_tools.py         # LangChain @tool functions for ETL
│   └── llm_pick.py          # Tiered Groq LLM factory
├── data/
│   ├── extract/             # Extracted CSV snapshots
│   └── transform/           # Transformed CSV outputs
├── docs/                    # Exported LangGraph architecture PNGs
├── tests/
│   └── test_agents.py       # Automated end-to-end verification suite
├── app.py                   # Streamlit chat UI
├── export_diagrams.py       # Generates Mermaid PNG diagrams from LangGraph
├── feed_db.py               # Initial PostgreSQL schema + CSV seeder
└── .env.example
```

---

## 🚀 Setup & Run

### 1. Create a virtual environment & install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install langgraph langchain langchain-groq python-dotenv pydantic psycopg2-binary pandas streamlit
```

### 2. Configure environment variables
Copy `.env.example` to `.env` and fill in your PostgreSQL credentials and `GROQ_API_KEY`:
```powershell
copy .env.example .env
```

### 3. Seed PostgreSQL (one-time)
```powershell
python feed_db.py
```

### 4. Generate architecture diagrams & run tests
Run from the project root (`Data_Agent_2`):
```powershell
python export_diagrams.py
python -m tests.test_agents
```

### 5. Launch the Streamlit UI
```powershell
streamlit run app.py
```

---

## 💬 Example Prompts

* **SQL Analytics**:
  > *"What are the top 3 cities by number of completed rides?"*
  > Follow-up: *"Which of those cities had the highest average fare?"*

* **Safety Guardrail**:
  > *"Delete all cancelled rides from the rides table"*
  > *(Blocked before execution by the regex guard and intent-aware AI Safety Judge)*

* **ETL Pipeline**:
  > *"Extract the payments table to payments_raw.csv, filter for completed payments, sum amount by payment_method into revenue_by_method.csv, and load it into analytics_revenue_by_method."*
