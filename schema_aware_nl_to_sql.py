import sqlite3
import os
from openai import AzureOpenAI
from dotenv import load_dotenv

load_dotenv()

def get_db_schema(db_path="sales.db"):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table';
    """)
    tables = cursor.fetchall()

    schema = {}

    for table in tables:
        table_name = table[0]
        cursor.execute(f"PRAGMA table_info({table_name});")
        columns = cursor.fetchall()
        schema[table_name] = [
            {"column": col[1], "type": col[2]} for col in columns
        ]

    conn.close()
    return schema


schema = get_db_schema()
print("Database Schema:")
for table, cols in schema.items():
    print(f"\nTable: {table}")
    for col in cols:
        print(f" - {col['column']} ({col['type']})")


def schema_to_text(schema: dict) -> str:
    lines = []
    for table, columns in schema.items():
        col_desc = ", ".join(
            [f"{col['column']} ({col['type']})" for col in columns]
        )
        lines.append(f"Table `{table}` has columns: {col_desc}")
    return "\n".join(lines)


schema_text = schema_to_text(schema)
print("\nSchema text sent to AI:\n")
print(schema_text)


client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
)

deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT")

user_question = "Show total revenue by region"

prompt = f"""
You are an expert data analyst.

You are ONLY allowed to use the database schema provided below.
Do NOT invent tables or columns.

Database Schema:
{schema_text}

Task:
Convert the user's question into a valid SQLite SELECT query.

Rules:
- Use SELECT only
- No INSERT, UPDATE, DELETE
- Use only the schema above
- Return ONLY SQL, no explanations

User Question:
{user_question}
"""

response = client.chat.completions.create(
    model=deployment,
    messages=[
        {"role": "system", "content": "You generate safe, schema-valid SQL only."},
        {"role": "user", "content": prompt}
    ],
    temperature=0
)
generated_sql = response.choices[0].message.content.strip()

print("\nGenerated SQL:")
print(generated_sql)

# 🔧 CLEAN THE SQL
generated_sql = generated_sql.replace("```sql", "")
generated_sql = generated_sql.replace("```", "")
generated_sql = generated_sql.strip()

def is_safe_sql(query: str) -> bool:
    forbidden = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "TRUNCATE"]
    query_upper = query.upper()

    if not query_upper.startswith("SELECT"):
        return False

    for word in forbidden:
        if word in query_upper:
            return False

    return True

    if not is_safe_sql(generated_sql):
        raise Exception("Unsafe SQL detected!")

conn = sqlite3.connect("sales.db")
cursor = conn.cursor()

cursor.execute(generated_sql)
results = cursor.fetchall()

conn.close()

print("SQL Results:", results)

result_text = "\n".join([str(row) for row in results])

explain_prompt = f"""
Here are SQL query results:

{result_text}

Explain the insights in simple business terms.
"""

explain_response = client.chat.completions.create(
    model=deployment,
    messages=[{"role": "user", "content": explain_prompt}],
    temperature=0.3
)

print("\nAI Insight:\n")
print(explain_response.choices[0].message.content)

