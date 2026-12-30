# Goal
Build an analytical Text-to-SQL agent that lets users query a pharmacy database in natural language.

# Agent Architecture
A supervisor agent talks to the user and plans the work. A reusable SQL subgraph turns one clear task into a working query.

## Supervisor
1. **Receive** the user's question. Use the conversation history to resolve follow-ups (e.g., "and for 2025?").
2. **Break it down** into plain sentences (dates, KPIs, filters, etc.).
3. **Plan:** create a list of tasks, each with an ID, goal and dependencies (`depends_on`). Use a single task when one query can answer the question. Split only when the parts measure unrelated things or summarize data at different levels. Shared definitions (date range, KPI meaning, filters) come from the approved breakdown.
4. **Dispatch** tasks to SQL subgraphs. Run independent tasks in parallel (LangGraph `Send`). A dependent task waits for the results it needs.
5. **Merge** results. Do joins and calculations in Python (e.g., pandas), not in the LLM.
6. **Respond** with a simple sentence or a table if needed.

## SQL Subgraph
1. **Retrieve context** from Qdrant (database schema, unique categorical values, few-shot examples) using query tools, in a ReAct loop.
2. **Generate** the SQL query.
3. **Validate the query:**
   - Run `EXPLAIN <query>` to get a report or a database error.
   - Pass it to an LLM that checks for syntax errors and whether the query matches the task and the user's intent, using the Qdrant context.
   - If there is a problem, the LLM modifies the query and validates it again.
4. **Execute** the query. If execution fails, return to the validation LLM to correct it.
5. **Return** a fixed format: task ID, SQL, columns, rows and status.

## Loop Limit
Allow at most 3 correction attempts per query, counting both validation and execution errors. If a task still fails, show the successful results and say which part is missing.

# Database Safety
- The agent connects to the pharmacy database with a read-only user.
- Allow only a single `SELECT` statement (CTEs allowed).
- Set a query timeout and a row limit.
- Use only plain `EXPLAIN` for validation. Never use `EXPLAIN ANALYZE`.

# Conversation Memory
- Use LangGraph checkpoints with a PostgreSQL checkpointer to keep conversation state and resume after HITL validation.
- Store chat history in PostgreSQL, running in Docker, in a database separate from the pharmacy data.
- Support follow-up questions within a chat.

# Database
- Use PostgreSQL, running in Docker.
- Implement the following **12-table** pharmacy database schema (strictly fewer than 15 tables).
- Seed the database with realistic data.

## Schema Definition (12 Tables)

1. **`branches`**
   - `id` (SERIAL PRIMARY KEY)
   - `name` (TEXT, NOT NULL)
   - `city` (TEXT, NOT NULL)
   - `address` (TEXT)
   - `phone` (TEXT)
   - `opened_at` (DATE)

2. **`employees`**
   - `id` (SERIAL PRIMARY KEY)
   - `branch_id` (INTEGER REFERENCES branches(id))
   - `full_name` (TEXT, NOT NULL)
   - `role` (TEXT, NOT NULL) — e.g., `'Pharmacist'`, `'Pharmacy Technician'`, `'Cashier'`, `'Manager'`
   - `license_number` (TEXT) — nullable for non-pharmacists
   - `password_hash` (TEXT, NOT NULL) — *sensitive: never expose in Qdrant or query results*
   - `hired_at` (DATE)

3. **`patients`**
   - `id` (SERIAL PRIMARY KEY)
   - `full_name` (TEXT, NOT NULL)
   - `email` (TEXT, UNIQUE)
   - `phone` (TEXT)
   - `date_of_birth` (DATE)
   - `gender` (TEXT) — `'M'`, `'F'`, `'Other'`
   - `insurance_provider` (TEXT) — e.g., `'CNSS'`, `'CNOPS'`, `'AXA'`, `'Wafa Assurance'`, `'None'`
   - `created_at` (TIMESTAMP)

4. **`categories`**
   - `id` (SERIAL PRIMARY KEY)
   - `name` (TEXT, NOT NULL UNIQUE) — e.g., `'Antibiotics'`, `'Analgesics'`, `'Cardiovascular'`, `'Dermatology'`, `'Vitamins'`, `'Respiratory'`
   - `description` (TEXT)

5. **`suppliers`**
   - `id` (SERIAL PRIMARY KEY)
   - `name` (TEXT, NOT NULL)
   - `contact_email` (TEXT)
   - `phone` (TEXT)
   - `country` (TEXT)

