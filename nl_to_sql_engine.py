import os
import sqlite3
from dotenv import load_dotenv
from openai import AzureOpenAI

load_dotenv()

client = AzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_KEY"),
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"),
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
)

deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT")

# Database schema (given to AI)
schema = """
Table: sales
Columns:
- id (INTEGER)
- product (TEXT)
- category (TEXT)
- revenue (INTEGER)
- region (TEXT)
"""

# User question
user_question = "What is the total revenue by region?"

prompt = f"""           
You are a SQL assistant.
Using ONLY the schema below, generate a single SELECT query.
DO NOT use INSERT, UPDATE, DELETE, DROP, or ALTER.

Schema:
{schema}

User Question:
{user_question}

Return ONLY the SQL query.
"""

response = client.chat.completions.create(
    model=deployment,
    messages=[{"role": "user", "content": prompt}],
    temperature=0
)

generated_sql = response.choices[0].message.content.strip()
print("Generated SQL:\n", generated_sql)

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

