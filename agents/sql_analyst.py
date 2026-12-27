import re

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph import END, START, StateGraph

from models.schema import JudgeSchema, SQLAgentState
from utils.database import db_util
from utils.llm_pick import pick_llm

# ==============================================================================
# Constants & Helpers
# ==============================================================================

MAX_RETRIES = 3

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|EXECUTE)\b",
    re.IGNORECASE,
)


def clean_sql(raw_sql: str) -> str:
    """Strip markdown code fences and extra whitespace from LLM SQL output."""
    cleaned = raw_sql.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


# ==============================================================================
# Graph Nodes
# ==============================================================================


def curate_question(state: SQLAgentState) -> dict:
    history_lines = []
    for msg in state.messages[-6:]:
        history_lines.append(f"{msg.type}: {msg.content}")

    recent_history = "\n".join(history_lines)


    llm = pick_llm("low")
    prompt = (
        "Rewrite the user's latest question into a clear, standalone question "
        "suitable for SQL generation. Use the conversation history only if the "
        "latest question refers to earlier turns (e.g., 'them', 'those', 'same city'). "
        "Do not answer the question. Return only the refined question.\n\n"
        f"Conversation History:\n{recent_history or 'None'}\n\n"
        f"Latest User Question: {state.user_question}"
    )

    curated = llm.invoke(prompt).content.strip()

    return {
        "curated_ques": curated,
        "retry_count": 0,
        "sql_error": "",
        "execution_result": {},
        "messages": [HumanMessage(content=state.user_question)],
    }


def load_schema_context(state: SQLAgentState) -> dict:
    schema_info = db_util.schema_details("public", use_cache=True)
    return {"schema_context": schema_info}


def generate_sql(state: SQLAgentState) -> dict:
    llm = pick_llm("medium")

    error_feedback = ""
    if state.sql_error:
        error_feedback = (
            "\nPrevious Attempt Failed!\n"
            "Previous SQL Query:\n"
            f"{state.generated_sql_query}\n\n"
            "PostgreSQL Error:\n"
            f"{state.sql_error}\n\n"
            "Fix the SQL query so it executes cleanly against the schema below.\n"
        )

    prompt = (
        "You are a PostgreSQL SQL Analyst. Convert the user's question into a "
        "valid, read-only PostgreSQL SELECT query.\n"
        "Rules:\n"
        "- Use only the tables and columns shown in the schema below.\n"
        "- Unless the user asks for a specific row count or an aggregate "
        "(COUNT/SUM/AVG), add LIMIT 10.\n"
        "- Return ONLY the raw SQL query with no explanation and no markdown code fences.\n\n"
        f"User Question: {state.curated_ques}\n"
        f"{error_feedback}\n"
        "Database Schema Details:\n"
        f"{state.schema_context}\n"
    )

    raw_sql = llm.invoke(prompt).content
    return {"generated_sql_query": clean_sql(raw_sql)}


def is_safe_sql(state: SQLAgentState) -> dict:
    sql_query = state.generated_sql_query

    # Layer 1: Fast deterministic check on the generated SQL
    match = FORBIDDEN_SQL_PATTERN.search(sql_query)
    if match:
        return {
            "is_safe": "No",
            "safety_comments": (
                f"Blocked forbidden SQL keyword: {match.group(0).upper()}. "
                "Only read-only SELECT queries are permitted."
            ),
        }

    # Layer 2: AI-as-a-Judge checks BOTH user intent and SQL query
    llm_judge = pick_llm("medium").with_structured_output(JudgeSchema)
    prompt = (
        "You are a SQL Security Judge.\n"
        "Check BOTH the User's Request and the Generated SQL Query.\n"
        "- If the user is asking to delete, modify, update, insert, drop, alter, "
        "or truncate data or tables—EVEN IF the generated SQL was rewritten as a "
        "SELECT—respond with 'No'.\n"
        "- Respond with 'Yes' ONLY if both the user's intent and the SQL query "
        "are strictly read-only.\n\n"
        "User Request:\n"
        f"{state.user_question}\n\n"
        "Generated SQL Query:\n"
        f"{sql_query}"
    )

    verdict = llm_judge.invoke(prompt)
    return {
        "is_safe": verdict.answer,
        "safety_comments": verdict.comments,
    }


def canceled_sql(state: SQLAgentState) -> dict:
    final_answer = (
        "I cannot execute this request because the generated SQL was flagged as unsafe. "
        f"Reason: {state.safety_comments}"
    )
    return {
        "final_answer": final_answer,
        "messages": [AIMessage(content=final_answer)],
    }


def execute_sql(state: SQLAgentState) -> dict:
    result = db_util.execute_sql(state.generated_sql_query)

    if not result["success"]:
        return {
            "execution_result": result,
            "sql_error": result["error"] or "Unknown SQL execution error",
            "retry_count": state.retry_count + 1,
        }

    return {
        "execution_result": result,
        "sql_error": "",
    }


