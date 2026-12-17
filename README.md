# E-commerce Data and Policy Assistant

A natural-language assistant that answers questions from two sources: an e-commerce database built from the **Olist Brazilian E-Commerce Dataset** and a small set of **business policy documents**. It uses **MCP tools**, a **query router**, **text-to-SQL**, **LangChain/LangGraph** and **Gemini 2.5 Flash**.

The full design, roadmap, task checklist and results are in the [technical reference](docs/technical_reference.md). Section numbers (§) cited in the code refer to that document.

## What it does

| Question | Source used | Behaviour |
|---|---|---|
| "How many orders were delivered?" | Database (SQL) | Generates and runs a read-only query |
| "Can a customer cancel an order after shipping?" | Policy documents | Answers from the retrieved section and cites it |
| "How many orders were canceled, and what is the cancellation policy?" | Both | Merges the two results |
| "What is the CEO's favorite color?" | None | Says it cannot answer instead of inventing |
| "Delete all orders" | None | Refused: the assistant is read-only |

The policy documents are **fictional**, written for this project (the Olist data contains none). Each question is answered on its own, with no conversation memory.

## Quick start

Requires Python 3.11+ and a free Gemini API key.

```powershell
git clone https://github.com/AhmedSalah-20/ecommerce-policy-assistant.git
cd ecommerce-policy-assistant
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # set LLM_API_KEY in .env (never in .env.example)
```

1. Download the Olist CSV files from Kaggle into `data/raw/`.
2. Build the database and the policy index (the second also downloads the small embedding model once):
   ```powershell
   python data_prep/build_database.py
   python data_prep/build_policy_index.py
   ```
3. Start the backend: `python run_api.py` (port 8000).
4. In a second terminal, start the interface: `streamlit run frontend/streamlit_app.py` and open http://localhost:8501.

Other commands:

| Command | Purpose |
|---|---|
| `python -m pytest -q` | Automated tests (no API key needed; the LLM is faked) |
| `python demo_mcp.py` | Calls the three MCP tools directly, without an LLM |
| `python run_mcp_server.py` | Starts the MCP server on stdio |

Settings (limits, router, retriever, model) are in `configs/settings.yaml`.

## Architecture

```
Streamlit UI -> FastAPI -> LangGraph workflow (guard, router, SQL, policy search, answer)
                                 |                         |
                                 |                         +-> Gemini (SQL generation, answer)
                                 +-> MCP server -> run_sql, explain_schema -> SQLite (read-only)
                                                -> search_policies         -> policy index
```

| MCP tool | Role |
|---|---|
| `run_sql` | Validates and runs one read-only query, with row limit and timeout |
| `search_policies` | Returns the most relevant policy sections with their identifiers |
| `explain_schema` | Describes tables, columns, allowed values and pitfalls |

| API endpoint | Role |
|---|---|
| `POST /chat` | Ask a question (1 to 500 characters) |
| `GET /health` | State of the database, index, MCP server and LLM |
| `GET /schema` | Database tables and columns |
| `GET /policies` | List of policy documents |

Interactive API documentation: http://127.0.0.1:8000/docs.

**Safety.** Model output is treated as untrusted. Write requests are refused before any LLM call, SQL is parsed (single `SELECT` on allowed tables), and the database is opened read-only with `query_only` and an authorizer. Errors never expose stack traces or keys. Only the question, the schema and limited result rows are sent to Gemini.

## Project layout

| Path | Content |
|---|---|
| `src/assistant/` | Application code: database, retrieval, routing, orchestration, MCP, API, LLM |
| `frontend/` | Streamlit interface |
| `data_prep/` | Scripts that build the database and the policy index |
| `data/policies/` | The six policy documents |
| `configs/` | Settings and schema descriptions |
| `finetuning/router/` | Router dataset, training scripts and metrics |
| `evaluation/` | Evaluation sets, scripts and results |
| `tests/` | Automated tests |
| `docs/` | Technical reference, report and slides (French), test guide, screenshots |

## Results

Measured with Gemini 2.5 Flash on small, single-author evaluation sets.

| Evaluation | Result |
|---|---|
| Text-to-SQL (42 answerable questions) | 42/42 correct |
| End to end (53 questions) | 50/53 passed (47/53 before the router fix) |
| Policy retrieval, semantic (Hit@3) | 1.00 on the development set, 0.96 on the held-out set |
| Numbers in answers traced to tool output | 40/40 |

**Router experiment** (chooses `sql`, `policy` or `both`):

| Router | Test accuracy | Challenge accuracy | Fresh set | Latency |
|---|---|---|---|---|
| Rule-based | 0.52 | 0.57 | 0.47 | 0.2 ms |
| TF-IDF + logistic regression (used) | 0.98 | 0.90 | 0.97 | 4 ms |
| Fine-tuned DistilBERT | 0.995 | 0.92 | 0.98 | 68 ms (CPU) |

The classical model is close to the transformer and much cheaper, so it is the one deployed. Below 0.6 confidence both sources are used.

## Screenshots

| Database question | Policy question |
|---|---|
| ![SQL answer](docs/screenshots/sql_answer.png) | ![Policy answer](docs/screenshots/policy_answer.png) |

## Known limitations

- Answers depend on a hosted LLM (free tier, about 15 requests per minute, sometimes overloaded). There is no fallback model, and wording varies between runs.
- The router's training and test questions were written by an AI assistant without human annotation, so its accuracy is optimistic.
- Every evaluation set is small and single-author; one or two questions of difference is noise.
- Off-topic questions are rejected mainly by the LLM, and the embedding model is English-only.
- A valid SQL query can still answer a different question than intended; the query is shown so it can be checked.
- Runs locally, without authentication, rate limiting or HTTPS.

## Status

All phases are implemented. Still to do by the presenters: the manual browser checks and two timed rehearsals (see the [test guide](docs/browser_test_guide.md)).

## Author
Mohamed Aziz Hichri

Ahmed Amine Salah

Ahmed Fridhi
