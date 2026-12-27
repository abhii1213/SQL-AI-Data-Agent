# These 5 tools use pandas and psycopg2 directly (no extra SQLAlchemy dependency needed) and save outputs cleanly into data/extract/ and data/transform/.

import os
import re
from pathlib import Path
import pandas as pd
from langchain_core.tools import tool
from psycopg2 import sql
from psycopg2.extras import execute_values
from utils.database import db_util

# Define local staging folders for extracted and transformed CSV files
EXTRACT_DIR = Path("data/extract")
TRANSFORM_DIR = Path("data/transform")

# Core source tables that the agent is strictly blocked from overwriting
PROTECTED_TABLES = {"users", "vehicles", "rides", "payments", "ratings"}

# Regex to ensure table names contain only valid SQL characters (prevents SQL injection)
SAFE_IDENTIFIER = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")

# Create staging directories automatically if they do not exist yet
EXTRACT_DIR.mkdir(parents=True, exist_ok=True)
TRANSFORM_DIR.mkdir(parents=True, exist_ok=True)


def _ensure_csv_name(filename: str) -> str:
    # Strip any folder paths (prevents path traversal) and enforce a .csv extension

    # Remove extra spaces around the name
    trimmed_name = filename.strip()

    # Keep only the file name and remove any folder paths (e.g., "../users" -> "users")
    clean = os.path.basename(trimmed_name)

    # Add ".csv" at the end if it doesn't already have it
    if clean.lower().endswith(".csv"):
        return clean
    else:
        return f"{clean}.csv"



@tool
def list_data_files() -> str:
    """List all CSV files currently stored in data/extract and data/transform."""
    # 1. Collect all CSV file names from the data/extract folder
    extracted = []
    for file_path in EXTRACT_DIR.glob("*.csv"):
        extracted.append(file_path.name)
    extracted.sort()

    # 2. Collect all CSV file names from the data/transform folder
    transformed = []
    for file_path in TRANSFORM_DIR.glob("*.csv"):
        transformed.append(file_path.name)
    transformed.sort()

    # 3. Check if the lists are empty so we can display 'empty' instead of []
    if len(extracted) > 0:
        extracted_text = str(extracted)
    else:
        extracted_text = "empty"

    if len(transformed) > 0:
        transformed_text = str(transformed)
    else:
        transformed_text = "empty"

    # 4. Return both results as a formatted two-line string
    return (
        f"data/extract/: {extracted_text}\n"
        f"data/transform/: {transformed_text}"
    )


@tool
def extract_table_to_csv(table_name: str, output_filename: str, limit: int = 0) -> str:
    """Extract a PostgreSQL table from the public schema into data/extract/<output_filename>.
    Set limit > 0 to extract only a sample of rows, or 0 for the full table."""
    # 1. Clean the table name and check that it contains only valid characters
    table_name = table_name.strip().lower()
    if not SAFE_IDENTIFIER.match(table_name):
        return f"Error: Invalid table name '{table_name}'."

    # 2. Build a safe SQL query, adding LIMIT only if limit > 0
    if limit > 0:
        query = sql.SQL("SELECT * FROM public.{} LIMIT {}").format(
            sql.Identifier(table_name),
            sql.Literal(limit),
        )
    else:
        query = sql.SQL("SELECT * FROM public.{}").format(
            sql.Identifier(table_name),
        )

    conn = None
    try:
        # 3. Connect to PostgreSQL and run the SELECT query
        conn = db_util._connect()
        cursor = conn.cursor()
        cursor.execute(query)

        # 4. Collect column names and fetch all data rows
        cols = []
        for desc in cursor.description:
            cols.append(desc[0])

        rows = cursor.fetchall()
        cursor.close()

        # 5. Put the rows into a pandas DataFrame and save as a CSV file
        df = pd.DataFrame(rows, columns=cols)
        clean_filename = _ensure_csv_name(output_filename)
        out_path = EXTRACT_DIR / clean_filename
        df.to_csv(out_path, index=False)

        return (
            f"Extracted {len(df):,} rows and {len(cols)} columns from public.{table_name} "
            f"to '{out_path}'. Columns: {cols}"
        )

    except Exception as e:
        return f"Error extracting table '{table_name}': {e}"

    finally:
        # Always close the database connection when finished
        if conn is not None:
            conn.close()



