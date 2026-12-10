import json
import re
import duckdb

DB_PATH = "lakehouse.duckdb"
MAX_ROWS = 50

FORBIDDEN = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE",
    "REPLACE", "MERGE", "COPY", "ATTACH", "DETACH", "INSTALL", "LOAD",
    "PRAGMA", "SET", "EXPORT", "IMPORT", "CALL", "VACUUM", "GRANT", "REVOKE",
]


def _connect():
    return duckdb.connect(DB_PATH, read_only=True)


def check_read_only(query):
    """Returns None if the query looks safe, otherwise a message explaining why not."""
    # Remove single-line comments
    cleaned = re.sub(r"--.*?$", " ", query, flags=re.MULTILINE)
    # Remove multi-line comments
    cleaned = re.sub(r"/\*.*?\*/", " ", cleaned, flags=re.DOTALL).strip()
    # Remove trailing semicolon
    cleaned = cleaned.rstrip(";").strip()

    # Reject empty queries, multiple statements, non-SELECT statements, and forbidden keywords
    if not cleaned:
        return "Empty query."
    if ";" in cleaned:
        return "Only one SQL statement per call is allowed."
    if cleaned.split()[0].upper() not in ("SELECT", "WITH"):
        return "Only SELECT queries (optionally starting with WITH) are allowed."
    for word in FORBIDDEN:
        if re.search(rf"\b{word}\b", cleaned, flags=re.IGNORECASE):
            return f"Forbidden keyword '{word}': this agent is read-only."
    return None


def list_tables():
    con = _connect()
    try:
        rows = con.execute("SHOW TABLES").fetchall()
        return json.dumps([r[0] for r in rows])
    finally:
        con.close()


def get_table_schema(table_name):
    con = _connect()
    try:
        valid = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
        if table_name not in valid:
            return json.dumps({"error": f"Unknown table '{table_name}'. Valid tables: {valid}"})
        rows = con.execute(f'DESCRIBE "{table_name}"').fetchall()
        return json.dumps([{"column": r[0], "type": r[1]} for r in rows])
    finally:
        con.close()


def execute_sql(query):
    problem = check_read_only(query)
    if problem:
        return json.dumps({"error": f"Query blocked: {problem}"})

    con = _connect()
    try:
        cur = con.execute(query)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)         
        truncated = len(rows) > MAX_ROWS
        rows = rows[:MAX_ROWS]
        result = {"columns": columns, "row_count_returned": len(rows), "rows": rows}
        if truncated:
            result["notice"] = (
                f"Result truncated to the first {MAX_ROWS} rows; there are more. "
                "Use aggregation (GROUP BY, COUNT, SUM) or a tighter WHERE/LIMIT instead of listing raw rows."
            )
        return json.dumps(result, default=str)
    except Exception as e:
        return json.dumps({"error": str(e)})
    finally:
        con.close()