# Agentic SQL: Chat with Your Database

A Streamlit app where you ask questions about a database in plain English. A LangChain **SQL agent**, powered by a Groq-hosted LLM, inspects the schema, writes the SQL, runs it and explains the result.

It works with a local **SQLite** file (`student.db`, opened read-only) or a **MySQL** server.

---

## Table of Contents

1. [Features](#features)
2. [Tech Stack](#tech-stack)
3. [Project Structure](#project-structure)
4. [System Architecture](#system-architecture)
5. [Application Flow](#application-flow)
6. [Agent Reasoning Loop](#agent-reasoning-loop)
7. [Sequence Diagram](#sequence-diagram)
8. [Database Connection Logic](#database-connection-logic)
9. [UI Layout](#ui-layout)
10. [Setup & Installation](#setup--installation)
11. [Usage](#usage)
12. [Configuration Reference](#configuration-reference)
13. [Security Notes](#security-notes)
14. [Troubleshooting](#troubleshooting)

---

## Features

- Natural-language questions answered by SQL generated on the fly
- Two database backends: SQLite (default, read-only) and MySQL
- Live view of the agent's thoughts, tool calls and SQL queries (`StreamlitCallbackHandler`)
- Chat history kept in `st.session_state`, with a "Clear Message History" button
- Connection caching (`st.cache_resource`, 2-hour TTL)
- Groq API key entered at runtime and never written to disk

## Tech Stack

| Layer | Technology |
|---|---|
| UI | Streamlit |
| Agent framework | LangChain (`langchain-classic`, `langchain-community`, `langchain-core`) |
| LLM provider | Groq via `langchain-groq` (model `openai/gpt-oss-20b`) |
| Database access | SQLAlchemy 2.x, `sqlite3`, `mysql-connector-python` |
| Config | `python-dotenv` |

## Project Structure

```
10.Agentic_SQL/
├── app.py             # Streamlit app: UI, DB setup, agent, chat loop
├── styles.css         # Console theme (colors, fonts, chat and readout styling)
├── .streamlit/
│   └── config.toml    # Streamlit dark theme base
├── sqlite.py          # One-off script that creates and seeds student.db
├── student.db         # SQLite database (table: STUDENT)
├── requirements.txt   # Pinned dependencies
├── .env               # Optional environment variables (not committed)
└── README.md
```

**`STUDENT` table schema**

| Column | Type |
|---|---|
| NAME | VARCHAR(25) |
| CLASS | VARCHAR(25) |
| SECTION | VARCHAR(25) |
| MARKS | INT |

---

## System Architecture

```mermaid
flowchart TB
    User([User])

    subgraph Frontend["Streamlit Frontend (app.py)"]
        Sidebar["Sidebar<br/>DB selector, MySQL credentials,<br/>Groq API key, Clear history"]
        Chat["Chat area<br/>chat_input and chat_message"]
        Session[("st.session_state<br/>messages")]
    end

    subgraph Agent["LangChain SQL Agent"]
        Executor["AgentExecutor<br/>(tool-calling agent)"]
        Toolkit["SQLDatabaseToolkit"]
        subgraph Tools["SQL Tools"]
            T1["sql_db_list_tables"]
            T2["sql_db_schema"]
            T3["sql_db_query_checker"]
            T4["sql_db_query"]
        end
    end

    subgraph LLMLayer["LLM"]
        ChatGroq["ChatGroq<br/>openai/gpt-oss-20b"]
    end

    subgraph DBLayer["Data Layer"]
        Cache["st.cache_resource<br/>configure_db (TTL 2h)"]
        SQLDB["SQLDatabase<br/>(SQLAlchemy)"]
        SQLite[("SQLite<br/>student.db (read-only)")]
        MySQL[("MySQL server<br/>user-provided")]
    end

    GroqCloud{{"Groq Cloud API"}}
    Callback["StreamlitCallbackHandler"]

    User --> Sidebar
    User --> Chat
    Chat <--> Session
    Sidebar --> Cache
    Cache --> SQLDB
    SQLDB --> SQLite
    SQLDB --> MySQL

    Chat --> Executor
    Executor <--> ChatGroq
    ChatGroq <--> GroqCloud
    Executor --> Toolkit
    Toolkit --> Tools
    Tools --> SQLDB
    Executor -.streams steps.-> Callback
    Callback -.renders.-> Chat
```

### Component responsibilities

| Component | Responsibility |
|---|---|
| **Streamlit sidebar** | Choose the DB, collect MySQL credentials and the Groq API key |
| **`configure_db()`** | Builds and caches the `SQLDatabase` object for the chosen backend |
| **`ChatGroq`** | LLM client that decides which tool to call and writes the SQL |
| **`SQLDatabaseToolkit`** | Bundles the four SQL tools the agent can use |
| **`create_sql_agent`** | Wires the LLM and toolkit into an `AgentExecutor` |
| **`StreamlitCallbackHandler`** | Streams the agent's intermediate steps into the UI |
| **`st.session_state`** | Keeps the conversation across Streamlit reruns |

---

## Application Flow

What happens on each Streamlit run, since Streamlit re-executes `app.py` on every interaction:

```mermaid
flowchart TD
    A([App rerun]) --> B[load_dotenv and render title]
    B --> C{Selected DB option}
    C -- SQLite --> D[db_uri = USE_LOCALDB]
    C -- MySQL --> E[Show host, user, password, DB name inputs<br/>db_uri = USE_MYSQL]
    D --> F
    E --> F{Groq API key entered?}
    F -- No --> G[/Show info message<br/>st.stop/]
    F -- Yes --> H[Create ChatGroq model]
    H --> I[configure_db<br/>cached for 2 hours]
    I --> J[Build SQLDatabaseToolkit]
    J --> K[create_sql_agent<br/>tool-calling]
    K --> L{First run or<br/>Clear History clicked?}
    L -- Yes --> M[Reset messages to greeting]
    L -- No --> N
    M --> N[Render chat history]
    N --> O{User typed a question?}
    O -- No --> P([Wait for input])
    O -- Yes --> Q[Append user message<br/>and display it]
    Q --> R[agent.run query<br/>with StreamlitCallbackHandler]
    R --> S[Append assistant answer<br/>and display it]
    S --> P
```

---

## Agent Reasoning Loop

How the agent turns a question into an answer:

```mermaid
flowchart TD
    Q([User question]) --> L1[LLM decides:<br/>which tables exist?]
    L1 --> T1[[sql_db_list_tables]]
    T1 --> L2[LLM picks relevant tables]
    L2 --> T2[[sql_db_schema<br/>columns and sample rows]]
    T2 --> L3[LLM drafts SQL query]
    L3 --> T3[[sql_db_query_checker<br/>validate the SQL]]
    T3 --> T4[[sql_db_query<br/>execute on the database]]
    T4 --> OK{Query succeeded?}
    OK -- "No (error)" --> L4[LLM reads the error<br/>and rewrites the SQL]
    L4 --> T3
    OK -- Yes --> L5[LLM turns the rows<br/>into a plain-English answer]
    L5 --> A([Final answer shown in chat])
```

### Tools exposed by `SQLDatabaseToolkit`

| Tool | Purpose |
|---|---|
| `sql_db_list_tables` | Lists the tables in the database |
| `sql_db_schema` | Returns the schema and sample rows for chosen tables |
| `sql_db_query_checker` | Has the LLM double-check a query before it runs |
| `sql_db_query` | Executes the query and returns the rows |

---

## Sequence Diagram

One question, end to end:

```mermaid
sequenceDiagram
    actor U as User
    participant S as Streamlit UI
    participant A as AgentExecutor
    participant L as ChatGroq (Groq API)
    participant T as SQL Tools
    participant D as Database

    U->>S: "Who scored the highest marks?"
    S->>S: Append to session_state
    S->>A: agent.run(query, callbacks)
    loop Until the agent has a final answer
        A->>L: Messages and tool definitions
        L-->>A: Tool call or final answer
        alt Tool call
            A->>T: Execute tool (list tables, schema, check, query)
            T->>D: SQL
            D-->>T: Rows or error
            T-->>A: Observation
            A-->>S: Stream thought, action and observation
        end
    end
    A-->>S: Final answer text
    S->>S: Append to session_state
    S-->>U: "HARSH scored the highest (98)."
```

---

## Database Connection Logic

```mermaid
flowchart TD
    Start([configure_db called]) --> Which{db_uri}
    Which -- USE_LOCALDB --> P[Resolve student.db path<br/>next to app.py]
    P --> RO["sqlite3.connect<br/>file:...?mode=ro (read-only)"]
    RO --> E1[SQLAlchemy engine<br/>sqlite:/// with custom creator]
    E1 --> R1([Return SQLDatabase])

    Which -- USE_MYSQL --> V{All four fields filled?<br/>host, user, password, db}
    V -- No --> Err1[/st.error and st.stop/]
    V -- Yes --> Enc[URL-encode password<br/>quote_plus]
    Enc --> CS["mysql+mysqlconnector://user:pass@host/db"]
    CS --> Try{create_engine<br/>succeeds?}
    Try -- Yes --> Ok[st.success] --> R2([Return SQLDatabase])
    Try -- No --> Err2[/st.error and st.stop/]
```

---

## UI Layout

```
┌───────────────────────────┬───────────────────────────────────────────┐
│ SIDEBAR                   │  Langchain: Chat with SQL Database        │
│                           │                                           │
│ Choose the Database       │  ┌─────────────────────────────────────┐  │
│  (o) SQLite3 (student.db) │  │ assistant: How can i help you       │  │
│  ( ) MySQL Database       │  │ user:      Who has the top marks?   │  │
│                           │  │ assistant: [agent thoughts + SQL]   │  │
│ [MySQL fields, if chosen] │  │            HARSH scored 98.         │  │
│  Hostname / User /        │  └─────────────────────────────────────┘  │
│  Password / DB name       │                                           │
│                           │  ┌─────────────────────────────────────┐  │
│ Groq API Key  [*********] │  │ Ask anything from the database....  │  │
│ [Clear Message History]   │  └─────────────────────────────────────┘  │
└───────────────────────────┴───────────────────────────────────────────┘
```

---

## Setup & Installation

### Prerequisites

- Python 3.10+
- A [Groq API key](https://console.groq.com)
- (Optional) A running MySQL server

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Create the SQLite database (first time only)

```bash
python sqlite.py
```

This creates `student.db` with a `STUDENT` table and two sample rows. It fails with "table already exists" if you run it again on an existing `student.db`. Delete the file first if you want to re-seed.

### 3. (Optional) Prepare MySQL

```sql
CREATE DATABASE genai;
USE genai;
CREATE TABLE STUDENT (NAME VARCHAR(25), CLASS VARCHAR(25), SECTION VARCHAR(25), MARKS INT);
INSERT INTO STUDENT VALUES ('HARSH','GenAI','A',98), ('VAISHALI','Data Science','A',95);
```

### 4. Run the app

```bash
streamlit run app.py
```

---

## Usage

1. Open the URL Streamlit prints (usually `http://localhost:8501`).
2. In the sidebar, choose **SQLite3 Database** or **MySQL Database**.
3. For MySQL, enter host, username, password and database name.
4. Paste your **Groq API key**.
5. Ask a question in the chat box.

**Example questions**

- "How many students are there?"
- "Who scored the highest marks?"
- "List all students in the GenAI class."
- "What is the average marks in section A?"

---

## Configuration Reference

| Setting | Where | Default |
|---|---|---|
| Groq API key (user) | Sidebar input, always takes priority | none |
| Groq API key (shared default) | `GROQ_API_KEY` in `.env` or `.streamlit/secrets.toml` | none (optional fallback) |
| LLM model | `app.py` (`ChatGroq(model=...)`) | `openai/gpt-oss-20b` |
| Agent type | `app.py` (`create_sql_agent`) | `tool-calling` |
| SQLite file | `app.py` (`configure_db`) | `student.db` next to `app.py` |
| MySQL host | Sidebar input | `localhost` |
| MySQL user | Sidebar input | `root` |
| DB connection cache | `@st.cache_resource(ttl=7200)` | 2 hours |

---

## Security Notes

- **SQLite is opened read-only** (`mode=ro`), so the agent cannot modify `student.db`.
- **MySQL has no such guard.** The agent runs whatever SQL the LLM writes, including `INSERT`, `UPDATE` and `DROP`, with the credentials you give it. Use a MySQL account with `SELECT`-only privileges.
- The Groq API key is typed into a password field and is not stored on disk.
- Never commit `.env` or any file containing credentials.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `401 Invalid API Key` | The Groq key is wrong or expired. Generate a new one. |
| `Tool choice is none, but model called a tool` | The text-based ReAct agent was used with gpt-oss. Use `agent_type='tool-calling'` (already set), or switch to a model like `llama-3.3-70b-versatile`. |
| `ModuleNotFoundError: langchain_groq` or `mysql` | Install `requirements.txt` in the same environment you run Streamlit from. |
| `Please Provide all MySQL connection Details` | One of the four MySQL fields is empty. |
| Chat history disappears after each message | The history loop must sit outside the `if` that initialises `messages` (already fixed). |
| MySQL connection refused | Check that the MySQL service is running on port 3306 and the credentials are correct. |
