from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from agents.etl_analyst import etl_analyst
from agents.sql_analyst import sql_analyst
from models.schema import DataAgentState, RouterDecision
from utils.llm_pick import pick_llm

# -------------------------------------- Graph Nodes --------------------------------------


def router_node(state: DataAgentState) -> dict:
    # 1. Grab the last 6 messages and format them as readable lines
    history_lines = []
    for msg in state.messages[-6:]:
        history_lines.append(f"{msg.type}: {msg.content}")

    if len(history_lines) > 0:
        recent_history = "\n".join(history_lines)
    else:
        recent_history = "None"

    # 2. Load the fast/low-tier LLM and force it to return a RouterDecision object
    base_llm = pick_llm("low")
    llm_router = base_llm.with_structured_output(RouterDecision)

    # 3. Build the classification prompt with routing rules and recent context
    prompt = f"""You are the Main Router for the Ola AI Data Assistant.
    Choose the single best route for the user's latest message:

    1. 'sql_analyst':
   - Any question asking to query, count, aggregate, filter, rank, or analyze data from the PostgreSQL database (including follow-up questions referring to earlier SQL results like "how many of them...").
   - Also route any database modification/deletion requests (e.g., DELETE, DROP, UPDATE) here so the SQL Security Judge can inspect and block them.

    2. 'etl_analyst':
   - Any request to extract tables to CSV, inspect CSV files, transform/clean/aggregate files in data/extract or data/transform, list data files, or load a transformed CSV into a new PostgreSQL analytics table.

    3. 'general':
   - Greetings, questions about what this assistant can do, or general conversation that does not require querying the database or running ETL tools.

    Conversation History:
    {recent_history}

    Latest User Message:
    {state.user_question}"""

    # 4. Ask the LLM to classify the request into 'sql_analyst', 'etl_analyst', or 'general'
    decision = llm_router.invoke(prompt)

    # 5. Save the chosen route and reset old SQL fields so previous turns don't leak over
    return {
        "route": decision.route,
        "route_reason": decision.reason,
        "generated_sql_query": "",
        "sql_execution_result": {},
    }


def call_sql_analyst(state: DataAgentState) -> dict:
    # 1. Prepare the input state for the SQL Analyst subgraph (latest question + last 6 messages)
    subgraph_input = {
        "user_question": state.user_question,
        "messages": state.messages[-6:],
    }

    # 2. Run the SQL Analyst subgraph and get its final state back
    result = sql_analyst.invoke(subgraph_input)

    # 3. Extract the final answer, generated SQL query, and execution result safely
    answer = result["final_answer"]
    sql_query = result.get("generated_sql_query", "")
    exec_result = result.get("execution_result", {})

    # 4. Save the turn's question and AI answer into the main Router's message history
    turn_messages = [
        HumanMessage(content=state.user_question),
        AIMessage(content=answer),
    ]

    # 5. Return all updates back to DataAgentState
    return {
        "final_answer": answer,
        "generated_sql_query": sql_query,
        "sql_execution_result": exec_result,
        "messages": turn_messages,
    }



def call_etl_analyst(state: DataAgentState) -> dict:
    # 1. Prepare the input dictionary with the user's ETL instruction
    subgraph_input = {
        "user_question": state.user_question,
    }

    # 2. Run the ETL Analyst subgraph and wait for it to finish all tool steps
    result = etl_analyst.invoke(subgraph_input)

    # 3. Extract the final summary written by the ETL agent
    answer = result["final_answer"]

    # 4. Save this turn's question and final summary into the main Router's chat history
    turn_messages = [
        HumanMessage(content=state.user_question),
        AIMessage(content=answer),
    ]

    # 5. Return the final answer and updated messages back to DataAgentState
    return {
        "final_answer": answer,
        "messages": turn_messages,
    }



def general_responder(state: DataAgentState) -> dict:
    # 1. Collect the last 6 messages and format them as readable lines
    history_lines = []
    for msg in state.messages[-6:]:
        history_lines.append(f"{msg.type}: {msg.content}")

    if len(history_lines) > 0:
        recent_history = "\n".join(history_lines)
    else:
        recent_history = "None"

    # 2. Load the fast/low-tier LLM for general conversation
    llm = pick_llm("low")

    # 3. Build the prompt with assistant capabilities, chat history, and user message
    prompt = f"""You are the Ola AI Data Assistant.
    You help users with two things on the Ola ride-hailing PostgreSQL database (tables: users, vehicles, rides, payments, ratings, plus any loaded analytics tables):
    1. SQL Analytics: answering business questions with safe, read-only PostgreSQL queries.
    2. ETL Pipelines: extracting tables to CSV, transforming/cleaning data with pandas, and loading results into new analytics tables.

    Respond concisely and helpfully to the user's message.

    Conversation History:
    {recent_history}

    User Message:
    {state.user_question}"""

    # 4. Call the LLM and clean extra spaces from its reply
    response = llm.invoke(prompt)
    answer = response.content.strip()

    # 5. Save this turn's user message and AI reply into the Router's chat history
    turn_messages = [
        HumanMessage(content=state.user_question),
        AIMessage(content=answer),
    ]

    # 6. Return the final answer and updated messages back to DataAgentState
    return {
        "final_answer": answer,
        "messages": turn_messages,
    }



# -------------------------------------- Routing Logic --------------------------------------


def route_to_agent(state: DataAgentState) -> str:
    return state.route


# -------------------------------------- Graph Builder --------------------------------------


def build_data_agent_graph():
    graph = StateGraph(DataAgentState)

    graph.add_node("router", router_node)
    graph.add_node("sql_analyst", call_sql_analyst)
    graph.add_node("etl_analyst", call_etl_analyst)
    graph.add_node("general", general_responder)

    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router",
        route_to_agent,
        {
            "sql_analyst": "sql_analyst",
            "etl_analyst": "etl_analyst",
            "general": "general",
        },
    )
    graph.add_edge("sql_analyst", END)
    graph.add_edge("etl_analyst", END)
    graph.add_edge("general", END)
    return graph


# Main compiled agent with multi-turn memory
memory = MemorySaver()
data_agent = build_data_agent_graph().compile(checkpointer=memory)


# if __name__ == "__main__":

#     data_agent_flow_graph = data_agent.get_graph().draw_mermaid_png()
#     with open("data_agent_graph.png", "wb") as f:
#         f.write(data_agent_flow_graph)

#     config = {"configurable": {"thread_id": "phase4_demo"}}

#     turns = [
#         "Hi! What can you help me with?",
#         "Which payment method generated the highest total revenue in analytics_revenue_by_method?",
#         "And which one generated the lowest?",
#         "List the CSV files currently available in extract and transform folders.",
#     ]

#     for i, q in enumerate(turns, start=1):
#         print(f"\n================ Turn {i}: {q} ================")
#         res = data_agent.invoke({"user_question": q}, config=config)
#         print(f"Route: {res['route']} ({res['route_reason']})")
#         if res["generated_sql_query"]:
#             print(f"SQL: {res['generated_sql_query']}")
#         print(f"Answer: {res['final_answer']}")
