import os
import re
import sqlite3
from typing import List, Tuple, Dict, Any
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()

DB_PATH = "sales.db"

# -----------------------------
# 1) DB Schema utilities
# -----------------------------
def get_db_schema(db_path: str = DB_PATH) -> Dict[str, List[Dict[str, str]]]:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [t[0] for t in cursor.fetchall()]

    schema: Dict[str, List[Dict[str, str]]] = {}
    for table in tables:
        cursor.execute(f"PRAGMA table_info({table});")
        cols = cursor.fetchall()
        schema[table] = [{"column": c[1], "type": c[2]} for c in cols]

    conn.close()
    return schema


def schema_to_text(schema: Dict[str, List[Dict[str, str]]]) -> str:
    lines = []
    for table, cols in schema.items():
        col_desc = ", ".join([f"{c['column']} ({c['type']})" for c in cols])
        lines.append(f"Table `{table}` has columns: {col_desc}")
    return "\n".join(lines)


# -----------------------------
# 2) AI Client
# -----------------------------
client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
)
DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT")


# -----------------------------
# 3) SQL Sanitization
# -----------------------------
def clean_sql(text: str) -> str:
    # Remove markdown fences if present
    cleaned = text.replace("```sql", "").replace("```", "").strip()
    # Remove trailing semicolons (optional; SQLite accepts them but simplifies validation)
    cleaned = cleaned.strip()
    return cleaned


# -----------------------------
# 4) Stronger SQL Safety Validation
# -----------------------------
FORBIDDEN = {"INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE", "CREATE", "REPLACE", "ATTACH", "DETACH", "PRAGMA"}

def is_select_only_single_statement(sql: str) -> bool:
    s = sql.strip()
    if not s.upper().startswith("SELECT"):
        return False

    # Block multiple statements using semicolons
    # Allow at most one trailing semicolon
    semicolons = s.count(";")
    if semicolons > 1:
        return False
    if semicolons == 1 and not s.endswith(";"):
        return False

    # Block forbidden keywords anywhere
    up = s.upper()
    for kw in FORBIDDEN:
        if re.search(rf"\b{kw}\b", up):
            return False

    return True


# -----------------------------
# 5) Schema-level validation
# -----------------------------
def get_valid_columns(schema: Dict[str, List[Dict[str, str]]]) -> Dict[str, set]:
    return {table: set([c["column"] for c in cols]) for table, cols in schema.items()}


def validate_sql_uses_known_columns(sql: str, schema: Dict[str, List[Dict[str, str]]]) -> bool:
    """
    Lightweight check:
    - Ensure referenced table names exist (FROM/JOIN)
    - Ensure referenced column tokens appear in schema (best effort)
    This isn't a full SQL parser, but it's a strong additional guardrail.
    """
    sql_clean = sql.strip()
    schema_tables = set(schema.keys())
    valid_cols = get_valid_columns(schema)

    # Find tables after FROM or JOIN
    table_refs = re.findall(r"\bFROM\s+([a-zA-Z_][a-zA-Z0-9_]*)|\bJOIN\s+([a-zA-Z_][a-zA-Z0-9_]*)", sql_clean, flags=re.IGNORECASE)
    tables = set([t for pair in table_refs for t in pair if t])

    if not tables:
        return False  # must reference a table

    if not tables.issubset(schema_tables):
        return False

    # Very basic column token extraction (exclude SQL keywords and numbers)
    tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", sql_clean)
    keywords = {
        "SELECT","FROM","WHERE","GROUP","BY","ORDER","LIMIT","ASC","DESC","SUM","AVG","MIN","MAX","COUNT",
        "AS","AND","OR","ON","JOIN","INNER","LEFT","RIGHT","FULL","OUTER","DISTINCT","HAVING"
    }

    # Keep tokens that are not keywords and not table names
    possible_cols = [t for t in tokens if t.upper() not in keywords and t not in tables]

    # Check that at least one of the possible column tokens exists in the schema columns
    # (We keep it flexible; SQL may include aliases.)
    known_any = False
    for table in tables:
        if any(col in valid_cols[table] for col in possible_cols):
            known_any = True
            break

    return known_any


