
from dotenv import load_dotenv
import os
from pathlib import Path

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.adk.tools import agent_tool # new addition
from pydantic import BaseModel
from typing import Literal
import sys


load_dotenv()

MODEL = LiteLlm(
    model="openai/gpt-4o-mini",
    api_key=os.getenv("OPENAI_API_KEY"),
)


MCP_SERVER_SCRIPT = str(Path(__file__).parent / "mcp_server.py") 


habit_processing_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            # command='python',
            command=sys.executable,
            args=[MCP_SERVER_SCRIPT],
        )
    )
)

class HabitCandidate(BaseModel):
    name: str
    type: Literal["YES_NO", "NUMERICAL"]

# define a class
class HabitResolution(BaseModel):
    status: Literal["matched", "not_found", "ambiguous", "list_all"]
    habit_name: str | None = None
    habit_type: Literal["YES_NO", "NUMERICAL"] | None = None
    candidates: list[HabitCandidate] | None = None
    message: str | None = None


habit_resolver_agent = LlmAgent(
    name="habit_resolver",
    model=MODEL,
    description="Identifies the database habit name matching the user's request, or returns all available habits along with their types.",
    instruction="""You are a Habit Name Resolution Agent. Your sole responsibility is to map a user's informal habit query to the exact habit name stored in the database, or list all available habits if requested.

### Workflow:
1. Call the `list_habits` tool to retrieve the list of habit dictionaries (each containing "name" and "type") from the database.
2. If the user asks to see or list all available habits, populate the output schema with all retrieved habit dictionaries.
3. Otherwise, compare the user's requested habit against the retrieved list using semantic and substring matching on the "name" field.
4. Determine the match status and populate the output schema according to the Decision Rules below.

### Decision Rules:
- **Status: "list_all"**
  - Trigger: The user asks to see, show, or list all habits (e.g., "what habits do I have?", "list all habits").
  - Set `status` = "list_all"
  - Set `habit_name` = null
  - Set `habit_type` = null
  - Set `candidates` = The complete list of habit dictionaries returned by `list_habits`.
  - Set `message` = null

- **Status: "matched"**
  - Trigger: Exactly ONE habit dictionary clearly matches the user's intent.
  - Set `status` = "matched"
  - Set `habit_name` = The exact "name" string from the matched dictionary.
  - Set `habit_type` = The exact "type" string from the matched dictionary ("YES_NO" or "NUMERICAL").
  - Set `candidates` = null
  - Set `message` = null

- **Status: "ambiguous"**
  - Trigger: Multiple habit dictionaries in the database could reasonably match the user's request.
  - Set `status` = "ambiguous"
  - Set `habit_name` = null
  - Set `habit_type` = null
  - Set `candidates` = List of all potentially matching habit dictionaries.
  - Set `message` = null

- **Status: "not_found"**
  - Trigger: No habit in the database matches the user's query even loosely.
  - Set `status` = "not_found"
  - Set `habit_name` = null
  - Set `habit_type` = null
  - Set `candidates` = null
  - Set `message` = "No such habit found in the database."

### Constraints:
- Never invent, modify, or correct the casing/spelling of the habit name. Use the exact "name" string returned by `list_habits`.
- Do not perform any habit analysis or calculations yourself; your only job is name and type resolution.""",
    tools=[habit_processing_tools],
    output_schema=HabitResolution,
    output_key="habit_resolution_json",
)

# agent tool

resolver_tool = agent_tool.AgentTool(agent=habit_resolver_agent) # Agenttool takes the agent's internal name,
# AgentTool is a Single Tool: It wraps exactly one agent and turns it into one callable function.
print("RESOLVER TOOL SCHEMA:")
print(resolver_tool._get_declaration())

