import utils
import processing
from pathlib import Path


# tool-1 list habits
# returns a list[dict] of habit names and types {"name": "habit_name", "type": "habit_type"}
def list_habits() -> list[dict]:
    """Return all available habit names with their types from the database."""
    print("DATABASE HABITS:", utils.fetch_habit_names())
    return utils.fetch_habit_names()
    

# tool-2 process habit
def analyse_habit(
    habit_name: str
) -> dict: 
    """
    Analyse a habit using data retrieved from PostgreSQL.

    Args:
        
        habit_name: Name of the habit to process.

    Returns:
    A JSON-safe dictionary containing three sections:
    - 'timeline': complete timeline of habit formatted as 'DD-MM-YYYY: VALUE' starting from the first engagement date.
    - 'behavior_context': A dictionary containing structural and temporal metadata for the habit.
    - 'metrics': A dictionary containing calculated consistency and streak statistics.
    """
    # fetch and process
    meta_df, raw_df = utils.fetch_habit_data(habit_name)
    
    # core capability
    result = processing.process_habit(
        meta_df,
        raw_df,
        habit_name
    )

    return result

DOCS_DIR = Path(__file__).parent / "docs"

# 3. Tool-3 get habit documentation
def get_habit_docs(habit_type: str) -> dict:
    """
    Retrieve the complete domain documentation (field glossary and pipeline mechanics)
    for a specified habit type.

    Args:
        habit_type: The habit category. Must be either 'YES_NO' or 'NUMERICAL'.

    Returns:
        A dictionary containing the output fields definitions and processing mechanics.
    """
    if habit_type not in ["YES_NO", "NUMERICAL"]:
        return {"error": "Invalid habit type. Must be 'YES_NO' or 'NUMERICAL'."}

    elif habit_type == "YES_NO":
        processing_path = DOCS_DIR / "binary_processing.md"
        fields_path = DOCS_DIR / "binary_output_fields.md"

    elif habit_type == "NUMERICAL":
        processing_path = DOCS_DIR / "numerical_processing.md"
        fields_path = DOCS_DIR / "numerical_output_fields.md"

    # convert content to string  

    fields_content = fields_path.read_text(encoding="utf-8") if fields_path.exists() else "Field documentation not found."
    processing_content = processing_path.read_text(encoding="utf-8") if processing_path.exists() else "Processing documentation not found."

    return {
        "habit_type": habit_type,
        "fields_definitions": fields_content,
        "pipeline_mechanics": processing_content
    }


# helper function to get a summary of all habits with their types

def create_summary_object(habit_name: str, habit_type: str, behavior_context: dict, metrics: dict) -> dict:
    return {
            "habit_name": habit_name,
            "habit_type": habit_type,
            "behavior_context": behavior_context,
            "metrics": metrics
            }
        
             

    



# 4th tool for MCP server
def get_habits_summary() -> list[dict]:
    """
    Fetches and processes result (behavior context and metrics) for all habits in the database.

    Args:
        None

    Returns:
        list[dict]: A list of dictionaries, one per valid habit, each containing:
            - habit_name (str): Name of the habit.
            - habit_type (str): "YES_NO" or "NUMERICAL".
            - behavior_context (dict): Habit engagement metadata.
            - metrics (dict): consistency, streaks, and performance metrics.
    """
    summary_list = []
    meta_df, habits_df = utils.fetch_all_habits_data()

    for habit_name in meta_df["Name"]:
        meta_row = meta_df[meta_df["Name"] == habit_name]
        habit_id = meta_row["habit_id"].iloc[0]  # extracting scalar

        habits_df_filtered = habits_df[habits_df["habit_id"] == habit_id].copy()
        raw_df = habits_df_filtered[["Date", "Value"]]
        result = processing.process_habit(
                meta_row,
                raw_df,
                habit_name,
                include_timeline=False
            )
        if "error" in result:
            continue  # Skip this habit if there's an error in processing
        result_summary = create_summary_object(habit_name, result["behavior_context"]["habit_type"], result.get("behavior_context"), result.get("metrics"))
        
        
        summary_list.append(result_summary)
    return summary_list


# 5th tool for MCP server


def get_monthly_habit_summary(start_date: str, end_date: str) -> list[dict]:
    
    """
        Fetches and processes habit data for all habits within the specified
        date range, returning behavior context and metrics.

        Args:
            start_date (str): Start date of the period (inclusive).
            end_date (str): End date of the period (inclusive).
            Both dates must be strings in YYYY-MM-DD format.
            Example: May 2026 uses start_date="2026-05-01"
            and end_date="2026-05-31".

        Returns:
            list[dict]: A list of dictionaries, one per habit with valid data
            in the specified date range, each containing:
                - habit_name (str): Name of the habit.
                - habit_type (str): "YES_NO" or "NUMERICAL".
                - behavior_context (dict): Habit engagement metadata.
                - metrics (dict): Consistency, streaks, and performance metrics.
    """

    summary_list = []
    meta_df, habits_df = utils.fetch_all_habits_data()

    for habit_name in meta_df["Name"]:
        meta_row = meta_df[meta_df["Name"] == habit_name]
        habit_id = meta_row["habit_id"].iloc[0]  # extracting scalar

        habits_df_filtered = habits_df[habits_df["habit_id"] == habit_id].copy()
        raw_df = habits_df_filtered[["Date", "Value"]]
        filtered_df = utils.filter_habit_data_by_date_range(raw_df, start_date, end_date)
        raw_df = filtered_df[["Date", "Value"]]
        if raw_df.empty:
            continue  # Skip this habit if there's no data in the specified date range
        result = processing.process_habit(
                meta_row,
                raw_df,
                habit_name,
                include_timeline=False
            )
        if "error" in result:
            continue  # Skip this habit if there's an error in processing
        result_summary = create_summary_object(habit_name, result["behavior_context"]["habit_type"], result.get("behavior_context"), result.get("metrics"))
        
        
        summary_list.append(result_summary)
    return summary_list
    
    
    