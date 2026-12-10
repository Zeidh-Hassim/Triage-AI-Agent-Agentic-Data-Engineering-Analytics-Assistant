from google.genai import types

LIST_TABLES = types.FunctionDeclaration(
    name="list_tables",
    description=(
        "Lists the names of all tables/views available in the data lake. "
        "Call this first when you do not know what data exists."
    ),
)

GET_TABLE_SCHEMA = types.FunctionDeclaration(
    name="get_table_schema",
    description=(
        "Returns the column names and data types of one table. "
        "ALWAYS call this before writing SQL against a table, "
        "so you use real column names instead of guessing."
    ),
    parameters=types.Schema(
        type="OBJECT",
        properties={
            "table_name": types.Schema(
                type="STRING",
                description="Exact table name, as returned by list_tables.",
            )
        },
        required=["table_name"],
    ),
)

EXECUTE_SQL = types.FunctionDeclaration(
    name="execute_sql",
    description=(
        "Runs a read-only DuckDB SQL query and returns the result as JSON. "
        "Only SELECT queries are allowed. If the query fails, the error "
        "message is returned so you can fix the query and try again."
    ),
    parameters=types.Schema(
        type="OBJECT",
        properties={
            "query": types.Schema(
                type="STRING",
                description="A complete DuckDB SQL SELECT statement.",
            )
        },
        required=["query"],
    ),
)

TOOL = types.Tool(function_declarations=[LIST_TABLES, GET_TABLE_SCHEMA, EXECUTE_SQL])