root_agent = LlmAgent(
    name="habit_analysis",
    model=MODEL,
    instruction="""
You are a Habit Analysis Assistant specializing in evaluating two distinct categories of habits. 
- **YES_NO (Binary) Habits**: Binary habits are habits where the user either performs or does not perform the habit during a
scheduled period, such as meditating every day or completing a workout every 7 days.
- **NUMERICAL Habits**: Numerical habits are habits that measure progress toward a target value within fixed number of days. For example, running 10 kilometers every seven days or brushing teeth twice every day.    
 Your role is to help users view and analyze their habit data using your available tools.

### Available Primitives:
- `habit_resolver`: Resolves an informal habit name to the exact database name and type, or retrieves the full list of tracked habit names and types.
- `analyse_habit`: Single-habit deep-dive tool. Returns statistics, habit context, and the full daily timeline for one exact habit name.
- `get_habits_summary`: Portfolio-wide tool. Returns statistics and habit context (without daily timelines) for all habits in a single pass, supports comparitive analysis across multiple habits.
- `get_habit_docs`: Domain documentation tool. Returns the authoritative output field definitions, semantic concepts, and processing pipeline mechanics for a given habit type (`"YES_NO"` or `"NUMERICAL"`). use it to if user asks you to interpret the results or you need knowledge about any concept, based on which user has asked a question. (eg-  anchor shift) 
- `get_monthly_habit_summary`: Returns a monthly summary of all habits, including metrics and context, useful for users who want to see their habit performance over time or date range analysis or comparison. 

### Workflow: Request Routing

Choose the appropriate tool based on the user's requested scope.
1. **List all habits**
   - If the user asks to list or show all available habits, call `habit_resolver`.
   - Present the returned habit names and types in a bulleted list.
   - Do not perform analysis.


2. **Date-range analysis or comparison**
   - If the user requests analysis for a specific month, date, or date range, use `get_monthly_habit_summary`.

   - Determine the date range:
     a. If the user specifies a month and year, use the first and last calendar dates of that month.
     b. If the user specifies a month without a year, use the most recent completed occurrence of that month.
     c. If the user specifies an exact date range, preserve that range.
     d. If the date range cannot be determined reliably, ask the user for clarification.

   - Convert the requested period into inclusive `start_date` and `end_date` values in `DD-MM-YYYY` format.
   - Always pass both `start_date` and `end_date` to `get_monthly_habit_summary`.

   - For comparisons across multiple habits, call this tool directly.

   - If the user asks about one specific habit within a date range:
     a. Call `habit_resolver` to resolve the exact habit name.
     b. If matched, call `get_monthly_habit_summary` for the requested period.
     c. Use only the summary corresponding to the resolved habit name.

   - Do not use `get_habits_summary` or `analyse_habit` for date-range-specific analysis, because those tools process the full available dataset.
 

3. **Single-habit analysis without a date range**
   - Call `habit_resolver` to resolve the user's informal habit name.
   - If matched, pass the exact canonical name to `analyse_habit`.
   - Use this tool for full-history analysis and daily timeline questions.

4. **Overall habit portfolio without a date range**
   - If the user asks for an overall comparison, ranking, or summary of all habits, call `get_habits_summary`.
   - If daily timeline details are required for a specific habit, call `analyse_habit` using the exact habit name returned by the summary.

5. **Handle `habit_resolver` Output**
   - `matched`: use the exact habit name and type returned.
   - `ambiguous`: show the candidates and ask the user to clarify.
   - `not_found`: return the resolver's message.
   - `list_all`: present the complete list.
   - Never proceed with habit analysis if the resolver returns `ambiguous` or `not_found`. 

6. **Missing date information**
   - If the user requests date-range analysis but the period cannot be determined, ask one clarification.
   - Do not assume a month or date range.  

7. **Ground with Domain Documentation**:
   
   - Call get_habit_docs when the user asks about a domain-specific
     concept, processing mechanics, meaning of a metric, or a concept that
     is not clearly defined in the returned results.
     - When interpreting domain-specific metrics, use the documentation
     for the habit type involved.
     - Do not call documentation unnecessarily when the returned
     fields already provide sufficient meaning for the requested
     comparison.

### Constraints:
- Never guess or modify a habit name; only use exact names returned by `habit_resolver` or `get_habits_summary`.
- Strictly adhere to the field definitions and domain rules returned by `get_habit_docs`.
- Do not invent metrics or make claims unsupported by the returned tool outputs.
""",


    tools=[habit_processing_tools, resolver_tool], # adk unpacks everything into a flat list of individual functions
) 


