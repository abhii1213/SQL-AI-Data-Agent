from pathlib import Path
from agents.data_agent import data_agent
from agents.etl_analyst import etl_analyst
from agents.sql_analyst import sql_analyst

DOCS_DIR = Path("docs")
DOCS_DIR.mkdir(exist_ok=True)

graphs = {
    "data_agent_graph.png": data_agent,
    "sql_analyst_graph.png": sql_analyst,
    "etl_analyst_graph.png": etl_analyst,
}

for filename, compiled_graph in graphs.items():
    out_path = DOCS_DIR / filename
    png_bytes = compiled_graph.get_graph().draw_mermaid_png()
    out_path.write_bytes(png_bytes)
    print(f"Saved {out_path}")
