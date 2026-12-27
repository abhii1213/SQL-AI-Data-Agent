from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from models.schema import ETLAgentState
from utils.etl_tools import ETL_TOOLS
from utils.llm_pick import pick_llm

ETL_SYSTEM_PROMPT = """You are an expert ETL Data Engineer working on the Ola PostgreSQL database.
Available source tables in PostgreSQL: users, vehicles, rides, payments, ratings.
You have tools to list files, extract Postgres tables to data/extract/, inspect CSVs, transform CSVs into data/transform/, and load transformed CSVs into new Postgres analytics tables.

Rules:
- Execute the user's ETL request step by step using your tools.
- Never invent file paths, column names, or row counts—only report exact numbers returned by the tools.
- When all requested ETL steps are complete, respond with a clear, concise summary of what was extracted, transformed, and/or loaded."""


def prepare_etl_input(state: ETLAgentState) -> dict:
    """Seed the ReAct loop with the latest user instruction."""
    # 1. Wrap the user's plain text question into a LangChain HumanMessage object
    user_message = HumanMessage(content=state.user_question)

    # 2. Return it inside a list so LangGraph adds it to state.messages
    return {"messages": [user_message]}



def etl_agent_node(state: ETLAgentState) -> dict:
    # 1. Load the high-tier LLM and attach all ETL tools so it can call them
    base_llm = pick_llm("high")
    llm_with_tools = base_llm.bind_tools(ETL_TOOLS)

    # 2. Build the full message list starting with the system instructions
    messages_to_send = [SystemMessage(content=ETL_SYSTEM_PROMPT)]
    for msg in state.messages:
        messages_to_send.append(msg)

    # 3. Ask the LLM to decide the next tool call or write the final summary
    response = llm_with_tools.invoke(messages_to_send)

    # 4. Save the LLM's reply into state history
    updates: dict = {"messages": [response]}

    # 5. If the LLM did not request any more tools, save its text as the final answer
    if not response.tool_calls:
        updates["final_answer"] = response.content.strip()

    return updates



def build_etl_analyst_graph():
    graph = StateGraph(ETLAgentState)

    graph.add_node("prepare_etl_input", prepare_etl_input)
    graph.add_node("etl_agent", etl_agent_node)
    graph.add_node("tools", ToolNode(ETL_TOOLS))

    graph.add_edge(START, "prepare_etl_input")
    graph.add_edge("prepare_etl_input", "etl_agent")
    graph.add_conditional_edges(
        "etl_agent",
        tools_condition,
        {"tools": "tools", END: END},
    )
    graph.add_edge("tools", "etl_agent")
    return graph


# Compiled stateless subgraph for Phase 4 Router to import
etl_analyst = build_etl_analyst_graph().compile()


# if __name__ == "__main__":

#     # uncomment the following lines to generate a PNG of the ETL Analyst flow graph
#     # etl_analyst_flow_graph = etl_analyst.get_graph().draw_mermaid_png()
#     # with open("etl_analyst_graph.png", "wb") as f:
#     #     f.write(etl_analyst_flow_graph)

#     print("=== Test: End-to-End Extract -> Transform -> Load ===")
#     prompt = (
#     "Extract the users table to users_backup.csv, filter for active users only into "
#     "active_users.csv, and load active_users.csv directly back into a new active_users postgres table."
#     )


#     result = etl_analyst.invoke({"user_question": prompt})
#     print("\nFinal ETL Summary:\n", result["final_answer"])
