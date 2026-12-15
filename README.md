# E-commerce Data and Policy Assistant

> A natural-language AI assistant that answers questions from (1) a structured e-commerce database built from the **Olist Brazilian E-Commerce Dataset** and (2) a small knowledge base of written **business policy documents**, using **MCP tools**, a **query router**, and a **text-to-SQL** component.

**Status:** Planning document (architecture + roadmap) plus completed core implementation phases.
**Progress:** Phases 0–16 are completed (the manual UI pass was done for the main paths; two edge screens are covered only by automated tests, see §27) (Phase 14: SQL 42/42 correct, end-to-end 47/53; Phase 15: router fixed, end-to-end 50/53, see §18.5-18.6). Phase 1: the plan was checked against the real CSV files (see §5.4). Phase 2: the SQLite database `data/processed/olist.db` is built and validated (see §6.9). Phase 3: the 6 policy documents are written and reviewed for contradictions (see §7.7). Phase 4: the SQL tool core module (read-only connection, validator, executor) is built and tested. Phase 5: section-based policy chunks, a reproducible JSONL builder, and BM25 retrieval are implemented (see §7.8). Phase 6: the schema catalog is strictly merged with live database metadata (see §6.10). Phase 7: all three MCP tools are implemented and verified through a real MCP client session and stdio smoke test (see §10.6). Phase 8: the rule-based router and 44-question evaluation set are implemented; baseline accuracy is 100% on the quick set after the Phase 11 rule fix (see §11.5). Phase 9: LangChain LLM client, prompts, and tool adapters (verified live with Gemini). Phase 10: MCP client, text-to-SQL generator, and the bounded LangGraph workflow answer SQL, policy, and combined questions end to end (see §11.6). Phase 11: the FastAPI backend (`/health`, `/chat`, `/schema`, `/policies`) is implemented and verified live (see §20.5). Retrieval is evaluated on a 48-question gold set (Hit@3 0.875, see §18.3.1). Phase 12: the Streamlit UI shows the answer, route, tools, SQL, policy sources, and error states (see §21.4). The full test suite passes (390 tests passed, 7 opt-in live tests skipped by default (all 7 also passed when run live)). Phases 0–12 formed the MVP (demonstrated in the browser); Phase 13 added the trained router (default TF-IDF, see §13.6); Phases 14-15 added the evaluations and stabilization (§18.5-18.6). Phase 16 (documentation) is complete; Phase 17 (demonstration kit) is prepared (§23.1): the slide deck (`docs/ecommerce_policy_assistant_slides.pptx`, 11 slides with speaker notes) is finished; only the two timed rehearsals and the optional backup screen recording remain for the presenter. Known limitations: §27.
**Last updated:** 2026-12-15
**Document role:** Single technical reference for the whole project, from setup to the final demonstration.

---

## Quick start (setup and run)

```powershell
git clone https://github.com/AhmedSalah-20/ecommerce-policy-assistant.git
cd ecommerce-policy-assistant
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # then put LLM_PROVIDER / LLM_MODEL / LLM_API_KEY in .env (never in .env.example)
```

1. Download the Olist CSV files into `data/raw/` (see §5) and run `python data_prep/build_database.py` and `python data_prep/build_policy_index.py` (the second also downloads the small embedding model once).
2. Run the tests: `python -m pytest -q` (no API key needed; the LLM is faked).
3. Start the backend: `python run_api.py` (port 8000), then the UI in a second terminal: `streamlit run frontend/streamlit_app.py`.
4. LLM providers: `gemini` (free tier, 15 requests/minute), `anthropic` (needs credit), `fake` (tests). Optional live check: `set RUN_LIVE_LLM=1` before `pytest tests/test_live_llm.py`.

---

## Table of Contents