# -----------------------------
# 6) Execute SQL and format results
# -----------------------------
def run_sql(sql: str, db_path: str = DB_PATH) -> Tuple[List[str], List[Tuple[Any, ...]]]:
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute(sql)
    rows = cursor.fetchall()
    col_names = [d[0] for d in cursor.description] if cursor.description else []

    conn.close()
    return col_names, rows


def print_table(columns: List[str], rows: List[Tuple[Any, ...]]) -> None:
    if not columns:
        print("\nNo columns returned.")
        return

    # Convert everything to string for width calc
    str_rows = [[("" if v is None else str(v)) for v in row] for row in rows]
    widths = [len(c) for c in columns]
    for row in str_rows:
        for i, v in enumerate(row):
            widths[i] = max(widths[i], len(v))

    def line(sep="+", fill="-"):
        return sep + sep.join([fill * (w + 2) for w in widths]) + sep

    print("\n" + line())
    header = "| " + " | ".join([columns[i].ljust(widths[i]) for i in range(len(columns))]) + " |"
    print(header)
    print(line())

    for row in str_rows:
        print("| " + " | ".join([row[i].ljust(widths[i]) for i in range(len(columns))]) + " |")

    print(line())


# -----------------------------
# 7) AI: Generate SQL from English
# -----------------------------
def generate_sql_from_question(question: str, schema_text: str) -> str:
    prompt = f"""
You are an expert SQL assistant.
Generate ONE valid SQLite SELECT query based ONLY on the schema below.

Schema:
{schema_text}

Rules:
- SELECT only
- Use only table/column names from the schema
- Return ONLY SQL (no markdown, no explanation)
- One statement only

User Question:
{question}
""".strip()

    resp = client.chat.completions.create(
        model=DEPLOYMENT,
        messages=[
            {"role": "system", "content": "Return only valid SQLite SELECT SQL. No code fences."},
            {"role": "user", "content": prompt}
        ],
        temperature=0
    )
    return clean_sql(resp.choices[0].message.content)


# -----------------------------
# 8) AI: Generate business insight from results
# -----------------------------
def generate_insight(question: str, columns: List[str], rows: List[Tuple[Any, ...]]) -> str:
    # Limit rows passed to AI to avoid token waste
    preview_rows = rows[:30]
    result_text = "Columns: " + ", ".join(columns) + "\nRows:\n" + "\n".join([str(r) for r in preview_rows])

    insight_prompt = f"""
You are a business analyst.
Given the user's question and SQL results below, provide clear business insights.

User Question:
{question}

Results:
{result_text}

Guidelines:
- Be concise (4-6 bullets max)
- Highlight comparisons, top/bottom, and any noticeable patterns
- If results are empty, explain possible reasons and what to check
""".strip()

    resp = client.chat.completions.create(
        model=DEPLOYMENT,
        messages=[
            {"role": "system", "content": "You explain data clearly for business users."},
            {"role": "user", "content": insight_prompt}
        ],
        temperature=0.3
    )
    return resp.choices[0].message.content.strip()


# -----------------------------
# 9) Orchestrator: full pipeline
# -----------------------------
def ask(question: str) -> None:
    schema = get_db_schema()
    schema_text = schema_to_text(schema)

    sql = generate_sql_from_question(question, schema_text)
    print("\nGenerated SQL:\n", sql)

    if not is_select_only_single_statement(sql):
        raise Exception("Blocked: SQL failed SELECT-only / single-statement safety rules.")

    if not validate_sql_uses_known_columns(sql, schema):
        raise Exception("Blocked: SQL appears to reference unknown tables/columns.")

    columns, rows = run_sql(sql)
    print("\nSQL Results (table):")
    print_table(columns, rows)

    insight = generate_insight(question, columns, rows)
    print("\nAI Business Insights:\n")
    print(insight)


# -----------------------------
# 10) Run
# -----------------------------
if __name__ == "__main__":
    print("\nAI Data Insight Assistant")
    print("Type your business question about sales.")
    print("Type 'exit', 'quit', or 'thanks' to stop.\n")

    while True:
        user_q = input("Ask a business question about sales: ").strip()

        if not user_q:
            print("Please enter a question.\n")
            continue

        # Exit conditions
        if user_q.lower() in {"exit", "quit", "thanks", "thank you", "bye"}:
            print("\nGlad I could help. See you next time 👋")
            break

        try:
            ask(user_q)
        except Exception as e:
            print("\n⚠️ Error:", str(e))
            print("Please try a different question.\n")

