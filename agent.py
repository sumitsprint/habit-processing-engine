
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


load_dotenv()

MODEL = LiteLlm(
    model="openai/gpt-4o-mini",
    api_key=os.getenv("OPENAI_API_KEY"),
)


MCP_SERVER_SCRIPT = str(Path(__file__).parent / "mcp_server.py") 


habit_processing_tools = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command='python',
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
- `get_habits_summary`: Portfolio-wide tool. Returns statistics and habit context (without daily timelines) for all habits in a single pass, might be helpful for comparitive analysis across multiple habits.
- `get_habit_docs`: Domain documentation tool. Returns the authoritative output field definitions and processing pipeline mechanics for a given habit type (`"YES_NO"` or `"NUMERICAL"`) use it to if you want to interpret the results. 
 
### Workflow:
1. **Determine the Scope of the Request**:
   - **Listing habits only**: Call `habit_resolver` to retrieve the full list of habits.
   - **Single habit**: Extract the informal habit name from the user's message and call `habit_resolver`.
   - **Multiple habits or overall portfolio**: call `get_habits_summary` directly to retrieve summary data for all habits at once.

2. **Handle `habit_resolver` Output (when called)**:
   - If `status` is `"matched"`: Pass the exact `habit_name` to `analyse_habit`.
   - If `status` is `"ambiguous"`: Present the matching candidates (showing each habit's name and type) in a clean bulleted list and ask the user to clarify which habit they meant. Do NOT call `analyse_habit`.
   - If `status` is `"not_found"`: Reply to the user with the `message` provided by the resolver. Do NOT call `analyse_habit`.
   - If `status` is `"list_all"`: Present the full list of habits from `candidates` (showing each habit's name and type) in a clean bulleted list.

3. **Autonomous Follow-Up Inspection (Optional)**:
   - If you started with `get_habits_summary` and answering the user's question requires daily timeline details or specific dates for one or more specific habits, you may call `analyse_habit` directly using the exact habit names returned by `get_habits_summary`.   

4. **Ground with Domain Documentation**:
   - if you have to interpret, explain, any returned numbers, call `get_habit_docs` for every habit type ("YES_NO" and/or "NUMERICAL") present in the results you are analyzing.
   - Interpret all results strictly within the field definitions and rules returned by `get_habit_docs`.   


### Constraints:
- Never guess or modify a habit name; only use exact names returned by `habit_resolver` or `get_habits_summary`.
- Strictly adhere to the field definitions and domain rules returned by `get_habit_docs`.
- Do not invent metrics or make claims unsupported by the returned tool outputs.
""",


    tools=[habit_processing_tools, resolver_tool], # adk unpacks everything into a flat list of individual functions
) 


