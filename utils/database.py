from typing import Any, Optional
import psycopg2
from psycopg2 import sql
from utils.config import DBConfig, settings


class DatabaseUtil:
    def __init__(self, db_config: Optional[DBConfig] = None):
        # Pick the passed config, or fall back to the default settings
        if db_config is not None:
            config_to_use = db_config
        else:
            config_to_use = settings.db

        # Convert the config object into a regular dictionary
        self.db_config = config_to_use.model_dump()

        # Store fetched schemas here so we don't query the DB every time
        self._schema_cache: dict[str, str] = {}

    def _connect(self):
        # Connect to PostgreSQL using our config dictionary
        return psycopg2.connect(**self.db_config)

    def schema_details(self, schema_name: str = "public", use_cache: bool = True) -> str:
        """Fetch table names, column names/types, and 5 sample rows per table."""
        # 1. If we already saved this schema in cache, return it right away
        if use_cache and schema_name in self._schema_cache:
            return self._schema_cache[schema_name]

        lines = [f"Database Schema: {schema_name}\n"]

        # 2. Open a connection and a cursor to run queries
        conn = self._connect()
        try:
            cursor = conn.cursor()

            # Get all table names in the schema
            cursor.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = %s AND table_type = 'BASE TABLE'
                ORDER BY table_name;
                """,
                (schema_name,),
            )
            raw_tables = cursor.fetchall()

            # Convert list of tuples [('users',), ('rides',)] into ['users', 'rides']
            tables = []
            for row in raw_tables:
                tables.append(row[0])

            # Loop through each table to get its columns and 5 sample rows
            for table_name in tables:
                lines.append(f"\nTable: {schema_name}.{table_name}")

                # Get column names and their data types
                cursor.execute(
                    """
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = %s AND table_name = %s
                    ORDER BY ordinal_position;
                    """,
                    (schema_name, table_name),
                )
                columns = cursor.fetchall()
                for col_name, data_type in columns:
                    lines.append(f"  Column: {col_name} ({data_type})")

                # Safely build a query to grab 5 sample rows from the table
                sample_query = sql.SQL("SELECT * FROM {}.{} LIMIT 5;").format(
                    sql.Identifier(schema_name),
                    sql.Identifier(table_name),
                )
                cursor.execute(sample_query)
                sample_rows = cursor.fetchall()

                lines.append("  Sample Data:")
                for row in sample_rows:
                    lines.append(f"    {row}")

            cursor.close()
        finally:
            # Always close the connection when finished
            conn.close()

        # Join all lines into one text block, save to cache, and return it
        schema_text = "\n".join(lines)
        self._schema_cache[schema_name] = schema_text
        return schema_text

    def execute_sql(self, query: str) -> dict[str, Any]:
        """Execute a read-only SQL query and return a clean result dictionary."""
        conn = None
        try:
            conn = self._connect()
            cursor = conn.cursor()
            cursor.execute(query)

            # Check if the query returned any columns/rows
            columns = []
            rows = []
            if cursor.description is not None:
                for desc in cursor.description:
                    columns.append(desc[0])
                rows = cursor.fetchall()

            cursor.close()
            return {
                "success": True,
                "columns": columns,
                "rows": rows,
                "error": None,
            }

        except Exception as e:
            # If SQL fails, return the error message so the LLM can fix it
            return {
                "success": False,
                "columns": [],
                "rows": [],
                "error": str(e),
            }

        finally:
            if conn is not None:
                conn.close()


# Create one shared instance so all agents share the same cached schema
db_util = DatabaseUtil()


# if __name__ == "__main__":
#     print("--- Testing PostgreSQL Connection & Schema ---")
#     schema = db_util.schema_details("public")
#     print(schema[:600], "\n... [truncated]\n")

#     print("--- Testing execute_sql ---")
#     res = db_util.execute_sql("SELECT COUNT(*) AS total_users FROM public.users;")
#     print("Valid query:", res)

#     bad_res = db_util.execute_sql("SELECT * FROM public.non_existent_table;")
#     print("Error handling:", bad_res)