@tool
def inspect_csv(stage: str, filename: str) -> str:
    """Inspect a CSV file in 'extract' or 'transform' stage to view shape, columns, null counts, and 3 sample rows."""
    # 1. Pick the right folder depending on whether stage is 'extract' or 'transform'
    if stage.strip().lower() == "extract":
        base_dir = EXTRACT_DIR
    else:
        base_dir = TRANSFORM_DIR

    # 2. Build the full file path and check if the file exists
    clean_filename = _ensure_csv_name(filename)
    file_path = base_dir / clean_filename

    if not file_path.exists():
        return f"Error: File '{file_path}' not found."

    # 3. Load the CSV file into a pandas DataFrame
    df = pd.read_csv(file_path)

    # 4. Count missing (null) values in each column and keep only columns that have nulls
    nulls = {}
    null_series = df.isna().sum()
    for col_name, count in null_series.items():
        if count > 0:
            nulls[col_name] = int(count)

    # 5. Prepare readable text for null counts, column names, and the first 3 rows
    if len(nulls) > 0:
        nulls_text = str(nulls)
    else:
        nulls_text = "None"

    column_names = list(df.columns)
    sample_rows = df.head(3).to_dict(orient="records")

    # 6. Return the summary report
    return (
        f"File: {file_path}\n"
        f"Shape: {df.shape[0]:,} rows x {df.shape[1]} columns\n"
        f"Columns: {column_names}\n"
        f"Null counts: {nulls_text}\n"
        f"Sample rows: {sample_rows}"
    )




from typing import Optional


@tool
def transform_csv(
    input_filename: str,
    output_filename: str,
    filter_column: str = "",
    filter_value: str = "",
    drop_null_columns: Optional[list[str]] = None,
    group_by_column: str = "",
    agg_column: str = "",
    agg_func: str = "mean",
) -> str:
    """Transform a CSV from data/extract/ and save the result to data/transform/.
    Supports dropping nulls, equality filtering, and grouping/aggregating (mean, sum, count, min, max)."""
    # 1. Build the input file path and check if it exists in data/extract/
    clean_input = _ensure_csv_name(input_filename)
    in_path = EXTRACT_DIR / clean_input
    if not in_path.exists():
        return f"Error: Input file '{in_path}' not found in data/extract/."

    try:
        # 2. Load the CSV and record how many rows we started with
        df = pd.read_csv(in_path)
        initial_rows = len(df)

        # 3. Drop rows that have missing values in any of the requested columns
        if drop_null_columns:
            missing_cols = []
            for col in drop_null_columns:
                if col not in df.columns:
                    missing_cols.append(col)

            if len(missing_cols) > 0:
                return f"Error: Columns not found for drop_null_columns: {missing_cols}"

            df = df.dropna(subset=drop_null_columns)

        # 4. Keep only rows where filter_column matches filter_value (case-insensitive)
        if filter_column:
            if filter_column not in df.columns:
                available_cols = list(df.columns)
                return f"Error: Filter column '{filter_column}' not found. Available: {available_cols}"

            target_value = str(filter_value).strip().lower()
            column_as_lowercase = df[filter_column].astype(str).str.lower()
            matching_rows = column_as_lowercase == target_value
            df = df[matching_rows]

        # 5. Group by a category column and calculate an aggregate (mean, sum, count, min, max)
        if group_by_column and agg_column:
            allowed_funcs = ["count", "max", "mean", "min", "sum"]
            func = agg_func.strip().lower()

            if func not in allowed_funcs:
                return f"Error: Unsupported agg_func '{agg_func}'. Use one of {allowed_funcs}."

            if group_by_column not in df.columns or agg_column not in df.columns:
                available_cols = list(df.columns)
                return f"Error: Grouping/aggregation column not found. Available: {available_cols}"

            # Group and calculate the metric, then rename the column (e.g., 'fare' -> 'mean_fare')
            grouped_df = df.groupby(group_by_column, as_index=False)[agg_column].agg(func)
            new_col_name = f"{func}_{agg_column}"
            df = grouped_df.rename(columns={agg_column: new_col_name})

            # Round average values to 2 decimal places for cleaner display
            if func == "mean":
                df[new_col_name] = df[new_col_name].round(2)

        # 6. Save the transformed DataFrame to data/transform/ and return a summary
        clean_output = _ensure_csv_name(output_filename)
        out_path = TRANSFORM_DIR / clean_output
        df.to_csv(out_path, index=False)

        output_cols = list(df.columns)
        preview_rows = df.head(5).to_dict(orient="records")

        return (
            f"Transformed '{in_path}' ({initial_rows:,} rows) -> '{out_path}' ({len(df):,} rows). "
            f"Output columns: {output_cols}. Preview: {preview_rows}"
        )

    except Exception as e:
        return f"Error transforming CSV: {e}"



