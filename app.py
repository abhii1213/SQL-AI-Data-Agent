import uuid
import pandas as pd
import streamlit as st
from agents.data_agent import data_agent
from utils.database import db_util

st.set_page_config(
    page_title="Ola AI Data Assistant",
    page_icon="🚕",
    layout="wide",
)

ROUTE_BADGES = {
    "sql_analyst": "🗄️ SQL Analyst",
    "etl_analyst": "⚙️ ETL Analyst",
    "general": "💬 General Assistant",
}

SAMPLE_PROMPTS = [
    "Top 5 cities by total completed ride revenue",
    "How many active drivers vs riders are in the users table?",
    "Delete all cancelled rides from the rides table",
    "List all CSV files in extract and transform folders",
    "Extract ratings to ratings_sample.csv (limit 500) and inspect it",
]


def get_table_names(refresh: bool = False) -> list[str]:
    schema_text = db_util.schema_details("public", use_cache=not refresh)
    return [
        line.replace("Table: ", "").strip()
        for line in schema_text.splitlines()
        if line.startswith("Table: ")
    ]


# -------------------------------------- Session State --------------------------------------

if "thread_id" not in st.session_state:
    st.session_state.thread_id = f"session_{uuid.uuid4().hex[:8]}"
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "pending_prompt" not in st.session_state:
    st.session_state.pending_prompt = None

# -------------------------------------- Sidebar --------------------------------------

with st.sidebar:
    st.title("🚕 Ola AI Data Agent")
    st.caption(f"Session ID: `{st.session_state.thread_id}`")

    col1, col2 = st.columns(2)
    if col1.button("🔄 New Chat", use_container_width=True):
        st.session_state.thread_id = f"session_{uuid.uuid4().hex[:8]}"
        st.session_state.chat_history = []
        st.rerun()

    refresh_schema = col2.button("♻️ Schema", use_container_width=True)

    st.subheader("PostgreSQL Tables")
    try:
        tables = get_table_names(refresh=refresh_schema)
        for tbl in tables:
            st.markdown(f"- `{tbl}`")
    except Exception as e:
        st.error(f"DB connection error: {e}")

    st.subheader("Quick Demo Prompts")
    for sample in SAMPLE_PROMPTS:
        if st.button(sample, use_container_width=True):
            st.session_state.pending_prompt = sample

# -------------------------------------- Chat Rendering --------------------------------------

st.header("Ola AI Data Assistant")
st.caption("Multi-Agent LangGraph System • Router + SQL Analyst (with AI Judge & Self-Correction) + ReAct ETL Analyst")


def render_assistant_entry(entry: dict):
    badge = ROUTE_BADGES.get(entry.get("route", "general"), "🤖 Assistant")
    reason = entry.get("route_reason", "")
    st.caption(f"**{badge}**" + (f" — {reason}" if reason else ""))
    st.markdown(entry["content"])

    sql_query = entry.get("generated_sql_query")
    if sql_query:
        with st.expander("View Generated SQL"):
            st.code(sql_query, language="sql")

    exec_res = entry.get("sql_execution_result") or {}
    if exec_res.get("success") and exec_res.get("rows"):
        with st.expander(f"View Query Result ({len(exec_res['rows'])} row(s))"):
            df = pd.DataFrame(exec_res["rows"], columns=exec_res["columns"])
            st.dataframe(df, use_container_width=True)


for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            render_assistant_entry(msg)

# -------------------------------------- Handle New Input --------------------------------------

typed_prompt = st.chat_input("Ask a SQL analytics question or request an ETL pipeline...")
user_prompt = typed_prompt or st.session_state.pending_prompt
st.session_state.pending_prompt = None

if user_prompt:
    st.session_state.chat_history.append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Routing and running agent..."):
            config = {"configurable": {"thread_id": st.session_state.thread_id}}
            response = data_agent.invoke({"user_question": user_prompt}, config=config)

            assistant_entry = {
                "role": "assistant",
                "content": response["final_answer"],
                "route": response.get("route", "general"),
                "route_reason": response.get("route_reason", ""),
                "generated_sql_query": response.get("generated_sql_query", ""),
                "sql_execution_result": response.get("sql_execution_result", {}),
            }
            render_assistant_entry(assistant_entry)
            st.session_state.chat_history.append(assistant_entry)
