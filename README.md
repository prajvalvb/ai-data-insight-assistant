# AI Data Insight Assistant

A practical AI-powered analytics assistant that allows users to ask business questions in plain English and receive data-backed insights from a relational database.

This project focuses on **safe, controlled use of AI for data analysis**, ensuring that AI never directly accesses or modifies the database.

---

## Why this project exists

Business users often struggle to write SQL queries, while engineers need to ensure database safety and correctness.

This project bridges that gap by:
- Translating natural language questions into SQL
- Executing queries safely using Python
- Using AI only for **reasoning and explanation**, not data access

The goal was not to build a flashy demo, but a **realistic, production-style pipeline**.

---

## High-level architecture

User Question (English)
↓
AI generates SQL (schema-aware, SELECT-only)
↓
Python validates and sanitizes SQL
↓
SQLite executes query
↓
Python collects results
↓
AI generates business insights from results


Key design principle:
> **AI never touches the database directly**

---

## Key features

- Natural language to SQL conversion
- Schema-aware SQL generation (prevents hallucinated columns/tables)
- Strict SQL safety checks (SELECT-only, single statement)
- SQLite-based execution controlled by Python
- AI-generated business insights based only on query results
- Interactive CLI experience (multiple questions per session)

---

## Technologies used

- Python
- SQLite
- Azure OpenAI (Chat Completions)
- dotenv for secure configuration
- Regular expressions for SQL validation

---

## Example usage

Ask a business question about sales:

Show total revenue by region


Output:
- Generated SQL query
- Tabular query results
- Business-friendly insights explaining trends and comparisons

---

## Safety and design considerations

- AI output is sanitized before execution
- Dangerous SQL operations are blocked
- Only known tables and columns are allowed
- Results, not raw SQL, are passed back to AI for insights

These guardrails mirror how AI analytics systems are built in real organisations.

---

## What I learned from this project

- How to safely integrate AI into data systems
- Why schema awareness is critical for AI-generated SQL
- How to separate responsibilities between AI, Python, and databases
- How to debug real-world Azure OpenAI configuration issues

---

## Future improvements

- Multi-table joins
- Role-based column access (PII simulation)
- Visualisations (charts)
- Query history and context
- Web UI version

---

## Disclaimer

This project is designed for learning and demonstration purposes and does not expose AI directly to any production database.
