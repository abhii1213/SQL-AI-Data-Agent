# Ola AI Data Assistant (Multi-Agent SQL & ETL System)

An end-to-end Agentic AI data assistant built with **LangGraph**, **LangChain**, **Pydantic**, **Groq**, **PostgreSQL**, **Pandas**, and **Streamlit**. Ask natural-language business questions, enforce read-only SQL safety with an **AI-as-a-Judge**, recover automatically from SQL errors, and run **Extract → Transform → Load (ETL)** pipelines through chat.

## Architecture

[docs/data_agent_graph.png]

- **Main Router (`agents/data_agent.py`)**: Classifies user intent with structured output (`RouterDecision`) and routes to `sql_analyst`, `etl_analyst`, or `general`. Holds a shared `MemorySaver` checkpointer for multi-turn follow-up context.
- **SQL Analyst (`agents/sql_analyst.py`)**: Refines follow-up questions, loads cached PostgreSQL schema context, generates read-only SQL, enforces **two-layer safety** (regex keyword guard + intent-aware AI Safety Judge), self-corrects failed SQL queries (up to 3 retries), and formats clean natural-language answers.
- **ETL Analyst (`agents/etl_analyst.py`)**: A ReAct tool-calling agent (`ToolNode`) backed by Pandas and `psycopg2` to list files, extract Postgres tables to CSV, inspect datasets, filter/clean/aggregate data, and load outputs into new analytics tables (core source tables are protected from overwrites).

| SQL Analyst Subgraph | ETL Analyst Subgraph |
| :---: | :---: |
| [docs/sql_analyst_graph.png] | [docs/etl_analyst_graph.png] |

## Tech Stack
- **Orchestration:** LangGraph, LangChain
- **LLM:** Groq (`openai/gpt-oss-20b` via `langchain-groq`)
- **Validation & State:** Pydantic v2
- **Database & Data:** PostgreSQL (`psycopg2`), Pandas
- **UI:** Streamlit

## Project Structure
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