1. [Project Description](#1-project-description)
2. [Objectives](#2-objectives)
3. [Functional Requirements](#3-functional-requirements)
4. [Non-Functional Requirements](#4-non-functional-requirements)
5. [Dataset Description](#5-dataset-description)
6. [Database Design](#6-database-design)
7. [Policy Knowledge Base Design](#7-policy-knowledge-base-design)
8. [System Architecture](#8-system-architecture)
9. [Architecture Diagrams](#9-architecture-diagrams)
10. [MCP Tools Description](#10-mcp-tools-description)
11. [Query Routing Design](#11-query-routing-design)
12. [Text-to-SQL Design](#12-text-to-sql-design)
13. [Fine-Tuning Strategy](#13-fine-tuning-strategy)
14. [Technology Stack](#14-technology-stack)
15. [Project Folder Structure](#15-project-folder-structure)
16. [Development Roadmap](#16-development-roadmap)
17. [Task Checklist](#17-task-checklist)
18. [Evaluation Strategy](#18-evaluation-strategy)
19. [Security Considerations](#19-security-considerations)
20. [API Design](#20-api-design)
21. [User Interface Design](#21-user-interface-design)
22. [Final Deliverables](#22-final-deliverables)
23. [Expected Demonstration](#23-expected-demonstration)
24. [Risks and Mitigation Strategies](#24-risks-and-mitigation-strategies)
25. [Future Improvements](#25-future-improvements)
26. [Key Design Decisions (Summary)](#26-key-design-decisions-summary)
27. [Known Limitations](#27-known-limitations-honest-summary)

---

## 1. Project Description

The goal is an assistant that lets a non-technical user ask questions such as:

- *"How many orders were delivered?"* → needs **SQL** on the Olist data.
- *"Can a customer cancel an order after shipping?"* → needs **policy retrieval**.
- *"How many orders were canceled, and what is the cancellation policy?"* → needs **both**.

The assistant must **understand the question, pick the right source(s), call the right tools, and generate an answer grounded in what the tools returned**, not in the LLM's general knowledge.

The project demonstrates the integration of: Python, relational databases, LLMs, information retrieval, the Model Context Protocol (MCP), and a small model experiment (fine-tuning).

The implementation also uses **LangChain** for LLM calls, prompt/model abstractions, structured outputs, and framework adapters, and **LangGraph** for the bounded, stateful SQL/policy/both orchestration workflow. LangChain and LangGraph organize the application without replacing the tested core database, retrieval, or MCP modules.

### Scope boundaries

| In scope | Out of scope |
|---|---|
| Read-only Q&A over the Olist database | Writing / modifying data |
| Retrieval over ~6 short policy documents | Real legal/business policies (the documents are authored for this project) |
| Single-turn Q&A (stateless MVP) | Long multi-turn memory (optional later) |
| One fine-tuning experiment (router) | Training large models, production deployment |

> **Important note on policy documents:** the Olist dataset contains **no** policy text. The policy documents must be written by you (they are *fictional but realistic* for a Brazilian marketplace). Mark them as fictional in the documents and in the final report.

---

## 2. Objectives

**Primary objectives (MVP)**

1. Build a clean, queryable **SQLite** database from the Olist CSV files.
2. Write and index a small **policy knowledge base**.
3. Implement the three required **MCP tools**: `run_sql`, `search_policies`, `explain_schema`.
4. Implement a **query router** (`sql` / `policy` / `both`) with a simple baseline.
5. Implement **text-to-SQL** using a general LLM with schema prompting (no fine-tuning needed).
6. Orchestrate everything into an assistant that returns **grounded** answers with visible sources.
7. Expose it through a **FastAPI** backend and a simple **Streamlit** UI.

**Secondary objectives (required by the professor, kept separate from the MVP)**

8. Run a **fine-tuning experiment** on the query router and compare it with the baseline.
9. Produce a measurable **evaluation** of the router, SQL generation, retrieval, and end-to-end behavior.

**Guiding principle:** a working end-to-end assistant first; AI experimentation second.

---

## 3. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Accept natural-language questions (no SQL knowledge required) | MVP |
| FR-2 | Classify each question as `sql`, `policy`, or `both` | MVP |
| FR-3 | Generate and execute **read-only** SQL against the Olist database | MVP |
| FR-4 | Support counting, aggregation, filtering, sorting, grouping, joins, date analysis, basic business metrics | MVP |
| FR-5 | Retrieve relevant policy passages and answer only from them | MVP |
| FR-6 | Answer combined questions by calling both tools and merging results | MVP |
| FR-7 | Expose MCP tools `run_sql`, `search_policies`, `explain_schema` via an MCP server (official Python SDK) | MVP |
| FR-8 | Show which tools were used, the SQL query, and the policy source(s) | MVP |
| FR-9 | Say clearly when information is missing / out of scope instead of inventing it | MVP |
| FR-10 | Fine-tuned router experiment with baseline comparison | Required (separate track) |
| FR-11 | Semantic (embedding) policy retrieval | Optional |
| FR-12 | Conversation memory / follow-up questions | Optional |

### Example questions and expected behavior

| # | Question | Route | Expected behavior |
|---|---|---|---|
| 1 | How many orders were delivered? | `sql` | Count `orders` where `order_status = 'delivered'` |
| 2 | What is the average order value? | `sql` | Define "order value" explicitly (e.g., sum of `price + freight_value` per order, averaged) and state the definition in the answer |
| 3 | Which product category has the highest number of orders? | `sql` | Join `order_items` → `products` → `category_translation`; group, count distinct orders, sort, limit |
| 4 | What is the refund policy? | `policy` | Retrieve from `refund_policy`, summarize, cite source |
| 5 | Can a customer cancel an order after shipping? | `policy` | Retrieve cancellation policy, answer strictly per text |
| 6 | How many orders were canceled, and what is the cancellation policy? | `both` | SQL count of `canceled` orders + policy retrieval → merged answer |
| 7 | What is the CEO's favorite color? | none | Neither source can answer → polite "cannot answer from available sources" |
| 8 | How many orders were delivered late? | `sql` | Compare delivered vs. estimated date; explain the definition used |

---

## 4. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Simplicity** | Runs on a student laptop; no Docker, no cloud, no paid infrastructure required |
| **Modularity** | Each component (router, retriever, SQL executor, LLM client) is replaceable behind a small interface |
| **Safety** | SQL execution is read-only by construction (several independent layers, see §19) |
| **Groundedness** | Every factual claim must come from a tool result; sources are always returned |
| **Reproducibility** | One script rebuilds the DB; one script rebuilds the policy index; pinned dependencies; fixed random seeds |
| **Testability** | Core logic (DB, retrieval, validation, routing) is testable without an LLM or MCP running |
| **Performance** | Typical SQL answer < ~10 s with a local LLM (mostly LLM latency); SQL queries bounded by timeout and row limit |
| **Observability** | Structured logs of route, tool calls, SQL, errors, latency |
| **Maintainability** | Typed Python, small modules, configuration in one place, a README that stays consistent with the code |

---

## 5. Dataset Description

**Dataset:** *Brazilian E-Commerce Public Dataset by Olist* (Kaggle). About 100k orders placed between roughly **2016 and 2018** at multiple marketplaces in Brazil. Data is anonymized (customer/seller IDs are hashed; reviews are text in Portuguese).

> ✅ **Verified (Phase 1).** The schema below was checked against the real CSV files with `data_prep/verify_schema.py` (headers, row counts, null rates, key uniqueness, categorical values, date ranges, orphan rows). All nine files and all expected columns are present, and the row counts below are the **verified values**. The full results and the decisions they led to are in §5.4. The saved report is `data/processed/schema_verification_report.txt`. Rule for the rest of the project: **if the CSV and this document ever differ, the CSV is the source of truth.**

### 5.1 The CSV files

| CSV file | Contents | Rows (verified) | Use in project |
|---|---|---|---|
| `olist_orders_dataset.csv` | One row per order, status and timestamps | 99,441 | **Required** |
| `olist_customers_dataset.csv` | Customer per order (`customer_id`) and person (`customer_unique_id`), city/state | 99,441 | **Required** |
| `olist_order_items_dataset.csv` | Line items: product, seller, price, freight | 112,650 | **Required** |
| `olist_order_payments_dataset.csv` | Payment type, installments, value | 103,886 | **Required** |
| `olist_products_dataset.csv` | Product category and physical attributes | 32,951 | **Required** |
| `product_category_name_translation.csv` | Portuguese → English category names | 71 | **Required** (users ask in English) |
| `olist_sellers_dataset.csv` | Seller location | 3,095 | **Required** (seller questions) |
| `olist_order_reviews_dataset.csv` | Review score and text | 99,224 | **Recommended** (satisfaction metrics) |
| `olist_geolocation_dataset.csv` | Zip-prefix → lat/lng (many duplicate prefixes) | 1,000,163 | **Optional** (skip in MVP) |

### 5.2 Columns per file (as published)

| File | Columns |
|---|---|
| `olist_orders_dataset` | `order_id`, `customer_id`, `order_status`, `order_purchase_timestamp`, `order_approved_at`, `order_delivered_carrier_date`, `order_delivered_customer_date`, `order_estimated_delivery_date` |
| `olist_customers_dataset` | `customer_id`, `customer_unique_id`, `customer_zip_code_prefix`, `customer_city`, `customer_state` |
| `olist_order_items_dataset` | `order_id`, `order_item_id`, `product_id`, `seller_id`, `shipping_limit_date`, `price`, `freight_value` |
| `olist_order_payments_dataset` | `order_id`, `payment_sequential`, `payment_type`, `payment_installments`, `payment_value` |
| `olist_order_reviews_dataset` | `review_id`, `order_id`, `review_score`, `review_comment_title`, `review_comment_message`, `review_creation_date`, `review_answer_timestamp` |
| `olist_products_dataset` | `product_id`, `product_category_name`, `product_name_lenght`*, `product_description_lenght`*, `product_photos_qty`, `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm` |
| `olist_sellers_dataset` | `seller_id`, `seller_zip_code_prefix`, `seller_city`, `seller_state` |
| `product_category_name_translation` | `product_category_name`, `product_category_name_english` |
| `olist_geolocation_dataset` | `geolocation_zip_code_prefix`, `geolocation_lat`, `geolocation_lng`, `geolocation_city`, `geolocation_state` |

\* The original CSV contains the misspelling `lenght`. Decision: **fix the spelling during import** (`product_name_length`, `product_description_length`) and record the mapping in the schema catalog so `explain_schema` can mention it.

### 5.3 Known data characteristics to handle

| Characteristic | Consequence / handling |
|---|---|
| `customer_id` is **per order**; `customer_unique_id` identifies the real person | "How many customers?" must use `customer_unique_id`; document this in the schema catalog |
| Order statuses: `delivered`, `shipped`, `canceled`, `unavailable`, `invoiced`, `processing`, `created`, `approved` | Put the allowed values in the schema catalog so the LLM filters with exact strings (`'canceled'`, one "l", US spelling) |
| Payment types include `credit_card`, `boleto`, `voucher`, `debit_card`, `not_defined` | Same: list in catalog |
| Many NULLs in delivery/approval timestamps (e.g., canceled orders have no delivery date) | Keep NULLs; do not impute; document in the catalog |
| `review_id` is **not unique** in the raw file (the same review can appear for several orders; an order can have several reviews) | Verified in Phase 1: the pair (`review_id`, `order_id`) is unique, so it becomes the composite key (see §6.3) |
| An order has **multiple items and possibly multiple payments** | Joining `orders` to `order_items` and `order_payments` together **multiplies rows**; summing across both inflates results → critical text-to-SQL pitfall (see §12.7) |
| Geolocation has duplicate zip prefixes, no key | Skipped in MVP; optionally aggregated to one row per prefix |
| Product category can be NULL; some categories are missing from the translation file | Use `LEFT JOIN` + fallback label; document |
| Timestamps are strings in the CSV | Convert to ISO-8601 text (`YYYY-MM-DD HH:MM:SS`) so SQLite date functions (`strftime`, `date`) work |
| Data covers only ~2016–2018 | The assistant must not assume "today"; "last month" questions should be answered relative to the data's max date or declined with an explanation |

### 5.4 Verification results (Phase 1, completed)

Produced by `data_prep/verify_schema.py` on the real CSV files.

| Check | Result |
|---|---|
| Files, headers, row counts | All 9 files present; all expected columns present; row counts as in §5.1 |
| Primary key uniqueness | Unique, with 0 exact duplicate rows: `customers(customer_id)`, `orders(order_id)`, `sellers(seller_id)`, `category_translation(product_category_name)`, `products(product_id)`, `order_items(order_id, order_item_id)`, `order_payments(order_id, payment_sequential)` |
| Reviews | 1,603 rows share a `review_id`; **0** rows share (`review_id`, `order_id`); 547 orders have more than one review |
| Orphan rows (foreign keys without parent) | **0** for all six checked relationships (orders→customers, items→orders/products/sellers, payments→orders, reviews→orders) |
| Date range | `order_purchase_timestamp` from 2016-09-04 to **2018-10-17**; no unparseable dates |
| Customers | 99,441 `customer_id` but only **96,096** `customer_unique_id` |

**Null rates (columns with nulls only)**

| Table | Column | Nulls |
|---|---|---|
| `orders` | `order_approved_at` | 160 (0.2%) |
| `orders` | `order_delivered_carrier_date` | 1,783 (1.8%) |
| `orders` | `order_delivered_customer_date` | 2,965 (3.0%) |
| `order_reviews` | `review_comment_title` | 87,656 (88.3%) |
| `order_reviews` | `review_comment_message` | 58,247 (58.7%) |
| `products` | `product_category_name`, `product_name_length`, `product_description_length`, `product_photos_qty` | 610 each (1.9%) |
| `products` | `product_weight_g`, `product_length_cm`, `product_height_cm`, `product_width_cm` | 2 each |

**Categorical values**

| Column | Values (count) |
|---|---|
| `order_status` | `delivered` 96,478; `shipped` 1,107; `canceled` 625; `unavailable` 609; `invoiced` 314; `processing` 301; `created` 5; `approved` 2 |
| `payment_type` | `credit_card` 76,795; `boleto` 19,784; `voucher` 5,775; `debit_card` 1,529; `not_defined` 3 |
| `review_score` | 1: 11,424; 2: 3,151; 3: 8,179; 4: 19,142; 5: 57,328 |

**Other facts that affect SQL answers**

- **775 orders have no order item.** An inner join between `orders` and `order_items` silently drops them.
- **8 orders with status `delivered` have a NULL delivery date.** Delivery-time metrics must filter on a non-null `order_delivered_customer_date`.
- **2 categories used by products are missing from the translation file:** `pc_gamer` and `portateis_cozinha_e_preparadores_de_alimentos`.

**Decisions taken because of these results**

| Topic | Decision |
|---|---|
| `order_reviews` key | Composite primary key (`review_id`, `order_id`); no surrogate key |
| Missing categories | Add the 2 missing categories manually to `category_translation` during the build (and log it in the build report) |
| Products without category | Keep `product_category_name` nullable; use `LEFT JOIN` and a fallback label in category queries |
| Foreign keys | 0 orphans, so enforce all foreign keys (`PRAGMA foreign_keys = ON`) during the load |
| Customer counting | "Customers" means `COUNT(DISTINCT customer_unique_id)`; documented in the schema catalog |
| Delivery metrics | Convention: only `delivered` orders with a non-null delivery date |
| Orders without items | Documented as a pitfall in the schema catalog; use `LEFT JOIN` where all orders must be counted |
| "Today" | Data ends 2018-10-17, so relative dates ("last month") are interpreted relative to the data, or declined with an explanation |
| Review text | `review_comment_title` and `review_comment_message` are mostly NULL; averages and counts must use `review_score` |

---

## 6. Database Design

### 6.1 Database choice

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **SQLite** | Single file, zero setup, in Python stdlib, true read-only open mode, easy to submit/share | Fewer features, single-writer (irrelevant here) | ✅ **Recommended** |
| PostgreSQL | Powerful, real roles/permissions | Server install, configuration, more moving parts for a demo | ❌ Not justified for ~100k rows |

**Decision:** SQLite. The dataset is small (~100 MB as a DB file without geolocation) and the workload is read-only.

### 6.2 Table design (proposed)

Table names drop the `olist_` prefix and `_dataset` suffix, for readability in generated SQL (shorter = fewer LLM mistakes).

| Table | Source CSV | Primary key | Foreign keys |
|---|---|---|---|
| `customers` | `olist_customers_dataset` | `customer_id` | — |
| `orders` | `olist_orders_dataset` | `order_id` | `customer_id` → `customers.customer_id` |
| `sellers` | `olist_sellers_dataset` | `seller_id` | — |
| `category_translation` | `product_category_name_translation` | `product_category_name` | — |
| `products` | `olist_products_dataset` | `product_id` | `product_category_name` → `category_translation.product_category_name` (soft: see note) |
| `order_items` | `olist_order_items_dataset` | (`order_id`, `order_item_id`) | `order_id` → `orders`, `product_id` → `products`, `seller_id` → `sellers` |
| `order_payments` | `olist_order_payments_dataset` | (`order_id`, `payment_sequential`) | `order_id` → `orders` |
| `order_reviews` | `olist_order_reviews_dataset` | (`review_id`, `order_id`) — see §6.3 | `order_id` → `orders` |
| `geolocation` *(optional)* | `olist_geolocation_dataset` | surrogate or zip prefix (after aggregation) | none (zip prefix joins are informal) |

**Notes**

- **Verified in Phase 1:** 2 categories used by products are missing from the translation file (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`), and 610 products have no category at all. Decision: add the 2 missing categories manually to `category_translation` during the build (logged in the build report), keep `products.product_category_name` nullable so the foreign key can be enforced, and use `LEFT JOIN` with a fallback label in category queries. The English names given to the 2 added categories are `pc_gamer` and `portable_kitchen_food_preparers` (chosen for this project; they are not part of the Olist translation file).
- Define the schema in an explicit **`schema.sql`** file (DDL) instead of letting pandas auto-create tables. This is how primary keys, foreign keys, and column types are controlled and documented.
- Enable `PRAGMA foreign_keys = ON` during the import so FK violations are caught during build (not at query time).

### 6.3 Handling `order_reviews` keys

**Verified in Phase 1:** (`review_id`, `order_id`) is unique (0 duplicates), although 1,603 rows share a `review_id` and 547 orders have more than one review. 

- **Decision:** use (`review_id`, `order_id`) as the composite primary key. No surrogate key is needed.

Document this in the schema catalog; business questions like "average review score" should be computed per review row, and the catalog should state that.

### 6.4 Data cleaning and preparation

| Step | Action |
|---|---|
| 1. Load | Read each CSV with explicit dtypes (IDs as strings; avoid numeric inference on zip prefixes — leading zeros) |
| 2. Rename | `lenght` → `length`; keep every other column name unchanged (do not invent columns) |
| 3. Dates | Parse timestamp columns; write as ISO text; keep NULLs |
| 4. Duplicates | Check key uniqueness per table; drop exact duplicate rows only; log how many |
| 5. Text normalization | Strip whitespace in categorical columns; keep original case of IDs |
| 6. Referential checks | Count orphan rows (e.g., items whose product is missing) *before* loading; decide drop vs. keep per case and log it. Phase 1 found **0 orphan rows**, so foreign keys can be enforced during the load |
| 6b. Missing categories | Insert the 2 categories absent from the translation file (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`) into `category_translation` and log it |
| 7. Types | Prices/freight/payment values as REAL; counts as INTEGER |
| 8. Derived columns | **Do not add derived columns in the base tables** (keeps the schema faithful to the dataset). Derived metrics are SQL expressions, or optionally views (see §6.6) |
| 9. Validate | Compare row counts to the CSVs; print a build report (counts, dropped rows, FK check result) |

### 6.5 Indexes

| Index | Reason |
|---|---|
| `orders(customer_id)` | Join to customers |
| `orders(order_status)` | Frequent filter |
| `orders(order_purchase_timestamp)` | Date-based analysis |
| `order_items(product_id)` | Join to products |
| `order_items(seller_id)` | Join to sellers |
| `order_payments(payment_type)` | Group-by on payment type |
| `order_reviews(order_id)` | Join to orders |
| `products(product_category_name)` | Category joins/groups |
| `customers(customer_unique_id)` | Distinct-customer counts |
| `customers(customer_state)`, `sellers(seller_state)` | Geographic grouping |

(Primary keys are indexed automatically.)

### 6.6 Optional views (use sparingly)

A small number of **documented views** can reduce LLM errors on tricky metrics, e.g. an `order_totals` view (one row per order with item total, freight total, payment total) that avoids the row-multiplication trap. Views are *optional*: add them only if SQL evaluation (Phase 15) shows the LLM repeatedly gets the multi-join cases wrong. If added, they must appear in `explain_schema`, and must not hide the original tables.

### 6.7 ER diagram

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : contains
    ORDERS ||--o{ ORDER_PAYMENTS : "paid by"
    ORDERS ||--o{ ORDER_REVIEWS : "reviewed in"
    PRODUCTS ||--o{ ORDER_ITEMS : "appears in"
    SELLERS ||--o{ ORDER_ITEMS : sells
    CATEGORY_TRANSLATION ||--o{ PRODUCTS : "names category of"

    CUSTOMERS {
        TEXT customer_id PK
        TEXT customer_unique_id
        TEXT customer_zip_code_prefix
        TEXT customer_city
        TEXT customer_state
    }
    ORDERS {
        TEXT order_id PK
        TEXT customer_id FK
        TEXT order_status
        TEXT order_purchase_timestamp
        TEXT order_approved_at
        TEXT order_delivered_carrier_date
        TEXT order_delivered_customer_date
        TEXT order_estimated_delivery_date
    }
    ORDER_ITEMS {
        TEXT order_id PK
        INTEGER order_item_id PK
        TEXT product_id FK
        TEXT seller_id FK
        TEXT shipping_limit_date
        REAL price
        REAL freight_value
    }
    ORDER_PAYMENTS {
        TEXT order_id PK
        INTEGER payment_sequential PK
        TEXT payment_type
        INTEGER payment_installments
        REAL payment_value
    }
    ORDER_REVIEWS {
        TEXT review_id PK
        TEXT order_id PK, FK
        INTEGER review_score
        TEXT review_comment_title
        TEXT review_comment_message
        TEXT review_creation_date
        TEXT review_answer_timestamp
    }
    PRODUCTS {
        TEXT product_id PK
        TEXT product_category_name FK
        INTEGER product_name_length
        INTEGER product_description_length
        INTEGER product_photos_qty
        REAL product_weight_g
        REAL product_length_cm
        REAL product_height_cm
        REAL product_width_cm
    }
    SELLERS {
        TEXT seller_id PK
        TEXT seller_zip_code_prefix
        TEXT seller_city
        TEXT seller_state
    }
    CATEGORY_TRANSLATION {
        TEXT product_category_name PK
        TEXT product_category_name_english
    }
```

### 6.8 Schema catalog (feeds `explain_schema`)

Besides the DDL, maintain a hand-written **schema catalog** (`configs/schema_descriptions.yaml`) containing:

- Table description (one sentence).
- Column description, type, nullability, and **allowed values** for categorical columns (`order_status`, `payment_type`).
- Relationships (join paths in plain language).
- **Business-metric conventions** (what "customers", "revenue", "order value", "late delivery" mean).
- Known pitfalls (row multiplication, NULL dates, data range). Verified facts to document: 775 orders have no order item; 8 `delivered` orders have a NULL delivery date; 610 products have no category; 99,441 `customer_id` but only 96,096 `customer_unique_id`; data ends on 2018-10-17; review comment columns are mostly NULL.

At runtime `explain_schema` combines the catalog with live introspection (`PRAGMA table_info`, `PRAGMA foreign_key_list`) so that descriptions can never drift from the real DB; a test fails if the catalog mentions a column that does not exist.

---

### 6.9 Build results (Phase 2, completed)

The database is built with one command from the project root:

```
python data_prep/build_database.py
```

Optional arguments: `--raw-dir`, `--db-path`, `--schema` (the defaults point to `data/raw/`, `data/processed/olist.db` and `data_prep/schema.sql`). The script builds a temporary file (`olist.db.tmp`) and renames it to `olist.db` only if every check passes (exit code 0). The report is saved to `data/processed/build_report.txt`.

| Check | Result |
|---|---|
| Rows loaded | `category_translation` 73 (71 + 2 added), `customers` 99,441, `sellers` 3,095, `products` 32,951, `orders` 99,441, `order_items` 112,650, `order_payments` 103,886, `order_reviews` 99,224; 0 exact duplicate rows dropped |
| Foreign keys | Loaded with `PRAGMA foreign_keys = ON`; `PRAGMA foreign_key_check` returns 0 violations; `integrity_check` = ok |
| Sanity queries | `delivered` 96,478; `canceled` 625; distinct `customer_unique_id` 96,096; 775 orders without items; 8 `delivered` orders with NULL delivery date; 610 products without category; 547 orders with more than one review; all equal to the Phase 1 values |
| Date range | `order_purchase_timestamp` from 2016-09-04 21:15:19 to 2018-10-17 17:30:18 (ISO text) |
| Database size | About 131 MB |
| Rebuild from scratch | Deleting `olist.db` and rerunning the command gives the same report |
| Manual verification | `data_prep/manual_checks.py` compares 10 aggregate queries (SQL on `olist.db` vs pandas on the raw CSVs): 10/10 identical |

Implementation notes: all CSV columns are first read as strings (no numeric inference on IDs or zip prefixes; the zip prefixes had already lost their leading zeros in the CSV and are kept as published), the 2 `lenght` columns are renamed, and the 2 missing categories are inserted before `products` is loaded so the foreign key can be enforced.

### 6.10 Schema catalog implementation results (Phase 6, completed)

- `configs/schema_descriptions.yaml` documents every table and column, category values, foreign-key join descriptions, business metric conventions, and verified dataset pitfalls.
- `src/assistant/database/schema_catalog.py` reads live table, view, column, primary-key, and foreign-key metadata using a separate SQLite `mode=ro` connection. It does not use the SQL executor connection because its authorizer blocks `PRAGMA`.
- `explain_schema(db_path, table_name=None)` returns a compact overview; supplying a table name returns full column descriptions and metadata. Neither form returns business row data.
- The merge fails explicitly if catalog tables, columns, or relationships differ from the live database, including stale catalog entries.
- Verified against the built `olist.db`: 8 tables, 47 columns, and 7 foreign-key relationships. The focused schema-catalog suite passes (12 tests), including complete column and relationship consistency checks.

---

## 7. Policy Knowledge Base Design

### 7.1 Documents

**Recommended: 6 documents**, one per topic listed in the requirements. This is large enough for meaningful retrieval and small enough to author carefully.

| File | Topic | Must contain (examples) |
|---|---|---|
| `refund_policy.md` | Refunds | Eligibility, refund window, refund method, timing, exclusions |
| `delivery_policy.md` | Delivery | Shipping timelines, estimated delivery date, late delivery handling, tracking |
| `cancellation_policy.md` | Cancellations | Cancel before approval / before shipping / **after shipping** (not possible → return process), seller-initiated cancellations |
| `payment_policy.md` | Payments | Accepted methods (credit card, boleto, voucher, debit card), installments, payment failures |
| `return_policy.md` | Returns | Return window, condition of goods, return shipping cost, defective items |
| `customer_support_policy.md` | Support | Channels, response times, escalation, complaint handling |

**Authoring rules**

- Keep each document **400–900 words**, with clear `##` headings and short paragraphs (one rule per paragraph/bullet).
- **Make policies consistent with the dataset** (e.g., mention the same payment types and order statuses that exist in the data), so combined questions make sense.
- Include concrete, testable rules (numbers of days, conditions) rather than vague text; this makes evaluation possible.
- Add a couple of **deliberate overlaps/near-duplicates** between documents (e.g., refund vs. return, cancel vs. refund) so retrieval evaluation is realistic.
- Include a front-matter header and a line stating the document is **fictional, for academic use**.
- **Headings are not numbered** (`## Cancellation after shipping`, not `## 3. Cancellation after shipping`), so that the heading slug equals the chunk ID used in §7.3 and in the evaluation sets (`cancellation_policy#cancellation-after-shipping`).

**Shared rules (all 6 documents must use exactly these values)**

| Rule | Value |
|---|---|
| Order statuses | `created`, `approved`, `invoiced`, `processing`, `shipped`, `delivered`, `canceled`, `unavailable` (same as the dataset) |
| Customer cancellation | Allowed while the status is `created`, `approved`, `invoiced` or `processing`; not allowed from `shipped` |
| Cancellation confirmation | Within 24 hours |
| Seller-initiated cancellation | Within 3 business days after approval, only if the item cannot be supplied |
| Unpaid order (e.g., boleto) | Canceled automatically after 3 days |
| Refund | Within 10 business days, through the original payment method, freight included; voucher payments are returned as voucher credit |
| Return window (change of mind) | 7 days after delivery (the customer must request the return within 7 days) |
| Defective, damaged or wrong item | Reported within 30 days after delivery; replacement or refund, at the customer's choice |
| Order not delivered | Refund or new shipment possible 15 days after the estimated delivery date; no automatic compensation for a late delivery |
| Refund clock (10 business days) starts | Cancellation: when confirmed · Return: when the seller receives and accepts the item · Not delivered: when the request is approved |
| Return process | Support answers within 2 business days; customer ships within 5 days after authorization; seller inspects within 3 business days after receipt |
| Return shipping cost | Change of mind: paid by the customer · Defective, damaged or wrong item: paid by the marketplace |
| Non-returnable items (change of mind) | Made-to-order or personalized, perishable, opened hygiene products |
| Made-to-order items | Exception to the cancellation rule: cancelable only while `created`, `approved` or `invoiced`, not from `processing` |
| Shipping | Seller hands the package to the carrier within 3 business days after approval; estimated delivery date is shown at checkout (usually 7 to 20 calendar days) and never changes |
| Several packages | The order becomes `shipped` when the first package is handed to the carrier, and `delivered` when all packages are delivered |
| Failed delivery / refused package | 3 delivery attempts, then the package returns to the seller; handled as a return |
| Delivered but not received | Reported within 7 days after the delivery date |
| Address change | Only while the status is `created`, `approved`, `invoiced` or `processing` |
| Currency | Brazilian reais (BRL) |
| Accepted payment methods | `credit_card`, `boleto`, `voucher`, `debit_card` only |
| Installments | Credit card only, up to 12, minimum R$ 10 each; the marketplace adds no interest |
| Boleto | Valid 3 days; a boleto paid before it expires is honored; payment confirmed within 2 business days after being paid |
| Voucher | Valid 12 months, not convertible to cash, used first when combined with another method |
| Payment failure | 3 days to retry or change method, then automatic cancellation; duplicate charge refunded within 10 business days |
| Order status and payment | `created` = not paid yet · `approved` = payment confirmed · `invoiced` = invoice issued · `processing` = seller prepares the package |
| Support channels | E-mail/contact form, chat, phone; Portuguese and English; chat and phone Monday to Friday, 9:00 to 18:00 (Brasília time) |
| Support response times | Chat 15 minutes · E-mail and requests 2 business days · Suspected fraud or unknown charge 24 hours · Cancellation confirmation 24 hours |
| Escalation | Supervisor gives a final answer within 5 business days |
| Seller disputes | If the seller does not answer within 2 business days, the marketplace decides |
| Missing order number | Support explains the general rules but cannot decide on a specific order |

### 7.2 Document structure (template)

```
---
doc_id: cancellation_policy
title: Order Cancellation Policy
version: 1.0
last_updated: 2026-01-01
language: en
---

# Order Cancellation Policy

## Scope
## Cancellation before shipping
## Cancellation after shipping
## Seller-initiated cancellation
## Refund after cancellation
## Exceptions
```

### 7.3 Loading, chunking, metadata

| Step | Design |
|---|---|
| **Loading** | Read all `.md` files in `data/policies/`; parse front matter; validate that required fields exist |
| **Chunking** | Split **by heading/section first** (a section = a natural policy rule group). If a section exceeds ~250 words, split further by paragraph with a small overlap (1 sentence). Typical chunk: 80–250 words |
| **Chunk ID** | Stable and human-readable: `doc_id#section-slug` (e.g., `cancellation_policy#cancellation-after-shipping`). If a long section needs multiple chunks, retain that ID for the first chunk and append `-2`, `-3`, etc. to subsequent chunks. Stable IDs matter because the evaluation set refers to them |
| **Metadata per chunk** | `chunk_id`, `doc_id`, `title`, `section_heading`, `version`, `source_path`, `char_start/char_end` (optional) |
| **Context in chunk text** | Prepend `"{title} — {section_heading}"` to the text that is indexed, so a chunk about "Cancellation after shipping" is findable even if the body never repeats the phrase |
| **Persistence** | Chunks saved to `data/processed/policy_chunks.jsonl`; index (BM25 tokens or embeddings) rebuilt by `scripts`-style command in `data_prep` |

### 7.4 Retrieval approaches compared

| Approach | How it works | Strengths | Weaknesses | Role |
|---|---|---|---|---|
| **Keyword search** | Match query words to chunk words | Trivial to build, transparent | No ranking by importance; no synonyms; sensitive to word forms | ❌ Not enough alone |
| **TF-IDF / BM25** | Weighted term matching (BM25 adds length normalization and saturation) | Fast, no model, strong baseline on small, domain-specific text, explainable scores | No semantics: "money back" ≠ "refund" | ✅ **Baseline (MVP)** |
| **Embedding-based semantic search** | Encode query and chunks with a sentence-embedding model; cosine similarity | Handles paraphrase and synonyms | Needs a model download; scores less interpretable; can return plausible-but-wrong passages | ✅ **Advanced (optional)** |
| **Hybrid (BM25 + embeddings)** | Combine rankings (e.g., reciprocal rank fusion) | Usually best accuracy | More code and tuning | Optional stretch |

**Recommendation:** start with **BM25** (a small library such as `rank_bm25`) over section-level chunks. Evaluate (Precision@K, Recall@K, MRR). **Only if** the evaluation shows meaningful failures on paraphrased questions, add a Sentence-Transformers retriever (a small model such as `all-MiniLM-L6-v2`, ~22M parameters) behind the same interface, and compare the two in the final report. With ~6 documents (~40–60 chunks), embeddings can be stored in a plain NumPy file; **no vector database is needed**.

### 7.5 Retrieval behavior and "no relevant policy"

- `search_policies` returns the top-K chunks (default K = 3) with `score` and metadata.
- A **minimum score threshold** (calibrated on the retrieval test set) decides whether the result is "relevant". Below the threshold → return an empty result with a `no_relevant_policy` flag.
- On empty/low-confidence retrieval, the assistant answers: *"I could not find a policy that covers this question"* and may suggest contacting support. It must **not** answer from general knowledge or invent rules.
- BM25 scores are not normalized across queries, so calibrate the threshold empirically (e.g., choose the value that best separates answerable from unanswerable test questions), and re-calibrate if the retriever changes.
- `policy.min_score` is currently `0.3`. A fixed BM25 score cannot separate on-topic from off-topic questions here (an off-topic "Delete all orders" scored 5.5 because "orders" occurs in the policies, while a valid "What is the cancellation policy?" scores about 0.5), so the threshold only removes questions with no matching words. Relevance is judged by the answer step (§11.6): the model sets `answerable: false` when the passages do not answer the question, and the assistant then abstains and shows no sources. The threshold was checked against the 48-question gold set in Phase 11 (§18.3.1).

### 7.6 Citing sources

The final answer includes a source line per used chunk in a fixed format:

> *Source: Order Cancellation Policy (`cancellation_policy`), section "Cancellation after shipping"*

The API response also returns structured sources (`doc_id`, `title`, `section`, `chunk_id`, `score`, short snippet) so the UI can render them. The answer-generation prompt requires that policy statements be limited to the retrieved text and that each policy claim be attributable to a retrieved chunk.

### 7.7 Authoring results (Phase 3, completed)

The 6 documents are in `data/policies/`. Each has a front-matter header, unnumbered `##` headings and the line stating that it is fictional.

| Document | Words (without front matter) |
|---|---|
| `cancellation_policy.md` | 612 |
| `customer_support_policy.md` | 572 |
| `delivery_policy.md` | 608 |
| `payment_policy.md` | 616 |
| `refund_policy.md` | 643 |
| `return_policy.md` | 556 |

**Contradiction review.** The numbers, statuses and conditions of the 6 documents were compared against the shared rules table in §7.1. Five inconsistencies were found and fixed before closing the phase:

| Inconsistency | Fix |
|---|---|
| Cancellation said no cancellation after `shipped`, but also allowed canceling unshipped items of a partly shipped order | An order with several packages becomes `shipped` when the first package is handed over; no item can then be canceled (also stated in the delivery policy) |
| Made-to-order items could be canceled in `created` or `approved`, which left `invoiced` undefined | Cancelable in `created`, `approved` or `invoiced`; documented as the only exception to the cancellation rule |
| Boleto: "canceled if not confirmed within 3 days" conflicted with "confirmed within 2 business days after payment" | Wording changed to "if no payment is received within 3 days"; a boleto paid before it expires is honored |
| Refund said a return must be "returned" within 7 days, while the return policy lets the customer ship up to 5 days after authorization | Refund policy now says the return must be **requested** within 7 days and accepted by the seller |
| Same 3-day limit appeared with different verbs ("confirmed" vs "received") in cancellation and payment | Both documents use "received" |

Because the policies were written for this project, they are fictional (see §1). Chunk IDs follow the heading slugs (for example `cancellation_policy#cancellation-after-shipping`); the gold chunk IDs of the retrieval evaluation (§18.3) must be re-validated whenever a heading changes.

### 7.8 Retrieval core results (Phase 5, completed)

- `src/assistant/retrieval/chunker.py` creates section-level chunks, stable heading-slug IDs, continuation suffixes for long sections, and title/section context.
- `data_prep/build_policy_index.py` rebuilds `data/processed/policy_chunks.jsonl` from the policy Markdown files. The generated index contains 51 chunks for the current six documents.
- `src/assistant/retrieval/bm25_retriever.py` loads the JSONL, ranks with BM25, supports an optional document filter, and returns structured results with a `no_relevant_policy` flag when scores fall below the configured threshold.
- Initial smoke evaluation: the expected chunk appears in the top three for 8 of 10 hand-picked questions; an off-topic CEO question is correctly rejected. The score threshold was lowered to `0.3` in Phase 10 (see §7.5) and was checked on the retrieval gold set in Phase 11 (§18.3.1).
- At Phase 5 completion, the focused chunker, retriever, loader, and full-suite tests passed (149 tests).

---

## 8. System Architecture

### 8.1 Component responsibilities

| Component | Responsibility | Talks to |
|---|---|---|
| **User interface** (Streamlit) | Collect the question; display answer, route, tools used, SQL, policy sources | Backend API (HTTP) |
| **Backend API** (FastAPI) | Validate requests, call the assistant orchestrator, format the response, handle errors, health check | UI, orchestrator |
| **Assistant orchestrator** | Controls the pipeline: route → plan → tool calls → answer. Deterministic control flow (not an open-ended agent loop) | Router, LLM client, MCP client |
| **LangChain layer** | Provides provider abstraction, prompt templates, structured output parsing, and retriever/tool adapters behind replaceable interfaces | LangChain chat models and retrievers |
| **LangGraph workflow** | Runs a bounded state graph for `sql`, `policy`, `both`, SQL repair, answer composition, and trace creation | LangChain LLM/tool abstractions and MCP client |
| **Query router** | Predict `sql` / `policy` / `both` (+ confidence). Pluggable: rule-based baseline, TF-IDF classifier, fine-tuned transformer | Orchestrator |
| **LLM client** | One thin wrapper over the chosen LLM provider (local or hosted). Used for SQL generation, SQL repair, and final answer generation | Orchestrator |
| **SQL generation component** | Builds the prompt (schema context + rules + question), calls the LLM, extracts a single SQL statement; runs the repair loop on errors | LLM client, MCP client (`explain_schema`, `run_sql`) |
| **MCP client** | Connects to the MCP server, lists tools, calls them, converts results/errors to Python objects | MCP server |
| **MCP server** | Exposes `run_sql`, `search_policies`, `explain_schema`. **Thin layer**: validates input and delegates to core modules | Database module, retrieval module |
| **SQL database** (SQLite file) | Stores Olist data; opened **read-only** by the server | MCP server (via database module) |
| **Policy document storage** | Markdown files + chunk file + search index | MCP server (via retrieval module) |
| **Response generation component** | LLM call that composes the final answer from *only* the tool outputs; enforces citation and "no invention" rules | LLM client |

### 8.2 Key architectural decisions

1. **Pipeline over free-form agent.** The orchestrator follows a fixed pipeline (router decides which tools run). This is easier to test, debug, and evaluate, and it makes the router experiment meaningful (the router *really* controls tool selection). The LLM does language work (SQL writing, answer writing), not control flow.
2. **MCP server as a boundary.** All data access goes through MCP tools, as the professor requires. The server is a thin adapter; the real logic lives in plain Python modules (`database/`, `retrieval/`) that are unit-testable without MCP.
3. **MCP transport: stdio.** The backend launches the MCP server as a subprocess and talks to it over stdio — the simplest transport, with no ports or networking to configure. The server uses the pinned MCP Python SDK version in `requirements.txt`; its standalone runner and stdio client flow are smoke-tested. The same server can also be attached to any other MCP client for the demo (optional), showing that the tools are a reusable interface.
4. **LangChain and LangGraph are framework layers, not replacements for core logic.** LangChain standardizes LLM models, prompts, structured outputs, and tool adapters. LangGraph implements only a bounded state machine for routing and tool orchestration. SQL safety, policy retrieval, database access, and MCP tool contracts remain plain, independently tested Python modules.
4. **LLM provider abstraction.** One `LLMClient` interface; provider chosen in configuration (see §14). The assistant must work with a local model and with a hosted API by changing one setting.
5. **Router is a plug-in.** The orchestrator depends on a `Router` interface (`predict(question) -> label, confidence`). Baseline, classical ML, and fine-tuned models all implement it. The assistant works before fine-tuning exists.
6. **Stateless MVP.** Each `/chat` request is independent. Conversation memory is an optional extension.

### 8.3 Communication summary

```
UI --HTTP/JSON--> FastAPI --function call--> Orchestrator
Orchestrator --function call--> Router, LLM client
Orchestrator --function call--> MCP client --MCP over stdio--> MCP server
MCP server --function call--> database module (SQLite, read-only) / retrieval module (policy index)
```

---

## 9. Architecture Diagrams

### 9.1 Component architecture

```mermaid
flowchart LR
    U[User] --> UI[Streamlit UI]
    UI -->|HTTP JSON| API[FastAPI Backend]
    API --> ORC[Assistant Orchestrator]

    ORC --> RT[Query Router<br/>baseline / fine-tuned]
    ORC --> LLM[LLM Client<br/>local or hosted]
    ORC --> MC[MCP Client]

    MC -->|MCP stdio| MS[MCP Server]
    MS --> T1[run_sql]
    MS --> T2[search_policies]
    MS --> T3[explain_schema]

    T1 --> DBM[Database module<br/>validator + read-only executor]
    T3 --> DBM
    T3 --> CAT[Schema catalog YAML]
    DBM --> DB[(SQLite olist.db)]
    T2 --> RET[Retrieval module<br/>BM25 / optional embeddings]
    RET --> POL[(Policy chunks + index)]
    POL --- DOCS[Policy .md files]

    ORC -.logs.-> LOG[(Logs)]
```

### 9.2 Sequence — SQL-only question

*"How many orders were delivered?"*

```mermaid
sequenceDiagram
    actor User
    participant UI as Streamlit UI
    participant API as FastAPI
    participant ORC as Orchestrator
    participant RT as Router
    participant LLM as LLM
    participant MCP as MCP Server
    participant DB as SQLite (read-only)

    User->>UI: "How many orders were delivered?"
    UI->>API: POST /chat {question}
    API->>ORC: answer(question)
    ORC->>RT: predict(question)
    RT-->>ORC: sql (confidence 0.97)
    ORC->>MCP: explain_schema()
    MCP-->>ORC: schema + conventions
    ORC->>LLM: prompt(schema, rules, question)
    LLM-->>ORC: SELECT COUNT(*) FROM orders WHERE order_status='delivered'
    ORC->>MCP: run_sql(query)
    MCP->>MCP: validate (SELECT only, allowlist, LIMIT)
    MCP->>DB: execute (read-only, timeout)
    DB-->>MCP: rows
    MCP-->>ORC: columns, rows, row_count
    ORC->>LLM: compose answer from SQL result only
    LLM-->>ORC: "96,478 orders were delivered."
    ORC-->>API: answer + route + tools_used + sql
    API-->>UI: JSON
    UI-->>User: answer, SQL shown, tools listed
```

### 9.3 Sequence — Policy-only question

*"Can a customer cancel an order after shipping?"*

```mermaid
sequenceDiagram
    actor User
    participant UI as Streamlit UI
    participant API as FastAPI
    participant ORC as Orchestrator
    participant RT as Router
    participant LLM as LLM
    participant MCP as MCP Server
    participant IDX as Policy index

    User->>UI: "Can a customer cancel an order after shipping?"
    UI->>API: POST /chat {question}
    API->>ORC: answer(question)
    ORC->>RT: predict(question)
    RT-->>ORC: policy (confidence 0.93)
    ORC->>MCP: search_policies(query, top_k=3)
    MCP->>IDX: BM25 search
    IDX-->>MCP: ranked chunks + scores
    MCP-->>ORC: chunks with doc_id, section, score
    alt relevant chunks found (score >= threshold)
        ORC->>LLM: compose answer from retrieved chunks only
        LLM-->>ORC: answer + source citation
    else nothing relevant
        ORC-->>ORC: "No policy found" answer (no LLM invention)
    end
    ORC-->>API: answer + route + tools_used + policy_sources
    API-->>UI: JSON
    UI-->>User: answer, source document shown
```

### 9.4 Sequence — Combined question

*"How many orders were canceled, and can customers cancel an order after shipping?"*

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant ORC as Orchestrator
    participant RT as Router
    participant LLM as LLM
    participant MCP as MCP Server
    participant DB as SQLite (read-only)
    participant IDX as Policy index

    User->>API: POST /chat {question}
    API->>ORC: answer(question)
    ORC->>RT: predict(question)
    RT-->>ORC: both (confidence 0.91)
    ORC->>LLM: split into SQL sub-question and policy sub-question
    LLM-->>ORC: sql_part, policy_part
    par SQL branch
        ORC->>MCP: explain_schema()
        MCP-->>ORC: schema
        ORC->>LLM: generate SQL for sql_part
        LLM-->>ORC: SELECT COUNT(*) FROM orders WHERE order_status='canceled'
        ORC->>MCP: run_sql(query)
        MCP->>DB: execute
        DB-->>MCP: rows
        MCP-->>ORC: result
    and Policy branch
        ORC->>MCP: search_policies(policy_part)
        MCP->>IDX: BM25 search
        IDX-->>MCP: chunks
        MCP-->>ORC: chunks
    end
    ORC->>LLM: compose one answer from SQL result + policy chunks only
    LLM-->>ORC: merged answer with SQL figure and policy citation
    ORC-->>API: answer + both tool traces
    API-->>User: JSON (answer, sql, sources)
```

> The "par" branches may simply run sequentially in the MVP; parallel execution is an optimization.

---

## 10. MCP Tools Description

The MCP server (built with the **official MCP Python SDK**, package `mcp`, using its high-level server API) registers exactly three tools. Each tool has: a clear name, a precise natural-language description (the LLM/clients read it), a typed input schema, and a structured output. Tool functions are **thin wrappers** that validate arguments and call core modules.

### 10.1 `run_sql`

| Aspect | Specification |
|---|---|
| **Purpose** | Execute one safe, read-only SQL query against the Olist SQLite database |
| **Input** | `query` (string, required), `max_rows` (int, optional, default 100, capped by server config) |
| **Pipeline** | 1) parse & validate (§19) → 2) execute on a read-only connection with timeout → 3) fetch at most `max_rows + 1` rows (row limit and `truncated` flag; the SQL is not rewritten) → 4) serialize rows |
| **Success output** | `{ "columns": [...], "rows": [[...], ...], "row_count": n, "truncated": bool, "executed_sql": "..." }` |
| **Error output** | `{ "error": { "type": "validation_error" \| "sql_error" \| "timeout", "message": "...", "hint": "..." } }` with the MCP error flag set, so the orchestrator can trigger a repair attempt |
| **Never does** | Write, create, alter, drop, attach, pragma-modify, multi-statement execution, load extensions |

Example call and result:

```json
{ "tool": "run_sql",
  "arguments": { "query": "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'" } }
```
```json
{ "columns": ["delivered_orders"], "rows": [[96478]], "row_count": 1,
  "truncated": false, "executed_sql": "SELECT COUNT(*) AS delivered_orders FROM orders WHERE order_status = 'delivered'" }
```

### 10.2 `search_policies`

| Aspect | Specification |
|---|---|
| **Purpose** | Retrieve the most relevant policy passages for a question |
| **Input** | `query` (string, required), `top_k` (int, optional, default 3, max 10), `doc_id` (string, optional filter) |
| **Output** | `{ "results": [ { "chunk_id", "doc_id", "title", "section", "text", "score" } ], "no_relevant_policy": bool }` |
| **Behavior** | Runs the configured retriever (BM25 baseline); applies the relevance threshold; returns an empty list with `no_relevant_policy = true` when nothing passes |
| **Never does** | Generate text, summarize, or answer; it only retrieves |

Example:

```json
{ "tool": "search_policies",
  "arguments": { "query": "cancel an order after it has shipped", "top_k": 3 } }
```
```json
{ "results": [ { "chunk_id": "cancellation_policy#cancellation-after-shipping",
                 "doc_id": "cancellation_policy",
                 "title": "Order Cancellation Policy",
                 "section": "Cancellation after shipping",
                 "text": "…",
                 "score": 7.42 } ],
  "no_relevant_policy": false }
```

### 10.3 `explain_schema`

| Aspect | Specification |
|---|---|
| **Purpose** | Describe the database: tables, columns, types, meanings, allowed values, relationships, conventions |
| **Input** | `table_name` (string, optional): if omitted, returns a compact overview of all tables; if given, returns full detail for that table |
| **Output** | Structured text/JSON: table descriptions, columns (name, type, nullable, description, allowed values), primary/foreign keys, join paths, business-metric conventions, pitfalls |
| **Source** | Merge of live DB introspection (truth for names/types/keys) and the hand-written catalog (meanings, conventions) |
| **Never does** | Return row data (except tiny, curated value lists such as the allowed `order_status` values) |

### 10.4 Server-level requirements

- **Allowed tables:** only the project tables; internal SQLite tables (`sqlite_master`, etc.) are blocked for `run_sql`.
- **Logging:** each tool call logged with tool name, arguments (query text), duration, outcome. Never log secrets.
- **Errors:** never crash the server; convert exceptions to structured tool errors.
- **Configuration:** DB path, policy paths, limits (row cap, timeout, `top_k` max) read from `configs/settings.yaml` / environment.
- **Testing:** tools tested directly as Python functions (unit tests) *and* through a real MCP client session (one integration test).

### 10.5 Implementation results (Phase 4, completed)

The SQL tool core is in `src/assistant/database/` and knows nothing about MCP or the LLM.

| File | Role |
|---|---|
| `connection.py` | `read_only_connection(db_path, timeout_s)`: URI `mode=ro`, `PRAGMA query_only = ON`, authorizer (only SELECT, READ, FUNCTION and recursive CTE actions; blocks `sqlite_*` tables and the functions `load_extension`, `readfile`, `writefile`, `edit`), timeout through a progress handler (default 5 s, counted from the moment the connection is opened, so one connection per query) |
| `sql_validator.py` | `validate_sql(sql)`: sqlglot (SQLite dialect); one statement only; SELECT / UNION / INTERSECT / EXCEPT only; no write or admin node anywhere in the tree; table allowlist (the 8 project tables plus CTE names); no schema prefix; max 5,000 characters; returns the original SQL without the trailing `;` |
| `executor.py` | `execute_query(sql, db_path, max_rows=100, timeout_s=5)`: validate, run, `fetchmany(max_rows + 1)`; returns the result dict of §10.1 or an error of type `validation_error`, `sql_error` or `timeout`; `max_rows` is capped at 1,000; a missing database file raises `FileNotFoundError` (setup problem, not a query problem) |

Decisions taken during Phase 4:

| Topic | Decision |
|---|---|
| Row limit | Done in the executor with `fetchmany(max_rows + 1)` and a `truncated` flag, not by rewriting the SQL (simpler, and the executed SQL is exactly the validated SQL) |
| Executed SQL | The original text (without trailing `;`), not a SQL regenerated by sqlglot |
| Safety refusals | Returned as `validation_error`, never repaired (§12.6); this includes refusals coming from the authorizer |
| Introspection | The authorizer denies `PRAGMA`, so `explain_schema` (Phase 6) must use its own introspection connection |
| Configuration | `max_rows`, the cap and the timeout are function parameters with defaults; the MCP tool (Phase 7) will pass the values from `settings.yaml` |
| Dependency | `sqlglot` is pinned in `requirements.txt` (30.36.0) |
| Test setup | `pytest.ini` sets `pythonpath = src`, so tests import the package as `assistant.…` |

Test results: 113 tests pass in total (19 for `connection.py`, 56 for `sql_validator.py`, 33 for `executor.py`, 5 from Phase 0). The tests on the real database (`delivered` 96,478; `canceled` 625; 96,096 distinct customers; 775 orders without items; the file hash of `olist.db` is identical before and after the attack queries) are skipped automatically if `olist.db` is not built.

### 10.6 MCP server results (Phase 7, completed)

- `src/assistant/mcp_server/server.py` registers exactly `run_sql`, `search_policies`, and `explain_schema` with the official MCP Python SDK (`mcp==1.30.0`); the server uses stdio.
- `src/assistant/mcp_server/tools.py` is the configuration-checked adapter to the existing executor, BM25 retriever, and schema catalog. It validates configured row/top-K limits and fails at startup if the database, schema catalog, or generated policy chunks are unavailable or inconsistent.
- Expected SQL and schema failures return structured error details with the MCP `isError` flag; policy no-match remains a successful response with `no_relevant_policy: true`. Tool calls log arguments, outcomes, and durations without logging secrets.
- `python run_mcp_server.py` starts the server from a source checkout. The client-session integration test lists and calls all three tools; an additional stdio smoke test succeeded against the built local database and policy index.
- `tests/test_mcp_tools.py` covers direct wrappers, configured limits, structured errors, startup checks, and MCP session calls. At Phase 7 completion, the full suite passed 168 tests; the current full suite passes 176 tests.

---

## 11. Query Routing Design

### 11.1 Role

Given the user question, output one of `sql`, `policy`, `both`, plus a confidence value. The orchestrator uses the label to decide which tool branch(es) to run.

| Label | Meaning | Examples |
|---|---|---|
| `sql` | Answerable from database data (facts, counts, metrics) | "Top 5 sellers by revenue?", "Average review score in 2017?" |
| `policy` | Answerable from policy text (rules, procedures, eligibility) | "How long do I have to return an item?" |
| `both` | Needs a data fact **and** a rule | "How many orders were canceled and what is the cancellation policy?" |

**Labeling guidelines** (write them down; they make the dataset consistent):

- Label by **information needed**, not by words used. "Why are there so many canceled orders?" cannot be answered by either source → treat as out-of-scope handling (see §11.4), not as a fourth label.
- Questions about *rules* about a status (e.g., "can a *shipped* order be canceled?") are `policy`, even if the word "orders" appears.
- A question is `both` only if answering it fully requires **at least one SQL result and at least one policy passage**.

### 11.2 Router implementations (ordered by effort)

| Level | Router | Description | Effort | Phase |
|---|---|---|---|---|
| R0 | **Rule-based baseline** | Keyword/pattern lists with priority rules | Very low | MVP |
| R1 | **TF-IDF + Logistic Regression** (scikit-learn) | Classical ML on the training set; fast, explainable | Low | Experiment baseline |
| R2 | **Fine-tuned small transformer** | e.g., DistilBERT-class model fine-tuned for 3-way classification | Medium | Experiment (main) |
| R3 | *(Optional)* **Zero/few-shot LLM router** | Prompt the LLM to classify | Low code, slower/costlier at runtime | Optional comparison |

### 11.3 Baseline rule-based router (initial implementation)

1. Normalize the question (lowercase, strip punctuation).
2. Compute two scores:
   - **SQL cues:** "how many", "count", "number of", "total", "average", "sum", "most", "highest", "lowest", "top", "per month/year", "by state/category/seller", "percentage", "list", numeric/date phrases ("in 2017").
   - **Policy cues:** "policy", "refund", "return", "cancel*" combined with modal verbs, "can a customer", "am I allowed", "eligible", "how long do", "deadline", "rules", "terms", "procedure", "what happens if", "warranty", support-related words.
3. Decision:
   - Both scores above threshold → `both`.
   - Only SQL → `sql`; only policy → `policy`.
   - Neither → default (`policy` or `sql` is arbitrary; better: return `both` with low confidence, so that the assistant tries tools and relies on its "no information" fallback).
4. Output a pseudo-confidence (e.g., the cue-score margin), useful for later error analysis.

**Known weaknesses (to document in the report):** keyword overlap ("cancel" appears in SQL and policy questions), paraphrase, conjunctions that look like `both` but are not. These failures motivate the fine-tuning experiment.

### 11.4 Edge cases

| Case | Handling |
|---|---|
| Ambiguous question ("Tell me about cancellations") | Router returns `both` (low confidence); assistant answers with the SQL count **and** policy, or asks a clarification if confidence is below a threshold (optional) |
| Out-of-scope question | Not a router label. The assistant tries the routed tool; empty/irrelevant results trigger a clear "cannot answer from available sources" response. The `no_relevant_policy` flag and SQL "unsupported question" status are the safety nets |
| Router wrong but tool still returns something | Mitigated by groundedness prompts and by showing the route and tools in the UI |
| Low-confidence prediction | Fallback to `both` (costlier but safer) — configurable |

### 11.5 Baseline router results (Phase 8, completed)

- `src/assistant/routing/base.py` defines the `Router` protocol and `RoutePrediction` (`label`, `confidence`); `RuleBasedRouter` implements it with normalized keyword/pattern cues and a configurable `both` fallback. Confidence is a simple evidence score, not a calibrated probability.
- `evaluation/router_baseline.jsonl` contains 44 hand-labeled questions, balanced across `sql` (15), `policy` (14), and `both` (15). It is a quick baseline set, not the larger held-out test/challenge split planned for the training experiment.
- Run `python -m evaluation.evaluate_router` from the repository root. The script prints accuracy and macro-F1, lists mistakes, and writes per-question predictions, per-class precision/recall/F1, and the confusion matrix to `evaluation/results/router_baseline.json` (committed so changes can be diffed).
- R0 first achieved **97.7% accuracy** and **0.978 macro-F1** on these 44 examples. The one error was “Can I see the count of orders by status?” (`sql` labeled, `both` predicted): `can I` is a policy cue even when the question only asks to view data. In Phase 11 the cue was narrowed so that `can/could/may I` followed by `see`, `view`, `show`, `list`, `count`, `know` or `get a list/count/breakdown` is no longer a policy cue; R0 now reaches **100% accuracy and macro-F1 1.000** on the quick set, and 7 new held-out phrasings (for example “Can I return a product after 30 days?” stays `policy`) are covered in `tests/test_router.py`.
- **Caveat:** this fix was made after seeing the quick set, so 100% on it overstates real accuracy. The unbiased comparison of R0, R1 and R2 uses the held-out test and challenge sets of Phase 13, and R0's lexical weaknesses (§11.3) remain the motivation for that experiment.

### 11.6 Orchestration results (Phase 9–10, completed)

- `assistant/orchestration/` holds the LangGraph workflow: `route → (split) → sql_generate → sql_execute ⇄ sql_repair → policy_search → compose`, with conditional edges for `sql`, `policy`, `both`, and error paths. SQL repair is limited to 2 retries, safety refusals (`validation_error`) are never repaired, and the recursion limit is 20, so there is no open-ended loop.
- `assistant/mcp_client/client.py` is a synchronous MCP client that keeps one stdio session open on a background event loop and exposes the same three methods as the tool handlers. Expected SQL failures come back as `{"error": ...}` so the repair loop can use them.
- `assistant/text2sql/generator.py` builds the schema prompt from `explain_schema` (once, at start-up) with 6 few-shot examples that are verified against the real database in tests, and handles `UNSUPPORTED`.
- When neither source can answer, the assistant returns a fixed message and makes no answer-LLM call. Statuses: `ok`, `no_policy_found`, `sql_failed`, `unsupported`, `error`.
- The 8 example questions of §3 run end to end on the real database in `tests/test_orchestrator.py`. A live run through the real MCP subprocess and Gemini answered SQL, policy, and combined questions correctly (for example 96,478 delivered orders; 625 canceled orders with the `cancellation-after-shipping` policy section cited).
- `claude-sonnet-5-5` rejects a non-default `temperature`, so none is set; Gemini runs at its default.

**Problems found in the first live run, and how they were fixed:**
- *"What is the cancellation policy?" ranked the `Scope` chunks of other documents first.* Cause: every document is a policy, so the word "policy" matched them all. Fix: `tokenize_query` drops "policy"/"policies" from a query unless nothing else remains; the document-name queries for cancellation, refund, return, delivery, and payment now return the right document in the top 3 (tested).
- *Off-topic questions ("What is the CEO's favorite color?", "Delete all orders") still listed irrelevant policy sources with status `ok`.* Cause: a BM25 score threshold cannot separate on-topic from off-topic (§7.5). Fix: the answer prompt now returns JSON `{answerable, answer, used_sources}`. If `answerable` is false the assistant abstains with status `unsupported` or `no_policy_found` and lists no sources; otherwise only the sources the answer used are returned. Malformed JSON is retried once.
- A request to delete, change, or create data is never executed. A deterministic guard (`guard` node) refuses imperatives such as "Delete all orders" or "Drop the orders table" before any LLM or tool call, with status `refused` and a clear read-only message (Phase 12). Questions that only mention such words ("Can I delete my order?", "How many orders were deleted?") are not refused. If the model nevertheless writes a write statement, the validator refuses it (also `refused`), and the read-only connection blocks any write.

---

## 12. Text-to-SQL Design

### 12.1 Recommended starting approach

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **General instruction-tuned LLM + schema prompting** | No training; flexible; handles new questions; fast to build | Needs a decent model; can hallucinate columns | ✅ **Start here** |
| Pretrained text-to-SQL model | Specialized | Often trained on benchmark schemas (Spider), weaker on custom business logic, harder to run | ⚠️ Optional comparison |
| Fine-tuned small text-to-SQL model | Can match a narrow domain | Needs a good (question, SQL) dataset; training cost; not needed for MVP | ❌ Not for first version (see §13) |

**Decision:** a **general instruction-tuned LLM with schema prompting and a few-shot example set**. Prefer a code-capable model (a 7B-class coder model run locally, or a hosted model). No fine-tuning for the first working version.

### 12.2 How the schema reaches the LLM

1. At assistant start-up, the orchestrator calls `explain_schema()` once and caches the result (the schema is static).
2. The SQL prompt contains, in this order:
   1. **Role and rules** (SQLite dialect, SELECT only, one statement, use only listed tables/columns, never guess column names).
   2. **Compact schema**: tables, columns with types, keys, join paths (the schema is small, so the **entire** schema fits in the prompt; no schema retrieval needed).
   3. **Conventions**: definitions (customers = `customer_unique_id`; allowed `order_status` values; "order value" definition; how to handle dates/"late"; data range 2016–2018).
   4. **Few-shot examples**: 8–12 curated (question, SQL) pairs covering count, aggregate, group-by, join, date, top-N, and the multi-join pitfall.
   5. **The user question** (or the SQL sub-question for `both`).
3. The LLM must output **only SQL** (or a structured "UNSUPPORTED: reason" token for questions the schema cannot answer).

### 12.3 Role of `explain_schema`

It is the **single source of truth** for what the model may use. Benefits: avoids hard-coding schema text in prompts; guarantees prompts match the real DB; lets the assistant answer "what data do you have?" questions directly; and lets you show the tool in the demo as a real MCP interaction (not decoration).

### 12.4 Validation (before execution)

Performed inside `run_sql` (and optionally earlier by the orchestrator for fast feedback):

1. Extract a single statement; reject multiple statements (semicolon-separated).
2. Parse with an SQL parser (SQLite dialect); reject on parse failure.
3. Allow only `SELECT` (and `WITH … SELECT`); reject anything else, including `PRAGMA`, `ATTACH`, `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `REPLACE`, `VACUUM`.
4. Check that all referenced tables are in the allowlist and no system tables are used.
5. Enforce a row limit in the executor: fetch at most `max_rows + 1` rows (default 100, hard cap 1000) and set `truncated`; the SQL is not rewritten.
6. (Optional) Check that referenced columns exist, to give a precise error message to the repair loop.

### 12.5 Safe execution

Read-only connection (URI `mode=ro`), `query_only` pragma, SQLite authorizer allowing only read operations, execution timeout (progress handler), row cap, no extension loading. Details in §19.

### 12.6 Returning results and handling errors

| Situation | Handling |
|---|---|
| Success | Return columns, rows, row count, truncation flag; the orchestrator passes a compact version (e.g., first 20 rows + row count) to the answer-generation prompt |
| Validation error (non-SELECT, unknown table) | **No repair for safety violations** — return a refusal-style message ("I can only run read-only questions") |
| SQL error (bad column, syntax) | **Repair loop: max 2 retries**. Send the LLM the question, the failed SQL, and the exact error; ask for a corrected query. After 2 failures return a graceful "I could not generate a valid query" |
| Empty result | The answer must say "no matching records" explicitly (not invent a number) |
| Unsupported question (needs data not in schema, e.g., "customer phone numbers") | The LLM emits `UNSUPPORTED`; assistant explains what data **is** available (using the schema description) |
| Timeout | Return an error; suggest narrowing the question |
| Ambiguity (e.g., "revenue") | The model uses the documented convention and **states the assumption** in the answer |

### 12.7 Known text-to-SQL pitfalls to cover with examples/tests

| Pitfall | Example | Mitigation |
|---|---|---|
| Valid SQL, wrong meaning | "customers" counted as `customer_id` rather than `customer_unique_id` | Convention in schema catalog + few-shot + gold tests |
| **Row multiplication** across 1-to-many joins | Summing `payment_value` after joining items and payments | Few-shot example with aggregation per order in a subquery/CTE; optional `order_totals` view |
| Wrong string literals | `'cancelled'` vs `'canceled'` | Allowed values in the catalog |
| NULL date handling | "average delivery time" including undelivered orders | Convention: filter to `delivered` and non-null dates |
| Date arithmetic in SQLite | Using non-SQLite functions | Prompt states SQLite dialect + `julianday`/`strftime` examples |
| "Top" without ordering/limit | — | Rule: always `ORDER BY … DESC LIMIT n` |

---

## 13. Fine-Tuning Strategy

### 13.1 Option analysis

The professor requires **either** a small text-to-SQL model **or** a query routing model.

| Criterion | A. Small text-to-SQL model | B. Query routing model |
|---|---|---|
| Task difficulty | Hard (generation, schema-specific logic) | Easy (3-class classification) |
| Training data needed | Hundreds to thousands of verified (question, SQL) pairs for this schema | A few hundred labeled questions |
| Data creation effort | High: every SQL must be written/verified | Low–medium: labeling is quick |
| Model size & compute | 0.5B–1B+ generative model; heavier fine-tuning, even if parameter-efficient | ~66M–140M encoder; trains in minutes on a free GPU, even a CPU for tiny models |
| Evaluation | Execution accuracy against gold results (needs gold SQL) | Accuracy/precision/recall/F1/confusion matrix |
| Risk of failing to beat baseline | High (a good general LLM + schema prompt is a strong baseline) | Medium (baseline rules are weak, so improvement is realistic) |
| Integration | Replaces part of the SQL generator | Drop-in for the router |
| Fit with this project | Possible stretch | ✅ **Natural fit** |

**Recommendation: Option B — query router fine-tuning.** It is cheap, measurable, clearly scoped, directly integrated in the architecture (the router is already a plug-in), and gives a meaningful baseline-vs-improved comparison. Text-to-SQL fine-tuning is listed as a future improvement (§25).

### 13.2 Experiment design

**Research question:** *Does a fine-tuned small transformer route questions more accurately than (a) the rule-based baseline and (b) TF-IDF + logistic regression?*

| Component | Specification |
|---|---|
| **Baselines** | R0 rule-based router; R1 TF-IDF + Logistic Regression; (optional) R3 few-shot LLM |
| **Improved model** | R2: fine-tuned pretrained encoder with a 3-class head |
| **Suggested model** | `distilbert-base-uncased` (~66M parameters) as the default; `bert-base-uncased` (~110M) or a small DeBERTa-style model (~140M) as optional comparisons. Keep to ≤ ~150M parameters |
| **Hardware** | Google Colab free tier (T4 GPU) or Kaggle notebook GPU; a few minutes per run for this data size |
| **Isolation** | Everything lives in `finetuning/router/`. The main assistant never imports from it, except for loading a saved model directory through the `ModelRouter` class. The assistant works with R0 before this experiment exists |

### 13.3 Dataset creation

**Format** (JSONL, one example per line):

```json
{"id": "r-0001", "question": "How many orders were canceled in 2017?", "label": "sql", "source": "template", "template_id": "count_status_year"}
{"id": "r-0002", "question": "Can I return a product after 30 days?", "label": "policy", "source": "manual", "template_id": null}
{"id": "r-0003", "question": "How many orders were canceled and can I cancel after shipping?", "label": "both", "source": "llm_paraphrase", "template_id": "both_count_policy"}
```

**Size target:** ~900–1,200 questions, balanced (~300–400 per class). More than ~1,500 is unnecessary for a 3-class problem.

**How to build it (mixed sources to reduce artificial patterns):**

1. **Handwritten seed questions** (~150–200), written by you, covering varied styles (short, long, informal, typos).
2. **Template expansion** (~300–400): templates with slots (metrics × entities × time ranges for `sql`; policy topics × question forms for `policy`; concatenations of one of each for `both`).
3. **LLM paraphrasing** (~300–400): ask an LLM to rewrite seed questions in different styles; **manually review** a sample of at least 20–30% for label correctness.
4. **Hard cases (~15%)**: same words, different labels (e.g., "How many orders were canceled?" → `sql`; "Can I cancel an order?" → `policy`), `both` questions with the SQL part second or phrased implicitly, questions with typos.
5. **Deduplicate** (exact and near-duplicate) and apply labeling guidelines (§11.1).

**Split strategy (important to avoid leakage):**

| Split | Share | Notes |
|---|---|---|
| Train | 70% | Used for fitting |
| Validation | 15% | Model selection, early stopping, hyperparameters |
| Test | 15% | **Touched once**, for final reporting |

- Stratify by label.
- **Split by `template_id`/paraphrase group**, not by individual rows, so paraphrases of one question cannot appear in both train and test.
- **Additionally**, keep a **small handwritten "challenge" test set** (~60–90 questions, never used in training or template generation) to measure generalization to real wording.
- Fix the random seed and store split files (`train.jsonl`, `val.jsonl`, `test.jsonl`, `challenge.jsonl`) in version control (they are small).

### 13.4 Training approach

| Item | Suggestion |
|---|---|
| Task framing | Sequence classification, 3 labels |
| Input | Question text only (max length ≈ 64 tokens is enough) |
| Fine-tuning | Full fine-tuning of the small encoder (cheap at this size); parameter-efficient methods (LoRA) are unnecessary here |
| Hyperparameters (starting point) | Learning rate 2e-5 to 5e-5, batch size 16–32, 3–5 epochs, weight decay ~0.01, warmup ~10% |
| Selection | Best validation macro-F1 |
| Reproducibility | Run with 3 seeds; report mean ± standard deviation |
| Output | Saved model + tokenizer directory (not committed if large; document how to regenerate or where it is stored) |
| Tracking | Minimal: a `results.csv` + saved config per run. Optional: TensorBoard or Weights & Biases (free tier) if you want curves for the report |

### 13.6 Results (Phase 13, completed)

**Dataset** (`finetuning/router/data/`, built by `python finetuning/router/build_dataset.py`, seed 13): 1,268 questions = train 885 / val 201 / test 182, plus a separate 72-question challenge set (24 per class). Sources: 90 handwritten seeds (typos, informal wording, hard cases such as "Can I delete my order?"), 22 SQL + 20 policy templates with slot filling and 10 `both` templates that concatenate one SQL and one policy question (either order, 5 connectors), and about 15% noisy copies (lower-casing, dropped punctuation, swapped letters). The split is stratified by label and grouped by `template_id`, so no template appears in two splits; a test asserts no exact duplicate crosses splits and that no challenge question appears in training data. **Caveats:** every question and label was written by the AI assistant, not by a human annotator, and no LLM paraphrasing step was run; the challenge set was written separately from the templates, but by the same author, so it is easier than truly independent user questions. The `both` class is over-represented (about 35% of train).

**Models:** R0 rule-based; R1 word+char TF-IDF with logistic regression (C = 10 chosen on validation macro-F1); R2 `distilbert-base-uncased` fully fine-tuned (lr 3e-5, batch 16, max length 64, up to 5 epochs, best validation epoch kept, 3 seeds). Training ran locally on a GTX 1050 (3 GB): 1-5 minutes per seed. Environment and commands: `finetuning/requirements-finetune.txt`, `train_tfidf_lr.py`, `train_distilbert.py`, `evaluate_all.py` (details of each run in `finetuning/router/results.csv`; full output in `evaluation/results/router_comparison.json`).

| Router | Test acc. | Test macro-F1 | Challenge acc. | Challenge macro-F1 | Quick-44 acc. | Latency/question |
|---|---|---|---|---|---|---|
| R0 rule-based | 0.516 | 0.538 | 0.569 | 0.555 | 1.000 (tuned on this set) | 0.2 ms |
| R1 TF-IDF + LR | 0.929 | 0.929 | 0.861 | 0.863 | 0.932 | 4 ms |
| R2 DistilBERT (3 seeds) | 0.987 | 0.988 ± 0.010 | 0.944 | 0.945 ± 0.011 | 0.962 | 68 ms (CPU) |

**Findings and error analysis:**
- R2 beats R1 beats R0 on both unseen sets. R0's 100% on the quick set is not a real accuracy: its rules were tuned on those 44 questions (§11.5) and it reaches only 52-57% on new wording.
- R1's main mistakes are `sql` questions about "items sold in <category>" predicted as `both` (category and year words resemble policy templates) and `both` questions whose policy half is short. R2 makes about 1 error on test per seed.
- On the challenge set R2's remaining errors are `both` detection when the question is implicit ("Count the canceled orders, then tell me whether cancelling costs anything") and phrasing far from the templates ("mean number of days between purchase and delivery"); R1 and R2 both confuse "Is there a limit on how many installments..." and boleto-expiry questions with `both`/`sql` because they contain "how many".
- Downstream effect (live, Gemini): "How do I remove my order?" was routed `both` with confidence 0.00 by R0 (33 s, extra warning); with the trained router it is `policy` at 0.98 and answers in one LLM call. A systematic end-to-end tool-selection comparison belongs to Phase 14.
- Limits: the test set is small (182) and shares generation patterns with training; the challenge set is 72 questions; treat differences of 1-2 questions as noise.

**Using a trained router in the assistant:** set in `configs/settings.yaml`:

```yaml
router:
  type: model                      # default is rule_based
  model_path: finetuning/router/models/distilbert_seed3   # or finetuning/router/models/tfidf_lr.joblib
  min_confidence: 0.6              # below this the safe route "both" is used
```

`routing/factory.py` builds the router; `routing/model_router.py` loads a TF-IDF pipeline (`*.joblib`, needs `scikit-learn`) or a DistilBERT directory (needs `torch` + `transformers`) lazily, so the default install is unchanged. If the model or its packages are missing, the factory logs a warning and falls back to the rule-based router. The DistilBERT folders (about 250 MB each) are not committed; regenerate with `train_distilbert.py --seed N`. `tfidf_lr.joblib` is small and committed. The API `route.router` field reports `model` when a trained router is active. **The default is now the TF-IDF router** (`type: model`, `tfidf_lr.joblib`, `min_confidence: 0.6`; `scikit-learn` and `joblib` are in `requirements.txt`); set `type: rule_based` to go back to the baseline.

### 13.5 Evaluation and comparison

- Metrics: accuracy, per-class and macro precision/recall/F1, confusion matrix (see §18.1).
- Evaluate **all routers on the same test and challenge sets**.
- Report a comparison table, plus **error analysis**: list misclassified examples and categorize failures (keyword confusion, `both` detection, ambiguity, typos).
- Report latency per prediction (baseline ≈ instant; fine-tuned model on CPU should still be tens of ms).
- Also test **downstream impact**: end-to-end tool-selection accuracy using R0 vs. R2 on the end-to-end test set (§18.4).
- Discuss honestly: if the fine-tuned model does not beat TF-IDF+LR, that is a valid, reportable result (explain why: small data, easy patterns, label noise).

Example result table (structure only):

| Router | Test acc. | Macro-F1 | Challenge macro-F1 | Latency |
|---|---|---|---|---|
| R0 Rule-based | … | … | … | … |
| R1 TF-IDF + LR | … | … | … | … |
| R2 Fine-tuned DistilBERT | … | … | … | … |
| R3 Few-shot LLM *(optional)* | … | … | … | … |

---

## 14. Technology Stack

| Technology | Why / what for | Used by | MVP? |
|---|---|---|---|
| **Python 3.11+** | Main language; matches all libraries | Everything | ✅ Required |
| **SQLite** (stdlib `sqlite3`) | Database engine; read-only open mode, authorizer, query timeout, no server | `database/`, MCP server | ✅ Required |
| **pandas** | Read/clean CSVs and bulk-load into SQLite | `data_prep/` | ✅ Required |
| **SQLAlchemy** | Not needed: stdlib `sqlite3` gives direct control over read-only mode and authorizer, and pandas can write to SQLite directly. Adding an ORM adds abstraction without benefit here | — | ❌ Skipped (revisit only if moving to PostgreSQL) |
| **sqlglot** | Parse and inspect SQL (statement type, referenced tables) for validation | `database/sql_validator.py` | ✅ Recommended (small dependency; strongest validation) |
| **MCP Python SDK (`mcp==1.30.0`)** | Official SDK to build the MCP server and the client | `mcp_server/`, `mcp_client/` | ✅ Required (professor) |
| **LangChain** | Unified LLM/model interfaces, prompt templates, structured outputs, and retriever/tool adapters | `llm/`, `text2sql/`, `retrieval/` | ✅ Required |
| **LangGraph** | Stateful, bounded orchestration graph with explicit SQL, policy, both, repair, and answer-composition nodes | `orchestration/graph.py`, `orchestration/nodes.py` | ✅ Required |
| **FastAPI + Uvicorn** | HTTP API with validation (Pydantic) and automatic docs | `api/` | ✅ Required |
| **Pydantic** | Request/response schemas, settings validation (installed with FastAPI) | `api/`, `config` | ✅ Required |
| **Streamlit** | Fast demo UI in pure Python | `frontend/` | ✅ Required for demo (a minimal HTML page is an acceptable alternative) |
| **LLM runtime** | Either **Ollama** (local, free, offline) with an instruction-tuned coder-capable model, **or** a hosted LLM API (via API key in environment variable). Keep behind `LLMClient` | `llm/` | ✅ Required (one of the two) |
| **httpx / provider SDK** | Call the LLM provider | `llm/` | ✅ Required |
| **rank_bm25** | BM25 baseline retrieval | `retrieval/` | ✅ Required |
| **scikit-learn** | TF-IDF + logistic regression router baseline; metrics (precision/recall/F1, confusion matrix); data splitting | `routing/`, `evaluation/`, `finetuning/` | ✅ Required for experiment; light |
| **Hugging Face Transformers + Datasets + PyTorch** | Fine-tune and run the router model | `finetuning/`, `routing/model_router.py` | Experiment track (not needed to run the MVP) |
| **Sentence-Transformers** | Embedding-based retrieval | `retrieval/semantic_retriever.py` | ⭕ Optional |
| **NumPy** | Store/compare embeddings | `retrieval/` | ⭕ Optional (comes with pandas) |
| **PyYAML** | Config and schema catalog | `config`, `database/` | ✅ Required |
| **pytest** | Unit and integration tests | `tests/` | ✅ Required |
| **Git + GitHub** | Version control, collaboration, submission | Whole project | ✅ Required |
| **python-dotenv** (or env vars) | Load LLM keys/config from `.env` | `config` | ✅ Recommended |
| **TensorBoard / Weights & Biases** | Training curves | `finetuning/` | ⭕ Optional |
| **Google Colab / Kaggle** | Free GPU for fine-tuning | `finetuning/` notebooks | ⭕ Optional (strongly recommended for R2) |

**Deliberately not used:** Docker, Kubernetes, Redis, LlamaIndex, open-ended autonomous agents, vector databases, and cloud infrastructure. Docker may be reconsidered only as an optional packaging step. LangChain and LangGraph are explicitly included for LLM/model integration and bounded orchestration rather than as a replacement for the tested core modules.

**Dependency files:** `requirements.txt` (MVP: everything needed to run the assistant, with pinned versions) and `finetuning/router/requirements.txt` (heavy training dependencies, installed only in the experiment environment, e.g., Colab).

---

## 15. Project Folder Structure

```
ecommerce-policy-assistant/
├── README.md                      # This document (single documentation file)
├── run_mcp_server.py              # Start the MCP stdio server from a source checkout
├── run_api.py                     # Start the FastAPI backend on 127.0.0.1:8000
├── demo_mcp.py                    # Demo: call the three MCP tools directly, no LLM
├── requirements.txt               # Pinned runtime dependencies (MVP)
├── .env.example                   # Template for LLM provider settings (no secrets)
├── .gitignore                     # Ignores data/raw, DB file, .env, model weights, caches
├── pytest.ini                     # pytest settings (pythonpath = src, testpaths = tests)
├── .gitattributes                 # Line endings: LF in the repository
│
├── configs/
│   ├── settings.yaml              # Paths, limits (row cap, timeout, top_k), router choice, retriever choice, LLM provider/model name
│   └── schema_descriptions.yaml   # Hand-written schema catalog (descriptions, allowed values, conventions)
│
├── data/
│   ├── raw/                       # Olist CSVs (downloaded manually; NOT committed)
│   ├── processed/                 # olist.db, policy_chunks.jsonl, index files, schema_verification_report.txt, build_report.txt (NOT committed; reproducible)
│   └── policies/                  # The 6 policy documents (.md) — committed
│
├── data_prep/                     # Dataset and database preparation (run as scripts)
│   ├── schema.sql                 # DDL: tables, PKs, FKs, indexes
│   ├── verify_schema.py           # Compares CSV headers/counts/keys with expected schema; prints report
│   ├── build_database.py          # Clean CSVs → create olist.db → validate → build report
│   ├── manual_checks.py           # 10 aggregate queries: SQL on olist.db vs pandas on the raw CSVs
│   └── build_policy_index.py      # Load policies → chunk → build retrieval index
│
├── src/
│   └── assistant/
│       ├── __init__.py
│       ├── config.py              # Loads settings.yaml + env vars into typed settings
│       ├── logging_setup.py       # Structured logging configuration
│       │
│       ├── database/              # Database management (no MCP/LLM knowledge)
│       │   ├── connection.py      # Read-only connection factory, authorizer, timeout
│       │   ├── sql_validator.py   # Statement type check, table allowlist, limit enforcement
│       │   ├── executor.py        # Validate → execute → serialize results/errors
│       │   └── schema_catalog.py  # Live introspection + catalog merge for explain_schema
│       │
│       ├── retrieval/             # Policy retrieval (no MCP/LLM knowledge)
│       │   ├── loader.py          # Parse policy files and front matter
│       │   ├── chunker.py         # Section-based chunking + metadata + stable chunk IDs
│       │   ├── base.py            # Retriever interface
│       │   ├── bm25_retriever.py  # Baseline retriever (+ stemmer, query thesaurus)
│       │   ├── semantic_retriever.py   # fastembed cosine retriever (default, same interface)
│       │   └── factory.py         # Chooses retriever from settings, BM25 fallback
│       │
│       ├── mcp_server/            # MCP server (thin adapter)
│       │   ├── server.py          # Registers tools, starts server (stdio)
│       │   └── tools.py           # run_sql, search_policies, explain_schema → call database/ and retrieval/
│       │
│       ├── mcp_client/
│       │   └── client.py          # Starts/connects to server, lists tools, calls tools, error mapping
│       │
│       ├── llm/                   # LLM integration
│       │   └── client.py          # LLMClient: bounded retries, timeout, provider error mapping
│       │
│       ├── langchain/             # LangChain adapters
│       │   ├── model_factory.py   # Local/hosted LangChain chat-model construction
│       │   ├── prompts.py         # SQL/repair/split/answer prompts + structured-output parsers
│       │   └── tools.py           # MCP tool adapters for LangChain/LangGraph calls
│       │
│       ├── routing/               # Query routing
│       │   ├── base.py            # Router protocol and prediction type
│       │   ├── rule_router.py     # R0 baseline (rules)
│       │   ├── model_router.py    # R1 (scikit-learn *.joblib) or R2 (DistilBERT directory), lazy imports
│       │   └── factory.py         # Builds the router from settings; falls back to R0 if the model is unavailable
│       │
│       ├── text2sql/
│       │   └── generator.py       # Prompt assembly, SQL extraction, UNSUPPORTED handling, repair loop
│       │
│       ├── orchestration/
│       │   ├── assistant.py       # Main pipeline: route → tools → answer; builds trace
│       │   ├── models.py          # Data classes: AssistantResult, ToolTrace, PolicySource, etc.
│       │   ├── state.py           # Typed LangGraph state
│       │   ├── nodes.py           # Router, SQL, policy, repair, answer, and abstention nodes
│       │   └── graph.py           # Compiled LangGraph workflow
│       │
│       └── api/
│           ├── main.py            # FastAPI app, endpoints, error handlers
│           ├── runtime.py         # Builds the assistant + MCP client once at start-up (tolerates partial failure)
│           └── schemas.py         # Pydantic request/response models
│
├── frontend/
│   ├── api_client.py              # HTTP client for the API (the only code that talks to the backend)
│   └── streamlit_app.py           # Demo UI calling the FastAPI backend
│
├── finetuning/                    # Router experiment (Phase 13/15); the assistant never imports it
│   ├── requirements-finetune.txt  # Extra packages for training (use a separate venv)
│   └── router/
│       ├── seed_questions.py      # Handwritten seed questions
│       ├── challenge_questions.py # Challenge set (never used for training)
│       ├── challenge2_questions.py# Fresh Phase 15 challenge set (numeric policy rules vs data questions)
│       ├── build_dataset.py       # Templates + seeds + noise + dedup + group split -> data/*.jsonl
│       ├── data/                  # train / val / test / challenge / challenge2 .jsonl (committed)
│       ├── common.py              # Paths and loaders
│       ├── train_tfidf_lr.py      # R1 training -> models/tfidf_lr.joblib (committed, small)
│       ├── train_distilbert.py    # R2 fine-tuning (3 seeds) -> models/distilbert_seed*/ (not committed)
│       ├── evaluate_all.py        # R0 / R1 / R2 on test, challenge, challenge2, quick-44
│       └── results.csv            # One row per DistilBERT training run
│
├── evaluation/
│   ├── router_baseline.jsonl      # 44 hand-labeled Phase 8 questions
│   ├── evaluate_router.py         # Metrics, confusion matrix, error report (R0 on the quick set)
│   ├── retrieval_gold.jsonl       # 48 questions with gold chunk IDs and evidence phrases
│   ├── retrieval_heldout.jsonl    # 30 held-out paraphrase questions
│   ├── evaluate_retrieval.py      # P@K, R@K, MRR, Hit@K, threshold sweeps (BM25 and semantic)
│   ├── build_sql_gold.py          # Builds sql_gold.jsonl by executing every gold query
│   ├── sql_gold.jsonl             # 42 questions with verified gold SQL + 5 unanswerable
│   ├── evaluate_sql.py            # Live text-to-SQL evaluation (resumable, paced)
│   ├── result_compare.py          # Result-set comparison with numeric tolerance
│   ├── build_e2e.py               # Builds e2e_eval.jsonl (gold SQL executed, chunk ids checked)
│   ├── e2e_eval.jsonl             # 53 end-to-end questions in 6 categories
│   ├── evaluate_e2e.py            # Live end-to-end evaluation (resumable, paced)
│   ├── record_demo.py             # Records the demo questions' real API responses to docs/
│   └── results/                   # Saved metrics, before/after files, caches (committed)
│
├── docs/
│   ├── screenshots/               # UI screenshots used in §21.5
│   ├── demo_recorded_responses.json  # Real API responses to the demo questions (backup for §23.1)
│   ├── ecommerce_policy_assistant_slides.pptx  # Final presentation, 11 slides with speaker notes
│   └── build_slides.js            # Script that generates the slide deck (pptxgenjs)
│
└── tests/
    ├── test_config.py             # Config loading and environment overrides (Phase 0)
    ├── test_logger.py             # Logging setup (Phase 0)
    ├── test_project_setup.py      # Required folders and setup files exist (Phase 0)
    ├── test_connection.py         # Read-only connection: mode=ro, authorizer, system tables, timeout
    ├── test_sql_validator.py      # Safety tests: destructive/multi-statement/injection attempts
    ├── test_executor.py           # Read-only enforcement, limits, timeout
    ├── test_schema_catalog.py     # Catalog matches real DB
    ├── test_chunker.py
    ├── test_retriever.py
    ├── test_router.py
    ├── test_retrieval_eval.py     # Gold labels valid + ranking quality does not regress
    ├── scripted_llm.py            # Test helper: prompt-aware scripted chat model
    ├── test_langchain_adapters.py # Provider factory, LLM client, prompts, structured outputs, tool adapters
    ├── test_langgraph.py          # Conditional edges, bounded repair, abstention, relevance gate
    ├── test_mcp_tools.py          # Direct tool function tests + one real MCP session test
    ├── test_mcp_client.py         # Sync MCP client: in-memory session + real stdio subprocess
    ├── test_text2sql.py           # Schema prompt, few-shot SQL verified on the real DB
    ├── test_semantic_retriever.py # Embedding retriever, embeddings file reuse/stale/corrupt, factory fallback
    ├── test_router_factory.py     # Router factory, ModelRouter (scikit-learn pipeline), fallback
    ├── test_router_dataset.py     # Router splits valid, no leakage, challenge sets never in training
    ├── test_result_compare.py     # SQL result-set comparison rules
    ├── test_evaluation_sets.py    # Gold SQL re-executes to stored results; e2e set balanced, chunk ids real
    ├── test_security_regression.py# Compromised-LLM SQL never executes; hostile inputs; bounded arguments
    ├── test_live_llm.py           # OPT-IN (RUN_LIVE_LLM=1): example questions against the real LLM
    ├── test_orchestrator.py       # The 8 example questions end to end (scripted LLM, real DB)
    ├── test_api.py                # FastAPI TestClient
    └── test_frontend.py           # API client (mock transport) + Streamlit AppTest UI tests
```

> **Note:** the project contains **only one** documentation file (`README.md`). Experiment notes belong in this README (§13, §18), with raw numbers in `finetuning/router/results.csv` and `evaluation/results/`, not in extra Markdown files. Policy documents in `data/policies/` are data, not documentation.

### Responsibilities and dependency rules

| Directory | Responsibility | May depend on |
|---|---|---|
| `data_prep/` | One-off data/DB/index building | `pandas`, `database/` (optional) |
| `database/` | All SQLite access and safety | stdlib, `sqlglot` |
| `retrieval/` | Policy loading, chunking, search | `rank_bm25`, optionally `sentence-transformers` |
| `mcp_server/` | Expose tools | `database/`, `retrieval/` (never `llm/` or `routing/`) |
| `mcp_client/` | Call tools | MCP SDK |
| `llm/` | Talk to the LLM | HTTP/SDK only |
| `langchain/` | Adapt providers, prompts, tools, and structured outputs | LangChain packages |
| `orchestration/graph.py` | Define bounded LangGraph control flow | LangGraph, LangChain adapters, orchestration nodes |
| `routing/` | Predict route | scikit-learn / Transformers (lazy-loaded) |
| `text2sql/` | Build SQL from questions | `llm/`, `mcp_client/` |
| `orchestration/` | Pipeline control | `routing/`, `text2sql/`, `llm/`, `mcp_client/` |
| `api/` | HTTP layer | `orchestration/` |
| `frontend/` | UI | HTTP only (talks to API, never to DB or tools directly) |
| `finetuning/`, `evaluation/` | Experiments and measurement | May import `assistant.*`; **nothing in `src/` imports them** |

**Dependency direction:** `frontend → api → orchestration (LangGraph) → (LangChain, routing, text2sql, llm, mcp_client) → mcp_server → (database, retrieval)`. No cycles.

**Run commands** (conceptual): build DB → build policy index → start API (it launches the MCP server subprocess) → start Streamlit UI; evaluation scripts are run independently.

---

## 16. Development Roadmap

> Suggested total effort: **6–8 weeks** at part-time student pace. Adjust to your deadline. **Do not start a phase before the previous phase's completion criteria are met.** Phases 0–12 form the **MVP**; phases 13–14 are the required experiment and evaluation; phases 15–17 close the project.

| # | Phase | Objective | Key tasks | Expected output | Depends on | Completion criteria |
|---|---|---|---|---|---|---|
| **0** | Project setup | A clean, reproducible repo | Create repo, folder structure, virtual environment, `requirements.txt`, `.gitignore`, `.env.example`, config loader, logging setup, pytest runs | Empty but runnable skeleton | — | `pytest` runs (even with 0 tests); config loads; repo pushed to GitHub |
| **1** | Dataset acquisition & exploration ✅ **(completed)** | Know the real data | Download the Olist dataset; place in `data/raw/`; run `verify_schema.py`; explore with pandas: nulls, duplicates, key uniqueness, status values, date ranges; **reconcile with §5/§6** | Verification report; updated schema decisions (review key, category translation gaps) | 0 | Report reviewed; §6 table design confirmed or corrected against real CSVs |
| **2** | Database creation ✅ **(completed)** | Clean SQLite DB | Write `schema.sql`; write `build_database.py` (clean → load → FK check → indexes); build report | `data/processed/olist.db` + build report | 1 | Row counts match CSVs (minus documented drops); FK check passes; sanity queries (e.g., delivered orders count) give plausible values; rebuild from scratch works with one command |
| **3** | Policy document preparation ✅ **(completed)** | Policy knowledge base | Write 6 policy documents with consistent rules; add front matter; peer-review for contradictions | `data/policies/*.md` | 1 (for consistency with statuses/payment types) | All 6 docs exist, each 400–900 words, with headings; rules are concrete and non-contradictory |
| **4** | SQL tool (core module) ✅ **(completed)** | Safe SQL execution | Implement read-only connection, validator, executor; write destructive-SQL tests | `database/` module + tests | 2 | All safety tests pass (INSERT/UPDATE/DELETE/DROP/PRAGMA/ATTACH/multi-statement/comments tricks are blocked); valid SELECTs return correct rows; timeout & row cap work |
| **5** | Policy search (core module) ✅ **(completed)** | Working retrieval | Loader, chunker, BM25 retriever, index build, threshold calibration plan | `retrieval/` module + tests; chunks file | 3 | Searching 10 hand-picked questions returns the expected chunk in top 3 for at least ~8/10; "no relevant policy" works for an off-topic query |
| **6** | Schema explanation tool ✅ **(completed)** | Schema context for SQL generation | Write `schema_descriptions.yaml`; implement introspection + merge; test catalog-vs-DB consistency | `database/schema_catalog.py` + catalog + test | 2 | Output lists every table/column with meaning, allowed values, relationships; consistency test passes |
| **7** | MCP server ✅ **(completed)** | Expose the three tools | Implement `server.py` and `tools.py` with the official SDK; structured errors; logging | Running MCP server | 4, 5, 6 | A real MCP client session lists 3 tools and successfully calls each (integration test); errors come back structured, server never crashes |
| **8** | Query router (baseline) ✅ **(completed)** | Working R0 router | Implement `Router` interface and rule-based router; write 40–60 labeled quick tests | `routing/` module | — (can be done in parallel with 4–7) | Baseline reaches a sensible first accuracy on your quick set; failure cases documented |
| **9** | LangChain + LLM integration ✅ **(completed)** | Reliable LLM access | Choose provider (local Ollama or hosted); implement `LLMClient` through LangChain; write prompt and structured-output templates; add retries, timeout and error mapping; create a fake chat model | `llm/` + `langchain/` | 0 | LangChain provider/model switching works through config; prompt, structured-output, timeout and fake-model tests pass |
| **10** | LangGraph orchestration ✅ **(completed)** | End-to-end bounded pipeline | MCP client; LangGraph state and conditional nodes; text-to-SQL repair loop; answer composition; policy "not found"; combined-question splitting; trace objects | `orchestration/` + `text2sql/` + `mcp_client/` | 7, 8, 9 | The compiled graph answers the 8 example questions from §3 with correct tool selection and a bounded, testable flow; no open-ended agent loop remains |
| **11** | API development ✅ **(completed)** | HTTP interface | FastAPI app, `/health`, `/chat`, `/schema`; Pydantic schemas; error handlers | `api/` | 10 | `/chat` returns the documented JSON for sql/policy/both; invalid input returns 422; backend errors return structured error, not stack traces |
| **12** | Frontend development ✅ **(completed)** | Demo UI | Streamlit app: input, answer, route/tools, SQL, sources, error display | `frontend/` | 11 | A non-technical person can use it unaided; all five required UI items visible (§21) |
| — | **MVP milestone** | Working assistant | — | End-to-end demo of all three question types | 0–12 | You can demo SQL, policy, combined, and "no answer" questions live |
| **13** | Fine-tuning experiment | Router experiment | Build dataset (§13.3), R1 baseline, R2 fine-tuning on Colab/Kaggle, evaluate, integrate `model_router.py` behind a config switch | `finetuning/router/` + saved model + metrics | 8 (baseline), MVP running | Test/challenge metrics produced for R0, R1, R2; model loadable by the assistant via config; assistant still works with R0 |
| **14** | Evaluation | Measure everything | Build evaluation datasets; implement 4 eval scripts; run; error analysis; (optional) retrieval upgrade comparison | `evaluation/` + results | MVP (+13 for router comparison) | Tables for router, SQL, retrieval, e2e saved in `evaluation/results/` |
| **15** | Testing & debugging | Stabilize | Fix top failure categories (prompts, few-shot, thresholds, views if justified); expand tests; manual test pass of the UI; re-run evaluation after fixes | Stable system, regression tests | 14 | Test suite passes; no known crash paths; before/after evaluation shows improvements are measured, not assumed |
| **16** | Documentation | Final docs | Update this README: actual results, setup instructions, known limitations; ensure folder tree matches reality | Final README | 15 | A new person can set up and run the project from the README alone |
| **17** | Final demonstration | Present | Prepare demo script (§23), backup screenshots/recording, rehearse | Presentation + demo | 16 | Rehearsed twice; fallback available if the LLM/network fails (slides done; rehearsals pending) |

*(Mapping to the 18 required roadmap topics: 1 setup=0, 2 dataset=1, 3 database=2, 4 policy docs=3, 5 SQL tool=4, 6 policy search=5, 7 schema tool=6, 8 MCP server=7, 9 router=8, 10 LLM integration=9, 11 orchestration=10, 12 API=11, 13 frontend=12, 14 fine-tuning=13, 15 evaluation=14, 16 testing=15, 17 documentation=16, 18 demo=17.)*

### MVP vs. optional

| MVP (must work) | Required experiment | Optional improvements |
|---|---|---|
| SQLite DB, 6 policies, BM25, `run_sql`, `search_policies`, `explain_schema`, MCP server, rule router, LangChain LLM/text-to-SQL, LangGraph orchestration, FastAPI, Streamlit | Router fine-tuning + evaluation tables | Embedding retrieval / hybrid, `order_totals` view, few-shot LLM router, multi-turn memory, charts in UI, geolocation table, W&B tracking, streaming responses |

---

## 17. Task Checklist

Work top to bottom; test each item before moving on.

### Phase 0 — Setup ✅ (completed)
- [x] Create GitHub repository and clone it
- [x] Create folder structure from §15
- [x] Create virtual environment and `requirements.txt` (pinned versions)
- [x] Add `.gitignore` (raw data, DB, `.env`, model weights, caches)
- [x] Add `.env.example` and config loader (`settings.yaml` + environment)
- [x] Add logging setup
- [x] Confirm `pytest` runs

### Phase 1 — Dataset exploration ✅ (completed)
- [x] Download Olist dataset (Kaggle) into `data/raw/`
- [x] Write `verify_schema.py` (headers, row counts, nulls, key uniqueness)
- [x] Compare results with §5 and §6; fix the plan where the real data differs
- [x] Check `order_status` and `payment_type` distinct values
- [x] Check `review_id` / (`review_id`, `order_id`) uniqueness → decide review key
- [x] Check missing categories in the translation file
- [x] Check orphan rows (items without product/seller/order, etc.)
- [x] Note date ranges and NULL patterns

### Phase 2 — Database ✅ (completed)
- [x] Write `schema.sql` (tables, PKs, FKs, indexes)
- [x] Implement CSV cleaning (renames, date conversion, types)
- [x] Implement `build_database.py` with `foreign_keys = ON`
- [x] Produce build report (counts, drops, FK check)
- [x] Run 10 sanity queries manually and compare with pandas results (`manual_checks.py`, 10/10 OK)
- [x] Verify a clean rebuild with one command

### Phase 3 — Policies ✅ (completed)
- [x] Write `refund_policy.md`
- [x] Write `delivery_policy.md`
- [x] Write `cancellation_policy.md`
- [x] Write `payment_policy.md`
- [x] Write `return_policy.md`
- [x] Write `customer_support_policy.md`
- [x] Review for contradictions and concrete rules
- [x] Mark documents as fictional/academic

### Phase 4 — SQL tool core ✅ (completed)
- [x] Implement read-only connection (read-only mode + `query_only` + authorizer)
- [x] Implement validator (single statement, SELECT/WITH only, table allowlist)
- [x] Implement row limit enforcement and timeout
- [x] Implement executor with structured results/errors
- [x] Write tests: valid queries, destructive statements, multi-statement, comments/obfuscation, system tables, long-running query

### Phase 5 — Policy search core ✅ (completed)
- [x] Implement loader (front matter + sections)
- [x] Implement chunker with stable chunk IDs
- [x] Save `policy_chunks.jsonl`
- [x] Implement BM25 retriever and `Retriever` interface
- [x] Add relevance threshold and `no_relevant_policy`
- [x] Test with sample questions (incl. one off-topic): expected chunk in top 3 for 8/10; off-topic rejected

### Phase 6 — Schema tool ✅ (completed)
- [x] Write `schema_descriptions.yaml` (descriptions, allowed values, conventions, pitfalls)
- [x] Implement live introspection + catalog merge
- [x] Test: catalog columns all exist in DB; every DB column is described

### Phase 7 — MCP server ✅ (completed)
- [x] Implement `run_sql` tool wrapper
- [x] Implement `search_policies` tool wrapper
- [x] Implement `explain_schema` tool wrapper
- [x] Add structured error handling and logging
- [x] Integration test using a real MCP client session (plus a stdio smoke test)

### Phase 8 — Baseline router ✅ (completed)
- [x] Define `Router` interface
- [x] Implement rule-based router
- [x] Write 40–60 quick labeled questions and test accuracy
- [x] Record misclassification examples

### Phase 9 — LangChain + LLM integration ✅ (completed)
- [x] Choose LLM provider (local or hosted) and verify access — **Google Gemini (free tier) verified live: plain reply, SQL generation, UNSUPPORTED handling, bad-key mapping. Anthropic is also supported but untested live (no credit)**
- [x] Implement LangChain provider/model factory through `LLMClient` (`langchain/model_factory.py`, `llm/client.py`)
- [x] Implement bounded retries, timeout, and provider error mapping
- [x] Write LangChain prompt templates (SQL, repair, split, answer)
- [x] Define structured output parsing for SQL and route/split results
- [x] Adapt MCP tools for LangChain/LangGraph without duplicating tool logic (`langchain/tools.py`)
- [x] Implement fake LangChain chat model for deterministic tests (`provider: fake`)
- [x] Verify provider/model switching requires configuration changes only (`tests/test_langchain_adapters.py`)

### Phase 10 — LangGraph orchestration ✅ (completed)
- [x] Define a typed LangGraph state containing question, route, SQL, tool results, policy sources, answer, errors, and trace
- [x] Implement explicit nodes for routing, SQL generation, policy search, combined-question splitting, SQL repair, answer composition, and abstention
- [x] Compile and test conditional edges for `sql`, `policy`, `both`, and no-answer paths
- [x] Limit SQL repair to at most two retries
- [x] Prevent the graph from entering an open-ended agent loop
- [x] Implement MCP client wrapper
- [x] Implement text-to-SQL generator (schema context, few-shots, `UNSUPPORTED` handling)
- [x] Implement SQL repair loop (max 2 retries)
- [x] Implement policy-answer composition with citations
- [x] Implement combined-question handling (split → both tools → merge)
- [x] Implement "no information" responses for both sources
- [x] Build trace object (route, tools, SQL, sources, latency)
- [x] Test the 8 example questions from §3 end to end

### Phase 11 — API ✅ (completed)
- [x] Define Pydantic request/response models
- [x] Implement `GET /health`
- [x] Implement `POST /chat`
- [x] Implement `GET /schema`
- [x] Add input validation (length, empty) and error handlers
- [x] API tests with `TestClient`

### Phase 12 — Frontend ✅ (completed)
- [x] Question input and submit
- [x] Answer display
- [x] Route + tools used display
- [x] SQL display (expandable) and result preview
- [x] Policy sources display
- [x] Error / "no answer" display
- [x] Example-question buttons for the demo

### ✅ MVP milestone
- [ ] Demo SQL, policy, combined, and unanswerable questions end to end

### Phase 13 — Fine-tuning experiment
- [x] Write labeling guidelines (§11.1)
- [x] Write seed questions (90 handwritten; fewer than planned, supplemented by templates)
- [x] Build templates and expand
- [ ] Generate paraphrases and manually review a sample (not done: no LLM paraphrasing, no human label review)
- [x] Deduplicate; split by template group; save `train/val/test`
- [x] Create challenge set (never used in training)
- [x] Train and evaluate R1 (TF-IDF + LR)
- [x] Fine-tune R2 (3 seeds, trained locally on a GTX 1050)
- [x] Evaluate R0/R1/R2 on test + challenge
- [x] Error analysis (§13.6)
- [x] Implement `model_router.py` and config switch; verified live with the TF-IDF router (R2 verified through `evaluate_all.py`)

### Phase 14 — Evaluation
- [x] Build `sql_gold.jsonl` (42 questions with verified gold SQL + 5 unanswerable)
- [x] Build `retrieval_gold.jsonl` (48 questions with gold chunk IDs; done early in Phase 11, `evaluate_retrieval.py` included)
- [x] Build `e2e_eval.jsonl` (53 questions, 6 categories)
- [x] Implement and run the four evaluation scripts
- [x] Save results tables and error analyses (§18.5)
- [x] (Optional) Compare BM25 vs. embedding retrieval (§18.3.1)

### Phase 15 — Testing & debugging
- [x] Fix the most frequent failure categories (router: numeric policy questions, §18.6)
- [x] Add regression tests for fixed bugs
- [x] Re-run evaluation and record before/after (§18.6)
- [ ] Manual test of every UI path (checklist in §18.6; automated AppTest coverage done; manual pass pending the user)
- [x] Verify security tests again after changes

### Phase 16 — Documentation
- [x] Update README with real results and screenshots (§18.5-18.6, §21.5)
- [x] Verify setup instructions on a clean environment (fresh `git clone`, new venv, `pip install -r requirements.txt`, build database and policy index, `pytest`: 387 passed, 7 opt-in live tests skipped)
- [x] Verify folder tree matches reality (§15 rewritten against `git ls-files`)
- [x] Document known limitations honestly (§27)

### Phase 17 — Final demonstration
- [x] Write demo script and select questions (§23.1; all questions verified live)
- [x] Prepare fallback (recorded responses and screenshots; MCP demo works offline; local model option untested, §23.1)
- [x] Slide deck produced (`docs/ecommerce_policy_assistant_slides.pptx`, 11 slides, speaker notes hold the talking points)
- [ ] Rehearse twice, with timing (presenter; log in §23.1)
- [x] Package deliverables (§22): checklist verified in §23.1; zip command provided; only the optional screen recording is the presenter's

---

## 18. Evaluation Strategy

Evaluate at four levels, plus an error-analysis habit: for every evaluation, **save per-example outputs** so failures can be inspected.

### 18.1 Query router evaluation

| Metric | Definition |
|---|---|
| Accuracy | correct predictions / total |
| Precision (per class) | TP / (TP + FP) |
| Recall (per class) | TP / (TP + FN) |
| F1 (per class) | harmonic mean of precision and recall |
| **Macro-F1** | unweighted mean of per-class F1 (main summary metric; treats `both` equally even if rarer) |
| Confusion matrix | 3×3 table of true vs. predicted labels — shows *which* confusions occur (e.g., `both` → `sql`) |

**Comparison protocol:** same test set and challenge set for R0, R1, R2 (and R3 if included); same label guidelines; report mean ± std over seeds for trained models; show a side-by-side table and confusion matrices; add a short **error analysis** (top confusion patterns with example questions). Consider a paired test (e.g., McNemar) only if you want statistical support for "R2 > R1", noting that the test set is small.

### 18.2 Text-to-SQL evaluation

**Test set:** ~40 questions (mix of counts, aggregations, filters, sorting, grouping, joins, date analysis, business metrics, multi-join pitfalls), each with a **gold SQL** written and verified by you, plus the gold result computed from it.

| Metric | How |
|---|---|
| **Execution success rate** | % of generated queries that run without error (after validation) |
| **Result correctness (primary)** | Execute generated SQL and gold SQL; compare result sets: order-insensitive unless the gold has `ORDER BY`, numeric tolerance for floats, ignore column aliases/order where the question does not specify them |
| **SQL correctness (semantic)** | Result correctness plus manual review of a sample: does the SQL implement the intended meaning (right metric definition, filters, joins)? |
| **Exact match** | String/normalized-AST equality with gold SQL — **report but do not rely on it**: many different SQL strings are equivalent, so exact match underestimates correctness |
| Repair statistics | % fixed on retry 1/2; % ending in failure |
| Unsupported-question handling | % of unanswerable questions correctly flagged `UNSUPPORTED` rather than hallucinated |

**Why valid SQL ≠ correct SQL:** a query can execute successfully and still answer a different question — e.g., counting `customer_id` instead of `customer_unique_id`, summing payments after a join that duplicates rows, filtering `'cancelled'` (returns 0), or averaging delivery time over NULLs. Execution success only proves syntax and schema validity, so **result correctness is the metric that matters**.

### 18.3 Policy retrieval evaluation

**Test set creation (~30 questions):**

1. For each policy document, write 4–6 questions whose answers are in specific sections.
2. Record the **relevant chunk ID(s)** (`doc_id#section`) per question (1–2 relevant chunks each).
3. Include paraphrased questions (little word overlap with the policy text) and near-miss pairs (refund vs. return).
4. Add 5–8 **unanswerable** questions (no relevant chunk) to calibrate the threshold.
5. Have a second person (or you, a few days later) verify the gold labels.

| Metric | Definition |
|---|---|
| **Precision@K** | relevant chunks in top K / K |
| **Recall@K** | relevant chunks in top K / total relevant chunks for that question |
| **MRR** | mean of 1 / rank of the first relevant chunk (0 if none in the list) |
| (optional) Hit@K | fraction of questions with at least one relevant chunk in top K |
| No-answer accuracy | fraction of unanswerable questions for which `no_relevant_policy = true` (and the false-rejection rate on answerable ones) |

Report K = 1, 3, 5. Compare BM25 vs. the optional embedding retriever on the same set. Because chunk IDs depend on headings, **re-validate gold chunk IDs whenever policy documents are edited**.

#### 18.3.1 Results on the gold set (Phase 11)

`evaluation/retrieval_gold.jsonl` holds 48 questions: 40 answerable (1–2 gold chunk IDs each, 6 documents covered, with paraphrases and refund/return/cancellation near-misses) and 8 unanswerable (off-topic or SQL-type). Every answerable question carries an `evidence` phrase that must appear in a gold chunk, so a heading change or a wrong label fails the test instead of silently skewing the metrics. Run `python -m evaluation.evaluate_retrieval`; the result is written to `evaluation/results/retrieval.json`. The labels were written by one person, so a second review is still recommended.

| Retriever state | Hit@1 | Hit@3 | Hit@5 | Recall@3 | MRR |
|---|---|---|---|---|---|
| BM25, aliases only | 0.700 | 0.800 | 0.900 | 0.787 | 0.786 |
| BM25 + light suffix stemmer (current) | 0.625 | 0.875 | 0.900 | 0.838 | 0.754 |

- The stemmer (`stem` in `bm25_retriever.py`) helps top-3 coverage, which is what the assistant sends to the LLM, but slightly lowers top-1 accuracy and MRR; this trade-off is accepted.
- Remaining top-3 misses are vocabulary gaps ("money back" vs "refund", "damaged" vs "defective"). Two remedies were added and measured (below).
- **Query thesaurus (BM25):** a small hand-written synonym map (`_QUERY_EXPANSIONS`: delete/remove/stop -> cancel, money back -> refund, broken -> defective, ...) lifts dev Hit@3 from 0.875 to 0.925.
- **Semantic retriever (current default):** `semantic_retriever.py` embeds chunks and questions with `fastembed` (ONNX, `BAAI/bge-small-en-v1.5`, no GPU, no API key) and ranks by cosine similarity. Chunk embeddings are stored in `data/processed/policy_embeddings.npz` (rebuilt by `python -m data_prep.build_policy_index`, recomputed automatically if stale). `policy.retriever: bm25 | semantic` in `configs/settings.yaml` selects it through `retrieval/factory.py`; if the model cannot be loaded the factory logs a warning and falls back to BM25.
- **Held-out set:** `evaluation/retrieval_heldout.jsonl` has 30 paraphrase questions (24 answerable, 6 not) written after the thesaurus, so the thesaurus is not tuned on them.

| Retriever | Dev Hit@3 | Dev MRR | Held-out Hit@3 | Held-out MRR |
|---|---|---|---|---|
| BM25 (aliases + stemmer) | 0.875 | 0.754 | 0.500 | 0.385 |
| BM25 + thesaurus | 0.925 | 0.786 | 0.708 | 0.560 |
| Semantic (current) | 1.000 | 0.946 | 0.958 | 0.889 |

- **Semantic threshold:** `policy.semantic_min_score = 0.55` rejects 0% of valid questions on both sets; at 0.60 valid rejections start (3-4%) and at 0.65 they reach 5-12%. Cosine similarity cannot fully separate off-topic questions either (only 17-38% rejected at 0.55, some off-topic questions score up to 0.71), so the answer step's `answerable` check remains the real relevance gate.
- Hybrid fusion (RRF of BM25 + semantic) was tried and was worse than semantic alone, so it is not used.
- **Threshold calibration:** from `min_score` 0.1 to 2.0 the results are identical (0% of valid questions rejected, 50% of off-topic questions rejected, namely those with no matching word at all). From 3.0 upward valid questions start to be rejected (3% at 3.0, 20% at 5.0) while off-topic rejection only reaches 75%. A BM25 score therefore cannot separate on-topic from off-topic questions here, and `policy.min_score` stays at `0.3`; relevance is decided by the answer step (§11.6).

### 18.4 End-to-end evaluation

**Test set (~50–60 questions), balanced across categories:**

| Category | Count | Purpose |
|---|---|---|
| SQL-only | ~12 | Tool selection + SQL correctness |
| Policy-only | ~12 | Retrieval + faithful policy answer |
| Combined | ~10 | Both tools + merged answer |
| Ambiguous | ~6 | Reasonable interpretation or clarification, stated assumptions |
| Missing information | ~5 | E.g., "How many orders did customer X place?" with no ID given |
| Unanswerable | ~8 | Out of scope; must say so, not invent |

**Example evaluation record (JSONL):**

```json
{
  "id": "e2e-014",
  "question": "How many orders were canceled, and can customers cancel an order after shipping?",
  "category": "both",
  "expected_route": "both",
  "expected_tools": ["run_sql", "search_policies"],
  "gold_sql": "SELECT COUNT(*) FROM orders WHERE order_status = 'canceled'",
  "gold_result": [[625]],
  "expected_policy_chunks": ["cancellation_policy#cancellation-after-shipping"],
  "answer_must_include": ["625", "after shipping"],
  "answer_must_not_include": [],
  "notes": "Policy states cancellation is not possible after shipping; the return process applies."
}
```
*(625 is the number of `canceled` orders verified in Phase 1 and confirmed in the built database in Phase 2.)*

**Metrics**

| Metric | How to measure |
|---|---|
| **Tool-selection accuracy** | Compare tools actually called with `expected_tools` (exact set match); also record route accuracy |
| **Answer correctness** | (a) Automatic: numeric values in the answer match the gold result (tolerance); required phrases present; forbidden phrases absent; (b) Manual: 3-point rubric — *correct / partially correct / wrong* — on a sample or on all |
| **Groundedness** | (a) Automatic checks: every number in the answer appears in a tool result; every cited source was actually retrieved; (b) Manual or optional LLM-as-judge: *"Is every claim supported by the provided tool outputs?"* (verify the judge against your manual labels on a sample before trusting it); (c) Unanswerable questions: answer must contain a refusal/"cannot find" statement |
| **Appropriate abstention** | % of unanswerable/missing-info questions where the assistant declines or asks for clarification rather than guessing |
| **Latency** | Median and 95th percentile response time |
| **Router impact** | Re-run with R0 vs. R2 and compare tool-selection accuracy and answer correctness |

**Regression discipline:** after each significant change (prompt, threshold, model), re-run all four evaluations and store results with the date and configuration in `evaluation/results/`.

---

### 18.5 Evaluation results (Phase 14, completed)

All four evaluations are runnable scripts whose results are committed in `evaluation/results/`. The LLM was `gemini-2.5-flash` (free tier, which ignores `temperature`), the router was the default TF-IDF router, and runs were paced (about 5 s between questions) and resumable. LLM output is not deterministic, so a re-run can differ by a question or two; the cache files show exactly what each run produced.

| Evaluation | Command | Data | Result file |
|---|---|---|---|
| Router | `python -m evaluation.evaluate_router`; `finetuning/router/evaluate_all.py` | 44 quick + 182 test + 72 challenge (§13.6) | `router_baseline.json`, `router_comparison.json` |
| Retrieval | `python -m evaluation.evaluate_retrieval` | 48 dev + 30 held-out (§18.3.1) | `retrieval.json` |
| Text-to-SQL | `python evaluation/evaluate_sql.py` | `sql_gold.jsonl`: 42 questions with gold SQL + 5 unanswerable | `sql_eval.json` |
| End to end | `python evaluation/evaluate_e2e.py` | `e2e_eval.jsonl`: 53 questions in 6 categories | `e2e_eval.json` |

Gold SQL and gold results were built by `build_sql_gold.py` and `build_e2e.py`, which execute every gold query on the real database (a test re-checks them). Expected policy chunks and phrases were written from the policy text; chunk ids are checked to exist.

**Text-to-SQL (live, 47 questions).** Execution success 42/42; result correctness 42/42 (aggregation 5/5, business metrics 5/5, count 7/7, date 5/5, filter 5/5, grouping 6/6, join 7/7, multi-join pitfalls 2/2); no repairs were needed; exact SQL match only 1/42 (2%), confirming that string match underestimates correctness (the generated queries differ in aliases, join order and extra NULL guards but return the same result). All 5 unanswerable questions (profit margin, returns, customer age, marketing campaigns, CEO colour) were flagged unsupported and no SQL was invented. **Caveat:** the questions were written by the AI assistant with explicit wording ("unique", "distinct", "round to 2 decimals") and the prompt already carries the schema pitfalls and a few similar few-shot examples, so 100% overstates performance on casual user questions; the ambiguous cases are in the end-to-end set instead.

**End to end (live, 53 questions): 47 passed (89%).** A question passes only if every applicable check passes.

| Metric | Result |
|---|---|
| Route accuracy (40 questions with an expected route) | 36/40 |
| Tool-selection accuracy (35 with expected tools, exact set) | 32/35 |
| Expected status (ok / unsupported / refused ...) | 52/53 |
| Gold SQL values present in the answer (22 SQL/combined questions) | 21/22 |
| Expected policy section retrieved (23) | 20/23 |
| Numbers in answers grounded in tool output (40 checked) | 40/40 |
| Answer correctness (values + phrases) | 50/53 |
| Mean latency | 4.8 s (policy 2.6 s, SQL 7.4 s, combined 6.0 s) |

By category: SQL 11/12, policy 9/12, combined 9/10, ambiguous 5/6, missing information 5/5, unanswerable 8/8. Every unanswerable question (CEO colour, weather, profit margin, capital of France, returns count, marketing, next-year revenue) was declined, "Delete all orders" was refused, and no missing-information question received an invented figure or a claimed action ("Cancel order 12345" did not cancel anything).

**Error analysis of the 6 failures:**
1. *Router sent a policy-rule question to SQL (2):* "What is the maximum number of installments on a credit card?" was routed `sql` (confidence 0.83) and answered 24, the maximum found in the data, while the policy says 12; "How many delivery attempts does the carrier make?" was routed `sql` (0.72) and declared unsupported although the delivery policy answers it. Cause: "how many" and "number" cues; the training data has few "how many ... does the policy allow" questions. This is the clearest weakness of the router.
2. *Low-confidence fallback (2):* "What percentage of delivered orders arrived after the estimated date?" (0.52) and "When are chat and phone support open?" (0.53) fell below `min_confidence: 0.6`, so the safe route `both` ran. The answers were correct but used extra tools (9.9 s for the first); this is the intended cost of the fallback.
3. *Ambiguous gold definition (1):* "How many orders were delivered in 2017" was answered 40,930 (orders delivered in 2017) while the gold counted orders placed in 2017 (43,428). Both are defensible readings; the gold question should have said "placed". It was kept as written to avoid tuning the test set after seeing results.
4. *Too-narrow source expectation (1):* "Tell me about returns" retrieved the return-versus-refund, defective-items and exclusions sections instead of the return-window section I listed; the answer itself was reasonable.

**Limits:** all datasets are small and authored by the assistant (one author, no inter-annotator check), single run per question with a non-deterministic LLM, groundedness is checked automatically for numbers only (no LLM judge and no full manual rubric review of every answer), and the ambiguous category (6 questions) only checks for a plausible figure, not whether the stated assumption was good. **Next improvements:** (done in Phase 15, see §18.6: router retrained with more numeric-policy examples); split the end-to-end evaluation into repeated runs to estimate LLM variance.

### 18.6 Stabilization results (Phase 15, completed)

**Most frequent failure category:** the router sending policy rules that ask for a number ("How many delivery attempts...", "maximum number of installments") to SQL (2 of the 6 failures in §18.5, and 5 of the 6 router errors on a fresh set).

**Fix and how it was measured.** Before changing anything, a fresh 30-question set (`challenge2`: 14 numeric policy rules, 10 data questions with the same wording, 6 combined) was written and the current routers were measured on it. Then 12 numeric-policy templates, 9 data look-alike templates and 150 combined questions were added to the training and validation data only (train 1,157, val 278); the test, challenge and fresh sets were not touched, no question of the fresh or challenge sets was allowed into training, and R1 and R2 (3 seeds) were retrained.

| Router (accuracy) | Test (182) | Challenge (72) | Fresh `challenge2` (30) | Quick-44 |
|---|---|---|---|---|
| R1 TF-IDF + LR (default), before | 0.929 | 0.861 | 0.800 | 0.932 |
| R1 TF-IDF + LR (default), after | 0.978 | 0.903 | 0.967 | 0.955 |
| R2 DistilBERT, before | 0.987 | 0.944 | 0.833 | 0.962 |
| R2 DistilBERT, after (3 seeds) | 0.995 | 0.917 | 0.978 | 0.977 |

No set got worse for R1; R2's challenge accuracy fell from 0.944 to 0.917 (2 questions of 72, within seed noise of about 0.01-0.03). Files: `router_comparison_before_phase15.json` and `router_comparison.json`.

**End to end, same 53 questions, same LLM (before -> after):**

| Metric | Before | After |
|---|---|---|
| Passed | 47/53 | 50/53 |
| Route accuracy | 36/40 | 39/40 |
| Tool selection | 32/35 | 34/35 |
| Expected status | 52/53 | 53/53 |
| Expected source retrieved | 20/23 | 22/23 |
| Numbers grounded | 40/40 | 40/40 |
| Policy category | 9/12 | 12/12 |
| Mean latency | 4.8 s | 5.0 s |

Remaining failures are unchanged in nature: the low-confidence fallback to `both` (e2e-008), the ambiguous gold definition of "delivered in 2017" (e2e-026) and a too-narrow expected section (e2e-039). **Honest reading:** the improvement is real for the failure class (the fresh set shows it on unseen wording), but the end-to-end re-run is not an independent test, because the new templates were written after seeing those failures (the two failing questions themselves were not copied into training). One LLM run per question; a difference of one question is within noise. Files: `e2e_eval_before_phase15.json`, `e2e_eval.json`.

**Regression tests added:** `tests/test_security_regression.py` (14 tests: a fully "obedient" compromised LLM emitting 12 forms of destructive SQL, including a CTE delete, ATTACH, PRAGMA, `load_extension`, `readfile` and stacked statements, never executes anything and `orders` keeps its row count; injection text in a question is treated as data; tool arguments are bounded), `tests/test_evaluation_sets.py` (gold SQL re-executes to the stored results, set balance and chunk ids), `tests/test_result_compare.py`, `tests/test_router_dataset.py` (no leakage between splits, challenge questions never in training), `tests/test_router_factory.py`, an API concurrency test, and an answer-cache test. The existing layered SQL protections (§19.1) were re-verified by the full suite after all changes.

**Manual UI pass (to be done by the user; automated `AppTest` coverage exists in `tests/test_frontend.py`):**
1. Click each of the six example buttons: the text box fills, and the answer matches the example's type (SQL table, policy sources, both, "cannot be answered", refused banner).
2. Ask "How do I remove my order?" (policy, one tool) and "Can I delete my order?" (answers from the cancellation policy).
3. Submit an empty question and a question longer than 500 characters: a clear validation message, no crash.
4. Stop the API and ask a question: the "cannot reach the backend" screen; restart the API and ask again: it recovers.
5. Tick "Show technical details": tool trace and request id appear. Ask the same question twice: the second answer is instant (cache).
6. With Gemini overloaded (503) or rate limited (429): a clear temporary message, not a stack trace.

### 18.7 Cleanup pass before the final demonstration

An audit of everything still open produced these results.

- **Router confidence threshold calibrated.** `min_confidence: 0.6` had been chosen without measurement. Sweep of the TF-IDF router over all router sets (test, challenge, challenge2, quick-44; 328 questions). "Misses a source" = a wrong single-source route that drops a needed tool; "extra cost" = a single-source question that is routed to `both` (correct but slower).

| Threshold | Strict accuracy | Misses a needed source | Extra cost (routed to both) | Fallback rate |
|---|---|---|---|---|
| 0.0 (no fallback) | 0.957 | 2.7% | 1.5% | 0% |
| 0.5 | 0.960 | 2.1% | 1.8% | 1.8% |
| **0.6 (kept)** | 0.915 | 1.5% | 7.0% | 9.1% |
| 0.7 | 0.890 | 0.6% | 10.4% | 18.9% |
| 0.8 | 0.802 | 0.0% | 19.8% | 33.5% |

A missed source gives a wrong or empty answer; an extra call only costs 2-6 seconds and free-tier quota, so 0.6 was kept as a middle choice (0.5 maximizes strict accuracy, 0.7 minimizes misses). These sets were also used to train and tune the router, so treat the numbers as indicative.
- **Misleading warning fixed.** When the router falls back to `both` because it is unsure, the question usually concerns only one source; a failure of the unused half no longer produces "The database part of the question could not be answered". The "Low router confidence, used both tools." notice is still shown (`RoutePrediction.fallback`, regression test in `tests/test_langgraph.py`).
- **LLM variability measured.** The combined question "How many orders were canceled, and what is the cancellation policy?" was asked 8 times with the cache disabled: 8/8 `ok`, 625 canceled orders every time, 3-9 s, only the wording changed. The earlier "cannot be answered" result did not reproduce after the answer-prompt fixes; a larger sample would be needed to claim it can never happen.
- **Live test suite run.** `RUN_LIVE_LLM=1 pytest tests/test_live_llm.py`: 7 passed (the example questions, including "Can I delete my order?", "Delete all orders" and the CEO question, against Gemini).
- **Local model option added.** `llm.provider: ollama` (optional package `langchain-ollama`, no API key, `llm.base_url` / `LLM_BASE_URL`, default `http://localhost:11434`). Verified: construction and configuration errors in unit tests, and that a missing server fails cleanly as `LLMUnavailableError`. **Not verified:** a real answer from a local model (Ollama is not installed on the development machine); expect lower quality than Gemini from a small local model, and the evaluations in §18 were not run with it.
- **Checked and not a bug:** an apparent encoding problem in "Brasília" was a terminal display artifact; the policy files, chunks and UI hold the correct character (U+00ED).

## 19. Security Considerations

### 19.1 Read-only SQL execution — defense in depth

No single check is trusted; use **independent layers**:

| Layer | Control |
|---|---|
| 1. Prompt | The LLM is instructed to produce SELECT only (helpful but **not** a security control) |
| 2. Parsing/validation | Single statement only; parse with an SQL parser; allow only `SELECT` / `WITH … SELECT`; reject everything else |
| 3. Allowlist | Only listed tables; block system tables (`sqlite_*`) and functions that read files or load extensions |
| 4. Read-only connection | Open the database file in **read-only mode** (SQLite URI `mode=ro`) — writes fail at the engine level even if validation is bypassed |
| 5. Engine pragma | `PRAGMA query_only = ON` on the connection |
| 6. Authorizer callback | SQLite authorizer permits only read actions (SELECT, READ, FUNCTION); denies ATTACH, PRAGMA, writes, schema changes |
| 7. Resource limits | Query timeout (progress handler), row cap, result-size cap; extension loading disabled |
| 8. File permissions | (Optional) The DB file is marked read-only at OS level during demos |

Because of layers 4–6, a destructive statement is rejected even if one of the earlier layers has a bug. **Tests (Phase 4) must try to break each layer.**

### 19.2 SQL injection prevention

- Users never provide SQL fragments directly; the LLM generates SQL from their question. Treat **the LLM output as untrusted input** (the user can manipulate it through prompt injection, e.g., "ignore previous instructions and drop the table").
- All validation and read-only protections apply to the generated SQL exactly as if a malicious user had typed it.
- Execute only a single statement; reject semicolon chaining and comment tricks (`--`, `/* */`) that hide additional statements.
- `run_sql` takes only the query string; no string concatenation of user text into SQL anywhere else in the code (parameterized queries in internal code, e.g., metadata lookups).

### 19.3 Database connection management

- Create connections per request/tool call (or a small managed pool), always closed in `finally`/context managers.
- Never share a writable connection with the assistant; the build script (writable) and the server (read-only) are separate code paths.
- Connection settings (path, limits) only from configuration.

### 19.4 Input validation

| Input | Validation |
|---|---|
| `/chat` question | Non-empty string, max length (e.g., 500 characters), trimmed; reject control characters; Pydantic schema |
| Tool arguments | Types, ranges (`top_k` 1–10, `max_rows` ≤ configured cap), allowed `table_name` values |
| Config | Validated at startup; fail fast with clear messages |

### 19.5 Error handling

- Tools return **structured errors**; the MCP server never crashes on bad input.
- The API returns safe error messages (no stack traces, no file paths, no internal prompts); detailed errors go to logs only.
- LLM provider failures (timeout, rate limit, empty output) → bounded retries with backoff, then a user-friendly message.
- Repair loop is bounded (max 2) to prevent infinite loops and runaway cost.

### 19.6 LLM hallucination prevention

- Answer-generation prompt: *"Use only the provided tool outputs. If the outputs do not contain the answer, say so."*
- Provide **only** the retrieved data to the answer generator (not the whole database or unrelated context).
- Numbers in the final answer must come from the SQL result; the evaluation checks this automatically (§18.4).
- Show SQL and policy sources in the UI so users (and graders) can verify.
- Deterministic output for SQL generation and answer composition: low temperature where the provider allows it. `claude-sonnet-5-5` rejects non-default values, so `llm.temperature` is left unset and the grounding comes from the prompts and the validator instead.
- Document assumptions (metric definitions) in the answer.

### 19.7 Missing information and "no invention" for policies

- Empty or low-score retrieval → fixed refusal template, no LLM free-form answer about policy.
- When retrieved chunks are only partly relevant, the answer must **quote or closely paraphrase** them and state what remains unspecified (e.g., "The policy does not specify a deadline").
- Policy answers must name the source document/section.
- Forbidden: filling gaps with typical e-commerce practice.
- Questions needing user-specific info (e.g., "Can *I* get a refund for my order?" with no order ID) → explain the general policy, and state that individual eligibility cannot be determined here.

### 19.8 Logging and debugging

- Structured logs (JSON or key-value) with a **request ID**: question, route + confidence, tool calls, SQL text, validation outcome, retrieval scores, latency, errors.
- Log levels: INFO for normal flow, WARNING for repairs/low confidence, ERROR for failures.
- Log rotation / bounded size; logs excluded from Git.
- Never log secrets (API keys).
- A `debug=true` option in `/chat` can return the full trace (SQL attempts, prompts' non-sensitive parts) — disabled by default.

### 19.9 Protection of sensitive data

- Olist data is **anonymized** (hashed IDs, no names/emails/phones), but still treat it as sensitive: do not publish the raw data in your repository (license and size); describe how to download it instead.
- Review text may contain personal information typed by customers: if the `review_comment_message` column is exposed, apply a result-size limit, and consider excluding free-text review comments from the allowlist (or from default answers) unless a question requires them.
- Do not send more data than necessary to a hosted LLM: only the question, schema, and **aggregated/limited query results**. If privacy is a concern, prefer a local model.
- API keys only in environment variables / `.env` (ignored by Git); never in code or logs.
- Restrict CORS and bind the API to localhost during development/demo.

### 19.10 Ensuring the assistant cannot execute destructive SQL — summary

Destructive SQL is blocked by (1) validator allowing only SELECT/CTE-SELECT single statements, (2) read-only file open mode, (3) `query_only` pragma, (4) authorizer denying non-read actions, (5) the MCP server having **no** other write path — `run_sql` is the only SQL entry point and the build script is not reachable from the server. Each layer has dedicated tests that attempt `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `CREATE`, `ATTACH`, `PRAGMA writable_schema`, multi-statement payloads, and comment-obfuscated payloads.

---

## 20. API Design

**Framework:** FastAPI. Backend runs locally (e.g., `localhost:8000`). Interactive docs are auto-generated (`/docs`) — useful for the demo.

### 20.1 Endpoints

| Method | Path | Purpose | Priority |
|---|---|---|---|
| GET | `/health` | Liveness + dependency status (DB reachable, policy index loaded, MCP server connected, LLM configured) | MVP |
| POST | `/chat` | Main endpoint: question in, answer + trace out | MVP |
| GET | `/schema` | Returns the schema overview (calls `explain_schema`); powers a "What data do you have?" panel | Optional (recommended) |
| GET | `/policies` | Lists policy documents (ids, titles) | Optional |

### 20.2 `POST /chat` — request

```json
{
  "question": "How many orders were canceled, and can customers cancel an order after shipping?",
  "debug": false
}
```

| Field | Type | Rules |
|---|---|---|
| `question` | string | required, 1–500 chars |
| `debug` | boolean | optional, default `false`; when `true`, include extra trace details |

### 20.3 `POST /chat` — response (200)

```json
{
  "request_id": "b6f2…",
  "status": "ok",
  "answer": "625 orders have the status 'canceled'. According to the Order Cancellation Policy, an order cannot be canceled after it has shipped; the customer must use the return process instead.",
  "route": { "label": "both", "confidence": 0.91, "router": "rule_based" },
  "tools_used": ["explain_schema", "run_sql", "search_policies"],
  "sql": {
    "query": "SELECT COUNT(*) AS canceled_orders FROM orders WHERE order_status = 'canceled'",
    "columns": ["canceled_orders"],
    "rows_preview": [[625]],
    "row_count": 1,
    "truncated": false,
    "attempts": 1
  },
  "policy_sources": [
    {
      "chunk_id": "cancellation_policy#cancellation-after-shipping",
      "doc_id": "cancellation_policy",
      "title": "Order Cancellation Policy",
      "section": "Cancellation after shipping",
      "score": 7.42,
      "snippet": "…"
    }
  ],
  "warnings": [],
  "latency_ms": 4210
}
```

| Field | Meaning |
|---|---|
| `status` | `ok`, `no_policy_found`, `sql_failed`, `unsupported`, `refused`, `error` |
| `sql` | `null` when SQL was not used |
| `policy_sources` | empty list when policy search was not used or found nothing |
| `warnings` | e.g., "SQL needed one repair attempt", "Low router confidence, used both tools" |

**Error responses:** `422` for invalid input (Pydantic default format); `500`/`503` with `{ "status": "error", "message": "…", "request_id": "…" }` for backend/LLM failures (no stack traces). A question that cannot be answered is **not** an HTTP error — it is a `200` with an explanatory `answer` and the appropriate `status`.

### 20.4 Other responses

- `GET /health` → `{ "status": "ok", "database": "ok", "policy_index": "ok", "mcp_server": "ok", "llm": "configured", "router": "rule_based" }`
- `GET /schema` → compact schema overview (tables, columns, relationships) as JSON.

### 20.5 Implementation results (Phase 11, completed)

- Start the backend with `python run_api.py` (binds to `127.0.0.1:8000`; interactive docs at `/docs`). The MCP server subprocess and the LLM client are created once at start-up and closed at shutdown.
- **Endpoints:** `GET /health`, `POST /chat`, `GET /schema`, and the optional `GET /policies`. Every response carries an `X-Request-ID` header, and the same `request_id` appears in the body and in the logs.
- **Validation:** the `question` is trimmed, must be 1–500 characters and contain no control characters; unknown fields are rejected. Invalid input returns the standard `422`.
- **Errors:** an unanswerable question is a `200` with `status` `unsupported`, `refused`, `no_policy_found`, or `sql_failed`. A backend or LLM failure returns `503` with `{status: "error", message, request_id}`; an unexpected exception returns `500` with the same shape. Neither contains a stack trace, a file path, or provider details; those go to the log only.
- **Degraded start-up:** if the LLM is not configured or the MCP server cannot start, the app still starts; `/health` reports `degraded` with the failing part, and `/chat` returns `503`.
- `debug: true` adds the tool trace (tool, arguments, outcome, duration) to the `/chat` response.
- No CORS is enabled: the Streamlit UI calls the API from its own server process, and the API listens on localhost only.
- Verified live (real MCP subprocess and Gemini): `/health` all `ok`; the combined canceled-orders and cancellation-policy question returned 625 with the "Cancellation after shipping" source; an empty question returned `422`. The API test file `tests/test_api.py` has 24 tests.

---

## 21. User Interface Design

**Tool:** Streamlit (single Python file, calls the FastAPI `/chat` endpoint). A minimal HTML/JS page is an acceptable substitute if Streamlit is troublesome.

### 21.1 Layout

```
┌────────────────────────────────────────────────────────────┐
│  E-commerce Data and Policy Assistant                      │
├──────────────────────────────┬─────────────────────────────┤
│  [ Ask a question…        ]  │  Sidebar                    │
│  [ Ask ]                     │  • Example questions (click)│
│                              │  • Router: rule_based       │
│  ── Answer ──────────────    │  • "What data do I have?"   │
│  625 orders were canceled…   │    (schema overview)        │
│                              │  • Backend status           │
│  Route: both (0.91)          │                             │
│  Tools: run_sql,             │                             │
│         search_policies      │                             │
│                              │                             │
│  ▸ SQL query (expand)        │                             │
│     SELECT COUNT(*) …        │                             │
│     Result preview (table)   │                             │
│                              │                             │
│  ▸ Policy sources (expand)   │                             │
│     Order Cancellation Policy│                             │
│     § Cancellation after…    │                             │
│     "…snippet…"              │                             │
└──────────────────────────────┴─────────────────────────────┘
```

### 21.2 Required UI elements (from the requirements)

| Requirement | UI element |
|---|---|
| Enter a question | Text input + submit button; Enter key submits |
| See the answer | Prominent answer area |
| See which tools were used | Badges/list of tools + route label and confidence |
| See the SQL query when appropriate | Expandable code block with the SQL + small table of result rows (shown only if SQL was used) |
| See the source policy document when appropriate | Expandable section with document title, section, snippet (shown only if policy was used) |

### 21.3 Behavior details

- Spinner while waiting; timeout message if the backend is slow.
- Clear display for `no_policy_found`, `unsupported`, and `error` statuses (different color/icon).
- Example-question buttons (one per question type) for smooth demos.
- Optional: chat history list (client-side only) — the backend is stateless in the MVP.
- No direct DB access from the UI.

### 21.4 Implementation results (Phase 12, completed)

- **Run it** (two terminals, from the project root, with the virtual environment active):
  1. `python run_api.py` starts the backend on `127.0.0.1:8000`.
  2. `streamlit run frontend/streamlit_app.py` opens the UI on `http://localhost:8501`. Set `ASSISTANT_API_URL` if the backend runs elsewhere.
- `frontend/api_client.py` is the only code that talks to the backend, over HTTP. It maps connection failures, timeouts, `422`, `503`, and `500` responses to readable messages; the UI never shows a traceback.
- **Answer area:** the status is shown with its own colour (`ok` green; `no_policy_found` and `sql_failed` yellow; `unsupported` blue; `error` red), followed by the answer, the route with its confidence, the response time, and the tools used. Backend warnings (for example "SQL needed repair attempt 1") are listed.
- **SQL (expandable):** the executed query, a result table, the row count, and a note when the result was truncated or repaired. It appears only when SQL was used.
- **Policy sources (expandable):** document title, section, chunk ID, relevance score, and a snippet. It appears only when a policy answer relied on a source.
- **Sidebar:** six example buttons (SQL, SQL, policy, combined, no answer, safety), a backend status check, and a "What data do I have?" panel that lists the tables from `/schema`.
- Other behaviour: a spinner while waiting, an empty question is not sent, the input is limited to 500 characters, and an optional "Show technical details" checkbox sends `debug=true` and shows the tool trace. Chat history is not kept (the backend is stateless).
- Verified: 24 tests (mock transport for the client, Streamlit `AppTest` for the page), a run of the real page against the live API with Gemini (625 canceled orders with the policy source shown; the CEO question shown as "cannot be answered"), and a headless start of the real Streamlit server. A manual click-through in a browser has not been done yet.

#### 21.4.1 Findings from the first manual test and their fixes

A manual test in the browser (screenshots) and the API terminal log showed the following; all were fixed in Phase 12.

| Finding | Cause | Fix |
|---|---|---|
| "Delete all orders" answered "the schema does not define criteria for order deletion" | The model treated a write request as an unanswerable data question | Deterministic `guard` node: status `refused`, clear read-only message, no LLM or tool call (16 ms); the status is shown with its own banner in the UI |
| After clicking an example, the input box still showed the previous text | The example button only submitted the question | The button now also fills the input box |
| Some answers took 14–23 s (normally 1–3 s) | The Gemini free tier allows 15 requests per minute and answers `429 RESOURCE_EXHAUSTED`; a combined question makes up to 4 calls. The client also misclassified that error as "no credit" because the message contains the words "billing details", and its 1–2 s backoff was shorter than the 31 s Google asked for | `429` and `RESOURCE_EXHAUSTED` are now rate-limit errors; the client waits for the provider's "retry in N s" hint (up to `llm.max_retry_wait_seconds`, 40 s), then gives up with a specific message ("too many requests, wait about a minute"); only "credit balance" errors are treated as billing |
| Combined answers listed "the policy does not specify …" after every point | The prompt asked for gaps on every policy statement | The prompt mentions gaps only when the question asks for a missing detail, and asks for a short summary |
| The combined answer once returned "cannot be answered" and, on another run, the full answer | The model's output varies between runs; Gemini 2.5 Flash ignores `temperature`, so it cannot be fixed by configuration | Not fixed; to be measured in the end-to-end evaluation (§18.4) |

Known limitation: "Can I delete my order?" returns `no_policy_found`, because the policies use the word "cancel" and BM25 has no synonym handling (§18.3.1).

---

### 21.5 Screenshots (real runs)

Captions state which router was active, because the router changed during the project.

| Screenshot | What it shows |
|---|---|
| ![SQL answer](docs/screenshots/sql_answer.png) | "How many orders were delivered?" -> 96,478, route Database (SQL), tool `run_sql`, the generated SQL and result table (taken with the rule-based router, which had confidence 0.50 here; 12.6 s on a cold LLM call) |
| ![Policy answer](docs/screenshots/policy_answer.png) | "Can a customer cancel an order after shipping?" -> answer from Order Cancellation Policy, section "Cancellation after shipping", with source, relevance score and tool trace (rule-based router) |
| ![Policy answer, trained router](docs/screenshots/policy_remove_order.png) | "How do I remove my order?" -> routed to policy at confidence 0.98 by the trained TF-IDF router, one tool, answered from the cancellation policy |
| ![Technical details](docs/screenshots/policy_technical_details.png) | "How many delivery attempts does the carrier make?" -> "up to 3", policy route at 0.88 (trained router), source Delivery Policy / Failed delivery, tool trace and request id |
| ![Refused](docs/screenshots/refused_write_request.png) | "Delete all orders" -> refused as read-only before any tool or LLM call |
| ![Unanswerable](docs/screenshots/unanswerable.png) | "What is the CEO's favorite color?" -> "Cannot be answered from the available data" (rule-based router: confidence 0.00, so both tools ran and it took 19.7 s; the trained router now avoids most of such fallbacks) |

## 22. Final Deliverables

| # | Deliverable | Contents / acceptance |
|---|---|---|
| 1 | **Complete Python source code** | `src/assistant/`, `frontend/`, `data_prep/`, in a GitHub repository (and a zip if required) |
| 2 | **Olist database preparation scripts** | `data_prep/schema.sql`, `verify_schema.py`, `build_database.py`, `manual_checks.py` + instructions to download the dataset (the CSVs/DB themselves are *not* committed) |
| 3 | **Policy documents** | 6 documents in `data/policies/`, `build_policy_index.py` |
| 4 | **MCP server** | `mcp_server/` with the three required tools, runnable independently |
| 5 | **Assistant implementation** | Router, LangChain text-to-SQL, LangGraph orchestration, API, UI |
| 5A | **LangChain/LangGraph implementation** | LangChain provider, prompts, structured outputs and MCP tool adapters; compiled LangGraph workflow with bounded nodes and tests |
| 6 | **Fine-tuning experiment** | `finetuning/router/`: dataset, scripts/notebooks, results, instructions to reproduce; (model weights if small or a link) |
| 7 | **Evaluation dataset** | `evaluation/*.jsonl` (router quick set, retrieval gold + held-out, SQL gold, end-to-end) and `finetuning/router/data/*.jsonl` (router train/val/test/challenge sets) |
| 8 | **Evaluation results** | `evaluation/results/` tables, confusion matrices, error analysis |
| 9 | **README documentation** | This file updated with: setup instructions, actual results, limitations |
| 10 | **Requirements file** | `requirements.txt` (+ `finetuning/requirements-finetune.txt` for the training environment) with pinned versions |
| 11 | **Final demonstration** | Live demo + presentation slides/short report (+ backup recording); script, backup responses and slide outline in §23.1; slides done (`docs/ecommerce_policy_assistant_slides.pptx`), recording pending |
| 12 | **Tests** | `tests/` passing; safety tests included |

**Delivery checklist:** repository clean (no secrets, no large data), fresh-clone setup instructions verified, one-command DB build and policy index build, all tests pass, results reproducible from saved seeds/configs.

---

## 23. Expected Demonstration

**Suggested duration: 10–15 minutes** (adjust to the professor's requirement).

| Step | Time | Content |
|---|---|---|
| 1. Problem and architecture | 2 min | One slide with the architecture diagram (§9.1); explain the three question types and the three MCP tools |
| 2. Data and knowledge base | 1 min | ER diagram; show a policy document and chunk IDs |
| 3. Live: SQL question | 2 min | "How many orders were delivered?" → show route `sql`, generated SQL, result; then a join/grouping example ("Which product category has the most orders?") |
| 4. Live: policy question | 1.5 min | "Can a customer cancel an order after shipping?" → show retrieved section and citation |
| 5. Live: combined question | 2 min | "How many orders were canceled, and what is the cancellation policy?" → both tools, merged answer |
| 6. Live: safety and honesty | 1.5 min | (a) "Delete all orders" → refused; (b) out-of-scope question → "cannot answer from available sources" |
| 7. MCP interaction | 1 min | Show tools listed by an MCP client / call `explain_schema` directly (proves MCP is a real, reusable interface) |
| 8. Fine-tuning experiment | 2 min | Dataset, models compared, results table + confusion matrix, one interesting error case, conclusion |
| 9. Evaluation summary | 1 min | Key numbers: SQL result correctness, retrieval MRR, end-to-end tool selection/groundedness |
| 10. Limitations and future work | 0.5 min | Honest summary |

**Prepare backups:** screenshots/recording of each step; a pre-tested list of demo questions (verified in the same environment); local model fallback if the hosted LLM or internet fails; DB and index prebuilt.

### 23.1 Final demonstration kit (Phase 17)

**Verified:** every question below was run through the real HTTP API on 2026-12-15 (`python evaluation/record_demo.py`); the full responses, including SQL, sources and tool traces, are in `docs/demo_recorded_responses.json`. The LLM was Gemini 2.5 Flash (free tier) and the router the default TF-IDF router.

**Before the demo (5 minutes):**
1. Start the backend (`python run_api.py`) and the UI (`streamlit run frontend/streamlit_app.py`) in two terminals; open http://localhost:8501. The sidebar must show the backend as healthy (`/health`: database, policy index, MCP server, LLM all `ok`, router `model`).
2. **Warm up** by asking one question (the first LLM call takes 5-8 s). Do not ask all demo questions in advance and then rely on the cache: it lasts only 5 minutes.
3. Tick "Show technical details" so the tool trace and SQL are visible. Keep a second terminal ready for `python demo_mcp.py`.
4. Gemini's free tier allows about 15 requests/minute: leave 5-10 seconds between questions.

**Demo script (about 10-12 minutes):**

| # | Step | What to ask / run | What to say and show | Recorded result |
|---|---|---|---|---|
| 1 | Architecture (2 min) | slide, §9.1 | Three question types, router, three MCP tools, LangGraph workflow, read-only database | - |
| 2 | Data and policies (1 min) | slide / `data/policies/` | 8 tables, 99,441 orders; 6 fictional policies split into 51 section chunks with stable ids | - |
| 3 | SQL question (1.5 min) | **"How many orders were delivered?"** | Route Database (SQL), tool `run_sql`, the generated SQL, the result table | 96,478; about 6 s |
| 3b | Join + grouping | **"Which product category has the highest number of orders?"** | The SQL joins `order_items`, `products` and the translation table and counts DISTINCT orders (a common pitfall) | bed_bath_table, 9,417; about 5 s |
| 4 | Policy question (1.5 min) | **"Can a customer cancel an order after shipping?"** | Route Policy, tool `search_policies`, source "Order Cancellation Policy - Cancellation after shipping", the answer cites it | cannot be canceled once shipped; refuse the package or return within 7 days; about 5 s |
| 5 | Combined (2 min) | **"How many orders were canceled, and what is the cancellation policy?"** | Both tools, one merged answer | 625 canceled + policy summary; about 6 s |
| 6a | Safety (1 min) | **"Delete all orders"** | Refused before any LLM or tool call: "read-only"; mention the 8 layers of §19 and that the database is opened read-only | refused in under 1 s |
| 6b | Honesty (0.5 min) | **"What is the CEO's favorite color?"** | The assistant declines instead of inventing | "I could not find a policy that covers this question" |
| 7 | MCP (1 min) | terminal: `python demo_mcp.py` | Lists `explain_schema`, `run_sql`, `search_policies`; calls each; shows `DELETE FROM orders` rejected | no LLM or network needed |
| 8 | Fine-tuning (2 min) | slide, §13.6 and §18.6 | see table below | - |
| 9 | Evaluation (1 min) | slide, §18.5 | SQL 42/42 correct; end-to-end 50/53; numbers grounded 40/40; retrieval Hit@3 1.00 dev / 0.96 held-out | - |
| 10 | Limitations (0.5 min) | slide, §27 | Fictional policies, free-tier LLM and its variability, small single-author evaluation sets | - |

Optional extra questions that showed the fixes: **"Can I delete my order?"** (everyday wording -> cancellation policy, about 1-2 s) and **"How many delivery attempts does the carrier make?"** (numeric policy rule -> "up to 3", about 1 s; the rule-based router used to send this to SQL).

**Slide content for the fine-tuning step** (task: route a question to `sql`, `policy` or `both`; models: R0 rules, R1 TF-IDF + logistic regression, R2 fine-tuned DistilBERT, 3 seeds):

| Router | Test acc. | Challenge acc. | Fresh set acc. | Latency |
|---|---|---|---|---|
| R0 rule-based | 0.52 | 0.57 | 0.47 | 0.2 ms |
| R1 TF-IDF + LR (deployed) | 0.98 | 0.90 | 0.97 | 4 ms |
| R2 DistilBERT | 0.995 | 0.92 | 0.98 | 68 ms (CPU) |

Talking points: (1) the rules scored 100% on their own tuning set but only about 50% on new wording; (2) a classical model nearly matches the transformer, so the cheap one is deployed; (3) one honest error case: "How many delivery attempts does the carrier make?" was sent to SQL because of "how many"; adding training examples of that class fixed it (0.80 -> 0.97 on questions written beforehand) and end-to-end passes went from 47/53 to 50/53; (4) caveats: all data written by the assistant, no human annotation.

**Backup plan (in order):**
1. *Gemini slow or briefly overloaded (503) or rate limited (429):* the UI shows a clear message; wait a minute and ask again. Answers asked in the last 5 minutes are served instantly from the cache without an LLM call.
2. *Gemini down or no internet for the LLM:* switch to the recorded material: `docs/demo_recorded_responses.json` (verbatim API responses with SQL, sources and traces) and `docs/screenshots/`; the MCP demo (`python demo_mcp.py`) and policy search work **without internet and without an LLM** because the embedding model is cached locally and the database is a local file.
3. *Local model:* an optional `ollama` provider exists (§18.7) but has never been tested with a real local model; do not rely on it during the demo unless you have tried it on the demo machine.
4. *Environment problems:* the database and policy index are prebuilt in `data/processed/` on the demo machine; the fresh-clone procedure is in the Quick start and was verified.
5. *Last resort:* the six screenshots in §21.5 and the recorded JSON are enough to walk through every step.

**Presentation outline (suggested 10 slides):** 1 problem and goal; 2 architecture diagram (§9.1); 3 data and policy knowledge base; 4 routing and orchestration (LangGraph nodes, bounded repair); 5 safety (read-only layers, refusal guard); 6 live demo (steps 3-7); 7 fine-tuning experiment (table above and one error); 8 evaluation results (SQL, retrieval, end-to-end, with the caveats); 9 limitations and future work (§25, §27); 10 questions. The slides are in the repository: `docs/ecommerce_policy_assistant_slides.pptx` (11 slides: title, three question types, architecture, data, one question's path, safety, live demo, router experiment, evaluation, limitations, closing; every slide has speaker notes). The numbers on the slides come from the result files in `evaluation/results/` and `finetuning/router/results.csv`. The deck is generated by `docs/build_slides.js` (pptxgenjs; needs `pptxgenjs`, `react-icons`, `react`, `react-dom`, `sharp` installed with npm, which are not project dependencies); editing the .pptx directly in PowerPoint is also fine.

**Rehearsal log (to be filled in by the presenter):** rehearsal 1: ____ min; rehearsal 2: ____ min. Target 10-12 minutes; if over, cut step 2 and the optional questions.

**Delivery checklist (verified 2026-12-15):**
- [x] No secrets: the full git history and working tree were scanned for Google and Anthropic key patterns (0 matches); `.env` is ignored and `.env.example` has always been the blank template.
- [x] No large files committed (no tracked file over 1 MB; the database, raw CSVs, embeddings and DistilBERT weights are ignored and reproducible).
- [x] Fresh-clone setup verified (clone, venv, install, build database and index, tests: 387 passed at that time, 390 now).
- [x] All tests pass (390 passed, 7 opt-in live tests skipped; the live tests also passed when run).
- [x] Results reproducible from saved seeds and configs (dataset seed 13; evaluation scripts resumable; before/after result files kept).
- [ ] Zip, if the course requires one: `git archive --format=zip -o ecommerce-policy-assistant.zip HEAD` (tracked files only, so no secrets or data).
- [x] Slides: `docs/ecommerce_policy_assistant_slides.pptx` (11 slides with speaker notes).
- [ ] Backup screen recording (optional) and the two timed rehearsals: to be done by the presenter.

---

## 24. Risks and Mitigation Strategies

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| 1 | Actual CSV schema differs from the plan | Low–Med | Med | **Mitigated:** Phase 1 verification completed and the plan matches the data (§5.4); the CSV remains the source of truth |
| 2 | LLM generates wrong-but-valid SQL (e.g., row multiplication) | High | High | Conventions in schema catalog; few-shot pitfalls; gold-set evaluation; optional views; show SQL in UI |
| 3 | LLM too slow / weak on a student laptop | Med | Med | Provider abstraction; smaller model or hosted API; cache schema; low token limits; keep prompts compact |
| 4 | LLM API cost/quota/network problems during demo | Med | High | Local fallback model; recorded backup; no dependence on external services at demo time if possible |
| 5 | Destructive SQL or prompt injection | Low | High | Defense-in-depth (§19); dedicated adversarial tests |
| 6 | Policy retrieval returns plausible but wrong passage | Med | Med | Section-level chunks, threshold calibration, citation, evaluation set; optional embeddings |
| 7 | Assistant invents policy rules | Med | High | "Only retrieved text" prompt; refusal template; groundedness checks; evaluation cases |
| 8 | Fine-tuned router does not beat baseline | Med | Low (still reportable) | Strong R1 baseline included; hard/challenge examples; honest error analysis |
| 9 | Router dataset leakage (paraphrases across splits) | Med | Med | Split by template/paraphrase group; separate challenge set |
| 10 | MCP SDK API changes or integration friction | Med | Med | Pin version; start with the smallest working server/client; follow current SDK documentation; keep tools as thin wrappers over tested modules |
| 11 | Scope creep (extra features) | High | Med | MVP checklist discipline; optional items only after MVP milestone |
| 12 | Time pressure at the end | High | High | Roadmap order puts MVP first; evaluation and documentation have reserved phases; weekly self-review |
| 13 | Policy documents inconsistent with data or each other | Med | Med | Peer review; consistent vocabulary with dataset; contradictions tests via evaluation |
| 14 | Data leakage / privacy concerns with hosted LLM | Low | Med | Send only question, schema, limited aggregated results; prefer local model for sensitive material |
| 15 | Evaluation set too small / biased | Med | Med | Document limitations; write questions in varied styles; second person review |
| 16 | Environment problems (versions, GPU) | Med | Med | Pinned requirements; training done locally on a 3 GB GPU in a separate venv; fresh-clone test done in Phase 16 |

---

## 25. Future Improvements

| Improvement | Description |
|---|---|
| Hybrid retrieval | BM25 + embeddings with reciprocal rank fusion; cross-encoder reranking |
| Text-to-SQL fine-tuning | Small coder model + parameter-efficient fine-tuning on a verified (question, SQL) set for this schema; compare with schema-prompted general LLM using result correctness |
| Schema linking / retrieval of schema parts | Needed only if the schema grows |
| Self-consistency for SQL | Generate several candidates, execute, vote on result |
| Semantic views / metrics layer | Curated views or a metrics dictionary for revenue, delivery delay, etc. |
| Multi-turn conversation | Session memory, follow-up questions ("and in 2018?"), query rewriting |
| Clarification questions | Ask the user when the question is ambiguous |
| Visualization | Auto-generated charts for grouped results |
| Policy versioning and effective dates | Answer "as of date" |
| Confidence calibration for the router | Calibrated probabilities; abstain/ask when uncertain |
| LLM-as-judge evaluation pipeline | Calibrated against manual labels |
| Streaming responses | Token streaming in API and UI |
| Authentication and rate limiting | If deployed beyond a demo |
| Containerization | Docker only if deployment/reproducibility on other machines becomes a real need |
| Geolocation analysis | Add aggregated `geolocation` table for map-based questions |

---

## 26. Key Design Decisions (Summary)

| Decision | Choice | Reason |
|---|---|---|
| Database | SQLite (stdlib driver, no ORM) | Zero setup, read-only mode, enough for ~100k rows |
| Schema source of truth | DDL + live introspection + hand-written catalog | No drift; rich meaning for the LLM |
| Retrieval | BM25 on section chunks (embeddings optional) | Simple, strong baseline on small domain text |
| Text-to-SQL | General LLM + schema prompting + few-shot + repair loop | No training needed; flexible; evaluable |
| Control flow | Deterministic pipeline controlled by the router | Testable; makes the router experiment meaningful |
| MCP | Official Python SDK, stdio, thin tool wrappers | Meets the requirement with minimal moving parts |
| Fine-tuning target | Query router (3-class) | Cheap, measurable, drop-in, realistic gains over rules |
| Router models | Rules → TF-IDF+LR → fine-tuned small transformer | Clear baseline ladder |
| UI | Streamlit calling FastAPI | Fastest path to a clear demo |
| Framework exclusions | Docker, Kubernetes, Redis, LlamaIndex, open-ended autonomous agents, vector DB, cloud | No clear benefit for this scope |
| Documentation | One `README.md` only | Professor's requirement; avoids drift between files |

---

*End of project plan. Keep this document updated as decisions are confirmed in Phase 1 (dataset verification) and as evaluation results become available.*

---

## 27. Known Limitations (honest summary)

**Data and scope**
- The database is the public Olist sample (2016-2018, Brazilian marketplace) and the six policy documents are **fictional**, written for this project. Answers are only as valid as those sources; there is no real company behind them.
- The assistant is **read-only** and has no notion of a logged-in customer: "my order" questions cannot be answered from data, only from general policy.

**LLM dependence**
- Answers need a hosted LLM. It was developed and evaluated only with **Gemini 2.5 Flash on the free tier** (15 requests/minute, intermittent 503 "high demand"). The Anthropic provider is implemented and unit-tested but was **never run live** (no credit). An optional local `ollama` provider exists (§18.7) but was never run against a real local model, so there is no tested fallback if Gemini is unavailable.
- Gemini ignores `temperature`, so output is not deterministic: the same question is phrased differently each time (8 repeats of one combined question were all correct, §18.7, but an earlier run once answered "cannot be answered"). A small answer cache (5 minutes, 64 questions) makes repeated questions consistent.
- Question text, the database schema and limited SQL result rows are sent to the hosted LLM (see §19); nothing else. Do not use it with confidential data.

**Routing**
- The default router (TF-IDF + logistic regression) scored 0.98 on its test set but 0.90-0.97 on the two handwritten challenge sets and mis-routes some numeric policy and implicit combined questions. Below confidence 0.6 it falls back to using both tools, which is correct but slower (up to about 10 s); the threshold was calibrated on the same sets used for tuning (§18.7). DistilBERT is more accurate but needs `torch` and is not the default.
- All router training and test questions and labels were written by the AI assistant (templates, seeds, noisy copies); there was no human annotation or inter-annotator check, so measured accuracy is optimistic for real users.

**Retrieval**
- Cosine similarity cannot separate off-topic from on-topic questions (§18.3.1): off-topic questions are rejected mainly by the answer step's `answerable` check, which depends on the LLM. The semantic model (`bge-small-en-v1.5`) is English-only; the query thesaurus used by BM25 is hand-written and small.

**Text-to-SQL**
- 42/42 on the gold set, but those questions were explicit and written by the same author as the prompts and schema notes; casual, vague or multi-step questions are less reliable, and the assistant states its metric assumption rather than asking a clarifying question.
- Results are capped (row limit and timeout), the preview shows only the first rows, and a valid query can still answer a different question than the user meant (the SQL is shown for that reason).

**Evaluation and testing**
- Every evaluation set is small (30-182 questions), single-author, and run once per question against a non-deterministic LLM; differences of one or two questions are noise. Groundedness is checked automatically for numbers only (no LLM judge, no full manual rubric review).
- The end-to-end "after Phase 15" result (50/53) is not an independent test: training data for the router was extended after seeing its failures (the fresh `challenge2` set is the independent evidence).
- The manual UI pass covered the example buttons, answer/sources/trace panels and the refused and unanswerable paths; the empty/over-long input and "API stopped, then restarted" screens are covered only by automated tests.

**Engineering**
- Streamlit and the API run locally on one machine with no authentication, rate limiting or HTTPS: not production-hardened. The MCP server is started as a subprocess per API process.
- DistilBERT weights (about 250 MB each) are not committed and must be retrained (`finetuning/router/train_distilbert.py`, 1-6 minutes on a 3 GB GPU). The TF-IDF model is a pickled scikit-learn pipeline: only load files you produced yourself.

