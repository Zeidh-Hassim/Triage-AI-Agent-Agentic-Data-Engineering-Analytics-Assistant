import os
import json
import time
from dotenv import load_dotenv
from google import genai
from google.genai import types, errors

import tools
from schemas import TOOL

load_dotenv()

MODEL = "gemini-3.6-flash" 
MAX_ITERATIONS = 10         

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

TOOL_FUNCTIONS = {
    "list_tables": tools.list_tables,
    "get_table_schema": tools.get_table_schema,
    "execute_sql": tools.execute_sql,
}

SYSTEM_PROMPT = """You are a Data Engineering & Analytics Assistant working on top of a data lake
(DuckDB views over Parquet files).

How you work:
1. If you don't know what data exists, call list_tables.
2. ALWAYS call get_table_schema for a table before writing SQL against it. Never guess column names.
3. Write DuckDB SQL and run it with execute_sql. If it returns an error, read the error and fix the query.
4. Check for data quality problems when they could affect the answer: NULLs, duplicate IDs,
   orphan foreign keys, negative or zero values, impossible dates, inconsistent statuses.
   If you find them, say so and say which filters you applied.
5. Back up every answer with the actual numbers from the query results.
6. You are read-only. Never try to modify data.
Keep final answers short, clear and in plain English."""

config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    tools=[TOOL],
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
)


def generate_with_retry(contents):
    for attempt in range(5):
        try:
            return client.models.generate_content(model=MODEL, contents=contents, config=config)
        except errors.ServerError as e:
            wait = 2 ** attempt
            print(f"[RETRY] Gemini busy ({e.code}). Waiting {wait}s...")
            time.sleep(wait)
    raise RuntimeError("Gemini is still unavailable after 5 attempts.")


def run_turn(contents):
    """Handles ONE user question. Loops until the AI gives a final text answer."""
    for step in range(1, MAX_ITERATIONS + 1):
        response = generate_with_retry(contents)
        ai_content = response.candidates[0].content
        contents.append(ai_content)                  

        calls = response.function_calls
        if not calls:                                
            return response.text or "(The AI returned no text.)"

        result_parts = []
        for call in calls:
            args = dict(call.args or {})
            print(f"[TOOL] (step {step}) {call.name}({args})")

            func = TOOL_FUNCTIONS.get(call.name)
            if func is None:
                result = json.dumps({"error": f"Unknown tool '{call.name}'"})
            else:
                try:
                    result = func(**args)
                except Exception as e:              
                    result = json.dumps({"error": str(e)})

            print(f"       -> {result[:200]}{'...' if len(result) > 200 else ''}")
            result_parts.append(
                types.Part.from_function_response(name=call.name, response={"result": result})
            )

        contents.append(types.Content(role="user", parts=result_parts))

    return f"Stopped: reached the limit of {MAX_ITERATIONS} tool steps without a final answer."


def main():
    print(f"Connected to lakehouse.duckdb! Available views: {tools.list_tables()}")
    print("Ask a question about the data. Type 'exit' to quit.\n")

    contents = []                                    
    while True:
        try:
            question = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if question.lower() in ("exit", "quit"):
            break
        if not question:
            continue

        contents.append(types.Content(role="user", parts=[types.Part(text=question)]))
        try:
            answer = run_turn(contents)
        except Exception as e:
            answer = f"Something went wrong: {e}"
        print(f"\nAgent> {answer}\n")


if __name__ == "__main__":
    main()