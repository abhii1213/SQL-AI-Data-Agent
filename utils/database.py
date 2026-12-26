from typing import Any
import psycopg2
from psycopg2 import sql
from utils.config import DBConfig, settings


class DatabaseUtil:
    def __init__(self, db_config: DBConfig | None = None):
        self.db_config = (db_config or settings.db).model_dump()
        self._schema_cache: dict[str, str] = {}

    def _connect(self):
        return psycopg2.connect(**self.db_config)

    def schema_details(self, schema_name: str = "public", use_cache: bool = True) -> str:
        """Fetch table names, ordered columns/types, and 5 sample rows per table."""
        if use_cache and schema_name in self._schema_cache:
            return self._schema_cache[schema_name]

        lines = [f"Database Schema: {schema_name}\n"]

        with self._connect() as conn, conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = %s AND table_type = 'BASE TABLE'
                ORDER BY table_name;
                """,
                (schema_name,),
            )
            tables = [row[0] for row in cursor.fetchall()]

            for table_name in tables:
                lines.append(f"\nTable: {schema_name}.{table_name}")

                cursor.execute(
                    """
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position;
                    """,
                    (schema_name, table_name),
                )
                for col_name, data_type in cursor.fetchall():
                    lines.append(f"  Column: {col_name} ({data_type})")

                sample_query = sql.SQL("SELECT * FROM {}.{} LIMIT 5;").format(
                    sql.Identifier(schema_name),
                    sql.Identifier(table_name),
                )
                cursor.execute(sample_query)
                sample_rows = cursor.fetchall()
                lines.append("  Sample Data:")
                for row in sample_rows:
                    lines.append(f"    {row}")

        schema_text = "\n".join(lines)
        self._schema_cache[schema_name] = schema_text
        return schema_text

    def execute_sql(self, query: str) -> dict[str, Any]:
        """Execute a read-only SQL query and return a structured result dict."""
        try:
            with self._connect() as conn, conn.cursor() as cursor:
                cursor.execute(query)
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                rows = cursor.fetchall() if cursor.description else []
                return {
                    "success": True,
                    "columns": columns,
                    "rows": rows,
                    "error": None,
                }
        except Exception as e:
            return {
                "success": False,
                "columns": [],
                "rows": [],
                "error": str(e),
            }


# Shared instance for all agents to reuse the cached schema
db_util = DatabaseUtil()


if __name__ == "__main__":
    print("--- Testing PostgreSQL Connection & Schema ---")
    schema = db_util.schema_details("public")
    print(schema[:600], "\n... [truncated]\n")

    print("--- Testing execute_sql ---")
    res = db_util.execute_sql("SELECT COUNT(*) AS total_users FROM public.users;")
    print("Valid query:", res)

    bad_res = db_util.execute_sql("SELECT * FROM public.non_existent_table;")
    print("Error handling:", bad_res)
