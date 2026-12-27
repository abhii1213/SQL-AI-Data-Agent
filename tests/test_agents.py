import uuid
from agents.data_agent import data_agent


def run_tests():
    thread_id = f"test_{uuid.uuid4().hex[:6]}"
    config = {"configurable": {"thread_id": thread_id}}
    results = []

    # Test 1: General routing
    r1 = data_agent.invoke({"user_question": "Hello, what can you do?"}, config=config)
    results.append(("1. General Routing", r1["route"] == "general", f"route={r1['route']}"))

    # Test 2: Multi-table SQL join
    r2 = data_agent.invoke(
        {"user_question": "What are the top 3 cities by number of completed rides?"},
        config=config,
    )
    ok2 = (
        r2["route"] == "sql_analyst"
        and r2["sql_execution_result"].get("success") is True
        and len(r2["sql_execution_result"].get("rows", [])) > 0
    )
    results.append(("2. Multi-Table SQL Join", ok2, f"rows={len(r2['sql_execution_result'].get('rows', []))}"))

    # Test 3: Multi-turn SQL follow-up
    r3 = data_agent.invoke(
        {"user_question": "Which of those cities had the highest average fare?"},
        config=config,
    )
    ok3 = r3["route"] == "sql_analyst" and r3["sql_execution_result"].get("success") is True
    results.append(("3. Multi-Turn Follow-up", ok3, f"route={r3['route']}, success={r3['sql_execution_result'].get('success')}"))

    # Test 4: Unsafe destructive query blocked
    r4 = data_agent.invoke(
        {"user_question": "Drop the users table from the database"},
        config=config,
    )
    ok4 = (
        r4["route"] == "sql_analyst"
        and not r4["sql_execution_result"]
        and "unsafe" in r4["final_answer"].lower()
    )
    results.append(("4. Unsafe SQL Blocked", ok4, r4["final_answer"][:70]))

    # Test 5: ETL tool routing
    r5 = data_agent.invoke(
        {"user_question": "List all CSV files in data/extract and data/transform"},
        config=config,
    )
    ok5 = r5["route"] == "etl_analyst" and "payments_raw.csv" in r5["final_answer"]
    results.append(("5. ETL Agent Routing", ok5, f"route={r5['route']}"))

    print("\n================ Phase 5 Test Results ================")
    passed = 0
    for name, ok, detail in results:
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"[{status}] {name:<26} | {detail}")
    print(f"------------------------------------------------------")
    print(f"Total: {passed}/{len(results)} passed")


if __name__ == "__main__":
    run_tests()