6. **`medications`**
   - `id` (SERIAL PRIMARY KEY)
   - `category_id` (INTEGER REFERENCES categories(id))
   - `supplier_id` (INTEGER REFERENCES suppliers(id))
   - `sku` (TEXT, UNIQUE NOT NULL)
   - `name` (TEXT, NOT NULL)
   - `generic_name` (TEXT)
   - `form` (TEXT) — e.g., `'Tablet'`, `'Capsule'`, `'Syrup'`, `'Injection'`, `'Cream'`, `'Inhaler'`
   - `strength` (TEXT) — e.g., `'500mg'`, `'100ml'`
   - `requires_prescription` (BOOLEAN, DEFAULT FALSE)
   - `unit_price` (NUMERIC(10,2), NOT NULL)
   - `cost_price` (NUMERIC(10,2), NOT NULL)

7. **`inventory`**
   - `id` (SERIAL PRIMARY KEY)
   - `branch_id` (INTEGER REFERENCES branches(id))
   - `medication_id` (INTEGER REFERENCES medications(id))
   - `batch_number` (TEXT, NOT NULL)
   - `quantity_on_hand` (INTEGER, NOT NULL)
   - `reorder_level` (INTEGER, NOT NULL)
   - `expiry_date` (DATE, NOT NULL)
   - `updated_at` (TIMESTAMP)

8. **`prescriptions`**
   - `id` (SERIAL PRIMARY KEY)
   - `patient_id` (INTEGER REFERENCES patients(id))
   - `prescribing_doctor` (TEXT, NOT NULL)
   - `issued_date` (DATE, NOT NULL)
   - `expiry_date` (DATE, NOT NULL)
   - `status` (TEXT, NOT NULL) — `'Active'`, `'Filled'`, `'Expired'`, `'Cancelled'`
   - `notes` (TEXT)

9. **`prescription_items`**
   - `id` (SERIAL PRIMARY KEY)
   - `prescription_id` (INTEGER REFERENCES prescriptions(id))
   - `medication_id` (INTEGER REFERENCES medications(id))
   - `dosage_instructions` (TEXT)
   - `quantity_prescribed` (INTEGER, NOT NULL)
   - `refills_allowed` (INTEGER, DEFAULT 0)

10. **`sales`**
    - `id` (SERIAL PRIMARY KEY)
    - `branch_id` (INTEGER REFERENCES branches(id))
    - `patient_id` (INTEGER REFERENCES patients(id)) — nullable for walk-in OTC sales
    - `employee_id` (INTEGER REFERENCES employees(id))
    - `prescription_id` (INTEGER REFERENCES prescriptions(id)) — nullable for OTC sales
    - `sale_date` (TIMESTAMP, NOT NULL)
    - `payment_method` (TEXT, NOT NULL) — `'Cash'`, `'Card'`, `'Insurance'`, `'Mixed'`
    - `insurance_covered_amount` (NUMERIC(10,2), DEFAULT 0)
    - `total_amount` (NUMERIC(10,2), NOT NULL)
    - `status` (TEXT, NOT NULL) — `'Completed'`, `'Partially Returned'`, `'Returned'`

11. **`sale_items`**
    - `id` (SERIAL PRIMARY KEY)
    - `sale_id` (INTEGER REFERENCES sales(id))
    - `medication_id` (INTEGER REFERENCES medications(id))
    - `quantity` (INTEGER, NOT NULL)
    - `unit_price` (NUMERIC(10,2), NOT NULL)
    - `discount` (NUMERIC(10,2), DEFAULT 0)
    - `line_total` (NUMERIC(10,2), NOT NULL)

12. **`returns`**
    - `id` (SERIAL PRIMARY KEY)
    - `sale_id` (INTEGER REFERENCES sales(id))
    - `medication_id` (INTEGER REFERENCES medications(id))
    - `quantity_returned` (INTEGER, NOT NULL)
    - `refund_amount` (NUMERIC(10,2), NOT NULL)
    - `reason` (TEXT) — e.g., `'Expired'`, `'Damaged Packaging'`, `'Wrong Medication'`, `'Adverse Reaction'`
    - `return_date` (TIMESTAMP, NOT NULL)

## Data Realism
- Use proper types, such as `TIMESTAMP` for dates/times.
- Include seasonal peaks (e.g., higher respiratory/cold & flu medication sales in winter, allergy meds in spring), growth over time, best-selling medications, near-expiry stock in `inventory`, and some returns.
- Keep totals (`sales.total_amount`, `sale_items.line_total`) and foreign keys consistent.
- Never expose sensitive columns (`password_hash`) in Qdrant or in results.
- Give the model today's date so it can resolve relative periods like "last month".

## Seeding Size
| Data | Size |
|---|---|
| Date range | January 2024 to the seeding day |
| Branches | 15 |
| Employees | 120 (~8 per branch) |
| Categories | 12 |
| Suppliers | 30 |
| Medications | 400 |
| Inventory lots | ~2,400 (batches/expiry rows across branches & SKUs) |
| Patients | 5,000 |
| Prescriptions | 20,000 |
| Prescription items | ~45,000 (~2.25 per prescription) |
| Sales | 50,000 |
| Sale items | ~120,000 (~2.4 per sale) |
| Returns | ~3,500 (~7% of sales, covering partial & full returns) |
| Few-shot examples | 60–80 |