@tool
def load_csv_to_postgres(filename: str, target_table: str) -> str:
    """Load a transformed CSV from data/transform/ into a new PostgreSQL table in the public schema.
    Cannot overwrite core source tables (users, vehicles, rides, payments, ratings)."""
    # 1. Clean the target table name and check security guardrails
    target_table = target_table.strip().lower()
    if not SAFE_IDENTIFIER.match(target_table):
        return f"Error: Invalid target table name '{target_table}'."

    if target_table in PROTECTED_TABLES:
        return (
            f"Blocked: Cannot overwrite protected source table 'public.{target_table}'. "
            "Choose a new analytics table name."
        )

    # 2. Check that the transformed CSV file actually exists
    clean_filename = _ensure_csv_name(filename)
    in_path = TRANSFORM_DIR / clean_filename
    if not in_path.exists():
        return f"Error: Transformed file '{in_path}' not found in data/transform/."

    conn = None
    try:
        # 3. Read the CSV file and stop if it has no rows
        df = pd.read_csv(in_path)
        if df.empty:
            return f"Error: '{in_path}' has 0 rows; nothing to load."

        # 4. Match each pandas column data type to a PostgreSQL column type
        col_defs = []
        for col_name, dtype in df.dtypes.items():
            if pd.api.types.is_bool_dtype(dtype):
                pg_type = "BOOLEAN"
            elif pd.api.types.is_integer_dtype(dtype):
                pg_type = "BIGINT"
            elif pd.api.types.is_float_dtype(dtype):
                pg_type = "DOUBLE PRECISION"
            else:
                pg_type = "TEXT"

            col_sql = sql.SQL("{} {}").format(
                sql.Identifier(col_name),
                sql.SQL(pg_type),
            )
            col_defs.append(col_sql)

        # 5. Convert each DataFrame row into a tuple, turning pandas NaN into Python None (SQL NULL)
        records = []
        for row in df.itertuples(index=False, name=None):
            clean_row = []
            for value in row:
                if pd.isna(value):
                    clean_row.append(None)
                else:
                    clean_row.append(value)
            records.append(tuple(clean_row))

        # 6. Prepare safe column identifiers for the INSERT statement
        col_identifiers = []
        for col_name in df.columns:
            col_identifiers.append(sql.Identifier(col_name))

        # 7. Connect to PostgreSQL, recreate the table, and bulk-insert all rows
        conn = db_util._connect()
        cursor = conn.cursor()

        drop_query = sql.SQL("DROP TABLE IF EXISTS public.{};").format(
            sql.Identifier(target_table)
        )
        cursor.execute(drop_query)

        create_query = sql.SQL("CREATE TABLE public.{} ({});").format(
            sql.Identifier(target_table),
            sql.SQL(", ").join(col_defs),
        )
        cursor.execute(create_query)

        insert_query = sql.SQL("INSERT INTO public.{} ({}) VALUES %s").format(
            sql.Identifier(target_table),
            sql.SQL(", ").join(col_identifiers),
        )
        execute_values(cursor, insert_query, records)

        # Save all changes permanently in PostgreSQL
        conn.commit()
        cursor.close()

        # 8. Refresh the cached schema so the SQL Analyst knows the new table exists
        db_util.schema_details("public", use_cache=False)

        return (
            f"Successfully loaded {len(df):,} rows from '{in_path}' "
            f"into PostgreSQL table 'public.{target_table}'."
        )

    except Exception as e:
        return f"Error loading CSV to PostgreSQL: {e}"

    finally:
        # Always close the database connection when finished
        if conn is not None:
            conn.close()



# Exported tool list bound to the ETL LangGraph agent
ETL_TOOLS = [
    list_data_files,
    extract_table_to_csv,
    inspect_csv,
    transform_csv,
    load_csv_to_postgres,
]
