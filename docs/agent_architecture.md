# Agent Architecture

## 1. Overview

The Habit Processing Engine uses Google Agent Development Kit (ADK) to provide a conversational interface for querying and analyzing habit data.

The agent layer sits on top of the existing deterministic habit-processing engine. It does not replace the underlying processing logic. Instead, it uses MCP tools to retrieve habit data, execute the processing pipelines, and obtain domain documentation.

The architecture consists of:

- **Root Agent:** Handles user requests and coordinates the analysis workflow.
- **Habit Resolver Agent:** Identifies the exact habit name and type from the database.
- **MCP Server:** Exposes the habit-processing functions as tools.
- **Processing Engine:** Performs deterministic binary and numerical habit analysis.
- **PostgreSQL Database:** Stores habit metadata and recorded habit entries.

## 2. High-Level Architecture

```text
                  User
                   |
                   v
             Root Agent
          (habit_analysis)
                   |
          +--------+---------+
          |                  |
          v                  v
   Habit Resolver       MCP Toolset
       Agent                 |
          |          +-------+----------------+
          |          |       |       |        |
          v          v       v       v        v
      list_habits  analyse  summaries  docs  monthly
          |          |       |       |        |
          +----------+-------+-------+--------+
                             |
                             v
                         MCP Server
                             |
                             v
                        mcp_tools.py
                             |
                 +-----------+-----------+
                 |                       |
                 v                       v
             utils.py               processing.py
                 |                       |
                 v                       v
           PostgreSQL DB          Binary / Numerical
                                    Processing
```

## 3. Root Agent

The root agent is defined in `agent.py` and is named `habit_analysis`.

It acts as the primary conversational interface between the user and the habit-processing system.

**Responsibilities:**

- Understand the user's request.
- Determine whether the request concerns one habit or multiple habits.
- Coordinate habit resolution when a specific habit is requested.
- Invoke the appropriate MCP tools.
- Retrieve domain documentation when interpreting processing results.
- Present results using the information returned by the tools.

The root agent uses the `LiteLlm` interface with the `openai/gpt-4o-mini` model.

It has access to the MCP toolset and the Habit Resolver Agent through an `AgentTool`.

## 4. Habit Resolver Agent

The Habit Resolver Agent is defined in `agent.py` and is named `habit_resolver`.

Its responsibility is to map informal user queries to the exact habit names stored in the database.

It first calls the `list_habits` tool to retrieve available habit names and their types.

It then returns a structured response using the `HabitResolution` output schema.

Output Schema:

The Habit Resolver Agent uses two Pydantic models to define its structured output:

1. HabitCandidate

Represents an individual habit candidate and contains:
- name: Exact habit name retrieved from the database.
- type: Habit category (YES_NO or NUMERICAL).

2. HabitResolution

Defines the overall response returned by the resolver and contains:
- status: Resolution outcome.
- habit_name: Exact matched habit name, if available.
- habit_type: Type of the matched habit, if available.
- candidates: List of potential habit matches, if applicable.
- message: Additional response message, if applicable.

### Resolution statuses

| Status | Description |
|---|---|
| `matched` | Exactly one habit matches the user's request. |
| `not_found` | No matching habit exists in the database. |
| `ambiguous` | Multiple habits could match the request. |
| `list_all` | The user requested all available habits. |

The resolver does not perform habit analysis or calculate metrics. Its responsibility is limited to habit identification and type resolution.

The root agent uses the resolved habit name to request further analysis.

## 5. MCP Integration

The system uses the Model Context Protocol (MCP) to expose Python functions as tools that the ADK agents can invoke.

The MCP integration is implemented through two files:

- `mcp_server.py`
- `mcp_tools.py`

### MCP Server

`mcp_server.py` creates an MCP server named `habit-processing-mcp`.

It:

1. Wraps Python functions using ADK's `FunctionTool`.
2. Converts the tools into MCP-compatible tool definitions.
3. Exposes the tools through the `list_tools` handler.
4. Receives tool requests through the `call_tool` handler.
5. Executes the corresponding functions.
6. Returns the results as MCP text content.

The server uses **STDIO transport**.

### MCP Client

The root agent connects to the MCP server using ADK's `McpToolset`.

The connection is configured in `agent.py` using `StdioConnectionParams` and `StdioServerParameters`.

## 6. Available MCP Tools


The MCP server currently exposes five tools.

| Tool | Responsibility |
|---|---|
| `list_habits` | Retrieves all available habit names and types. |
| `analyse_habit` | Processes one specified habit and returns its timeline, behavioral context, and metrics. |
| `get_habit_docs` | Retrieves processing documentation and output-field definitions for a habit type. |
| `get_habits_summary` | Processes all habits and returns their summaries without daily timelines. |
| `get_monthly_habit_summary` | Processes all habits data within a specified date range and returns summaries. |

These tools are implemented in `mcp_tools.py` and exposed through `mcp_server.py`.

## 7. Data Retrieval and Processing

The MCP tools use `utils.py` to retrieve data from PostgreSQL.

The database contains two relevant tables:

- `habit_metadata`: Stores habit_id, habit names, type, frequency denominators, target types, and target values.
- `habit_data`: Stores recorded habit_id, dates and values.

The two tables are related through the habit_id field. Each habit has a unique habit_id in habit_metadata, which is used to associate its recorded entries in habit_data with the corresponding habit metadata.

The `analyse_habit` tool follows this sequence:

1. Receives the exact habit name.
2. Retrieves the corresponding metadata and raw habit entries from PostgreSQL.
3. Passes the retrieved DataFrames to `processing.process_habit()`.
4. The processing engine determines the habit type and executes the appropriate pipeline.
5. Returns the resulting timeline, behavioral context, and metrics.

The processing logic remains deterministic and is separate from the LLM-based agent layer.

## 8. Agent Workflow

### Single-habit analysis

```text
User requests habit analysis
          |
          v
      Root Agent
          |
          v
   Habit Resolver Agent
          |
          v
      list_habits
          |
          v
  Resolve exact habit name
          |
          v
  Check resolution status
          |
     +----+----------------+
     |         |           |
   Matched  Ambiguous   Not Found
     |         |           |
     v         v           v
 analyse_habit Ask user   Inform user
     |
     v
 Retrieve processing documentation
 when interpretation is required
     |
     v
 Present analysis
```

### Multiple-habit analysis

When the user requests an overall summary or comparison across multiple habits, the root agent can call `get_habits_summary` directly.

If daily timeline information is required for a particular habit, it can subsequently call `analyse_habit` using the exact habit name returned by the summary.

## 9. Separation of Responsibilities

The architecture separates language understanding from data processing.

The LLM is responsible for understanding requests, selecting tools, and communicating results. The deterministic processing engine remains responsible for calculating habit statistics and reconstructing habit timelines.

This separation keeps the analytical logic independent of the conversational interface.