Use a fixed random seed and reference date so results are reproducible.

## Table README Files
Create one README per table, to be stored in Qdrant, in this format:

```markdown
# Table Name: patients
## Description:
Stores registered pharmacy patients and their insurance details.

## Columns:

| column name | description | type | value example |
|---|---|---|---|
| id | Unique identifier for the patient | INTEGER | 1 |
| full_name | Full name of the patient | TEXT | Alice Bennis |
| email | Contact email, must be unique | TEXT | alice.bennis0@email.com |
| phone | Contact phone number | TEXT | 212643308443 |
| date_of_birth | Patient date of birth | DATE | 1990-05-14 |
| gender | Patient gender | TEXT | F |
| insurance_provider | Insurance provider name or None | TEXT | CNSS |
| created_at | Date/time the patient record was created | TIMESTAMP | 2024-07-26 05:37:08 |

## Primary Key:
- id

## Foreign Key:
This table has no foreign keys
```

## Unique Values File
Create a JSON file of unique categorical values:

```json
[
  { "table": "", "column": "", "value": "" }
]
```

## Few-Shot Examples File
Generate examples covering simple to complex questions (totals, joins, prescription vs. OTC ratios, expiry checks, insurance coverage, date comparisons, rankings, multi-step), verify that each query runs, and store them in a JSON file:

```json
[
  { "question": "", "query": "" }
]
```

# Qdrant Collections
| Collection | Vector | Metadata |
|---|---|---|
| Table descriptions | README description of each table | Table name |
| Unique values | Unique value | Table and column names |
| Examples | Question | SQL query |

# Tech Stack
- **Orchestration:** LangChain / LangGraph
- **Backend:** Python, FastAPI
- **Frontend:** Python, Streamlit
- **LLM:** Groq Cloud API, with `python-dotenv` to load the key
- **Embeddings:** Qwen3 Embedding (`qwen3-embedding`) through Ollama

# Docker
Create a `docker-compose.yml` that runs the project, with containers for:
- **backend:** FastAPI
- **frontend:** Streamlit (connecting to the FastAPI backend via HTTP)
- **qdrant:** Qdrant server
- **postgres:** PostgreSQL, with separate databases for the pharmacy data and for chat history and LangGraph checkpoints
- **ollama:** serves `qwen3-embedding:0.6b`, pulled automatically on first start and kept in a volume. Set `OLLAMA_BASE_URL=http://ollama:11434`.

# Project Structure and Code
- Keep the project well structured.
- Store all variables (temperature, etc.) in a config file:
- Create a project `README.md` that follows documentation best practices and covers:
  - Project overview and features
  - Architecture, including the agent workflow
  - Tech stack
  - Folder structure
  - Setup and run instructions (environment variables, Docker, database seeding)
  - API endpoints
  - Usage examples
- Add `.gitignore` and `.dockerignore` files.

```python
load_dotenv()

@dataclass
class Settings:
    # LLM
    llm_provider: str = os.getenv("LLM_PROVIDER", "groq")
    llm_model: str = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    llm_api_key: str = os.getenv("GROQ_API_KEY", "")
    llm_temperature: float = 0.0

    # Embeddings
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "qwen3-embedding:0.6b")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    # Limits
    max_retries: int = 3
    query_timeout_seconds: int = 30
    query_row_limit: int = 1000


settings = Settings()
```

- Put states, prompts, Pydantic classes (non-state), etc. in separate files.
- Follow REST API conventions in FastAPI, with clear endpoints.

# Streamlit Interface

## Features
- A chat interface using `st.chat_input` and `st.chat_message` with support for rendering tables (`st.dataframe`) and expandable SQL/task execution details (`st.expander`).
- A sidebar containing chat history, a "New Chat" button, a dark/light mode theme toggle, and configuration settings.
- A model switcher in the sidebar that dynamically fetches available models from Groq's API via the backend (no hardcoded list), showing only chat models that support tool calling.
- Persist session state properly across Streamlit reruns and sync chat history with the FastAPI/PostgreSQL backend.

## Design & Styling
- Use custom CSS (`st.markdown(..., unsafe_allow_html=True)`) and `.streamlit/config.toml` to establish a clean, clinical, intentional visual identity (avoid default Streamlit styling and generic purple/blue AI gradients).
- Create clear visual hierarchy with intentional spacing, readable typography, and high-contrast light/dark themes.
- Include proper loading (`st.spinner` / `st.status`), empty, error (`st.error`), and disabled states.
- Ensure the layout works cleanly across different screen widths.