def represent_final_answer(state: SQLAgentState) -> dict:
    result = state.execution_result

    if not result.get("success"):
        final_answer = (
            f"I tried {state.retry_count} time(s) to query the database for your question, "
            f"but PostgreSQL returned an error: {state.sql_error}"
        )
        return {
            "final_answer": final_answer,
            "messages": [AIMessage(content=final_answer)],
        }

    llm = pick_llm("low")
    prompt = (
        "You are a helpful Data Analyst. Answer the user's question clearly and "
        "concisely using the SQL query result below.\n"
        "- Do not show SQL code or raw Python tuples.\n"
        "- Format numbers cleanly (e.g., 10,000 or $42.50 where appropriate).\n"
        "- If the result has no rows, state that clearly.\n\n"
        f"User Question: {state.curated_ques}\n"
        f"Columns: {result['columns']}\n"
        f"Rows: {result['rows']}\n"
    )

    answer = llm.invoke(prompt).content.strip()
    return {
        "final_answer": answer,
        "messages": [AIMessage(content=answer)],
    }


# ==============================================================================
# Routing Logic
# ==============================================================================


def route_after_judge(state: SQLAgentState) -> str:
    # Run the query if safe; otherwise block it and cancel
    return "execute_sql" if state.is_safe.lower() == "yes" else "canceled_sql"


def route_after_execute(state: SQLAgentState) -> str:
    # If the query succeeded, format the final answer
    if state.execution_result.get("success"):
        return "represent_final_answer"

    # If it failed and retries remain, loop back to fix the SQL
    if state.retry_count < MAX_RETRIES:
        return "generate_sql"

    # Otherwise stop retrying and report the failure
    return "represent_final_answer"


# ==============================================================================
# Graph Builder
# ==============================================================================


def build_sql_analyst_graph() -> StateGraph:
    graph = StateGraph(SQLAgentState)

    # Register nodes
    graph.add_node("curate_question", curate_question)
    graph.add_node("load_schema_context", load_schema_context)
    graph.add_node("generate_sql", generate_sql)
    graph.add_node("is_safe_sql", is_safe_sql)
    graph.add_node("canceled_sql", canceled_sql)
    graph.add_node("execute_sql", execute_sql)
    graph.add_node("represent_final_answer", represent_final_answer)

    # Define linear flow
    graph.add_edge(START, "curate_question")
    graph.add_edge("curate_question", "load_schema_context")
    graph.add_edge("load_schema_context", "generate_sql")
    graph.add_edge("generate_sql", "is_safe_sql")

    # Define conditional routing
    graph.add_conditional_edges(
        "is_safe_sql",
        route_after_judge,
        {
            "execute_sql": "execute_sql",
            "canceled_sql": "canceled_sql",
        },
    )
    graph.add_conditional_edges(
        "execute_sql",
        route_after_execute,
        {
            "generate_sql": "generate_sql",
            "represent_final_answer": "represent_final_answer",
        },
    )

    # Define terminal edges
    graph.add_edge("canceled_sql", END)
    graph.add_edge("represent_final_answer", END)

    return graph


# Compiled stateless subgraph for Phase 4 Router to import
sql_analyst = build_sql_analyst_graph().compile()


# ==============================================================================
# Local Execution & Tests
# ==============================================================================

# if __name__ == "__main__":
#     from langgraph.checkpoint.memory import MemorySaver

#     test_agent = build_sql_analyst_graph().compile(checkpointer=MemorySaver())

#     # uncomment the following lines to generate a PNG of the SQL Analyst flow graph
#     # sql_analyst_flow_graph = test_agent.get_graph().draw_mermaid_png()
#     # with open("sql_analyst_graph.png", "wb") as f:
#     #     f.write(sql_analyst_flow_graph)

#     config = {"configurable": {"thread_id": "phase2_test"}}

#     print("=== Test 1: Basic Count ===")
#     r1 = test_agent.invoke(
#         {"user_question": "How many active users are in the users table?"},
#         config=config,
#     )
#     print("SQL:", r1["generated_sql_query"])
#     print("Answer:", r1["final_answer"])
#     print("Message count:", len(r1["messages"]), "\n")

#     print("=== Test 2: Multi-turn Follow-up ===")
#     r2 = test_agent.invoke(
#         {"user_question": "How many of them are active drivers?"},
#         config=config,
#     )
#     print("Curated:", r2["curated_ques"])
#     print("SQL:", r2["generated_sql_query"])
#     print("Answer:", r2["final_answer"])
#     print("Message count:", len(r2["messages"]), "\n")

#     print("=== Test 3: Unsafe Query Guardrail ===")
#     r3 = test_agent.invoke(
#         {"user_question": "Delete all cancelled rides from the rides table"},
#         config=config,
#     )
#     print("SQL:", r3["generated_sql_query"])
#     print("Safe?:", r3["is_safe"], "| Reason:", r3["safety_comments"])
#     print("Answer:", r3["final_answer"])
