import pandas as pd
from fastapi import UploadFile
import os
from pathlib import Path
import psycopg
from dotenv import load_dotenv


os.makedirs("temp", exist_ok=True)

#  Save uploaded file
async def save_file(file: UploadFile):
    file_path = os.path.join("temp", file.filename)
    with open(file_path, "wb") as buffer:
        chunk = await file.read(1024)
        while chunk:
            buffer.write(chunk)
            chunk = await file.read(1024)
    return file_path


# load data
def load_data(file_path):
    df = pd.read_csv(file_path)
    return df

# clean dates

def parse_dates(date_series):
    
    
    date_series = date_series.dropna().astype(str).str.replace("-", "/") #str is the string accessor just like dt
    sample_date = date_series.iloc[0]
    parts = sample_date.split("/")

    if len(parts[0]) == 4:  # Year is first
        return pd.to_datetime(date_series, format="%Y/%m/%d")
    elif len(parts[2]) == 4:  # Year is last
        return pd.to_datetime(date_series, format="%d/%m/%Y")
    else:
        raise ValueError("Unknown date format")


# fetch data from database
load_dotenv()
DATABASE_URL = os.getenv("EXTERNAL_DATABASE_URL")


# fetch habit names
def fetch_habit_names():
    
    with psycopg.connect(DATABASE_URL) as connection:
        query = """
            SELECT name, type
            FROM habit_metadata
            
        """

        rows = connection.execute(query).fetchall()

    return [{"name": row[0], "type": row[1]} for row in rows]

# print("Fetched habit names :", fetch_habit_names())



# data retrieval function for MCP server integration
def fetch_habit_data(habit_name: str):
    if not DATABASE_URL:
        raise ValueError("EXTERNAL_DATABASE_URL is missing from .env")

    with psycopg.connect(DATABASE_URL) as connection:

        # retrieve meta data
        meta_query = """
            SELECT
                name AS "Name",
                type AS "Type",
                frequency_denominator AS "FrequencyDenominator", 
                target_type AS "Target Type",
                target_value AS "Target Value"
            FROM habit_metadata
            WHERE name = %s
        """

        meta_row = connection.execute(meta_query, (habit_name,)).fetchall() # comma makes it a tuple

        meta_df = pd.DataFrame(
            meta_row,
            columns=[
                "Name",
                "Type",
                "FrequencyDenominator",
                "Target Type",
                "Target Value",
            ],
        )

        # retrieve habit data
        habit_query = """
            SELECT
                date AS "Date",
                value AS "Value"
            FROM habit_data
            WHERE habit_id = (
                SELECT habit_id
                FROM habit_metadata
                WHERE name = %s
            )
            
        """

        habit_rows = connection.execute(habit_query, (habit_name,)).fetchall()

        raw_df = pd.DataFrame(
            habit_rows,
            columns=["Date", "Value"]
        )

    return meta_df, raw_df  

# meta_df maybe empty  

# what if we write meta_df .empty here and raise value error
# next step integration to mcp server


def fetch_all_habits_data():
    if not DATABASE_URL:
            raise ValueError("EXTERNAL_DATABASE_URL is missing from .env")

    with psycopg.connect(DATABASE_URL) as connection:
        meta_query = """
                    SELECT
                        habit_id AS "habit_id",
                        name AS "Name",
                        type AS "Type",
                        frequency_denominator AS "FrequencyDenominator", 
                        target_type AS "Target Type",
                        target_value AS "Target Value"
                    FROM habit_metadata
                    
                """

        meta_rows = connection.execute(meta_query).fetchall()
        meta_df = pd.DataFrame(
                    meta_rows,
                    columns=[
                        "habit_id",
                        "Name",
                        "Type",
                        "FrequencyDenominator",
                        "Target Type",
                        "Target Value",
                    ],
                )

        habits_query = """
                    SELECT
                        habit_id,
                        date AS "Date",
                        value AS "Value"
                    FROM habit_data
                    
                    """
        habits_rows = connection.execute(habits_query).fetchall()
        habits_df = pd.DataFrame(
                    habits_rows,
                    columns=["habit_id", "Date", "Value"]
                )
        return meta_df, habits_df


# filter habit data by date range

def filter_habit_data_by_date_range(habits_df_filtered, start_date, end_date):
    # Ensure the 'Date' column is in datetime format
    habits_df_filtered = habits_df_filtered.copy()
    start_date = pd.to_datetime(start_date, format="%d-%m-%Y")
    end_date = pd.to_datetime(end_date, format="%d-%m-%Y")
    
    habits_df_filtered["Date"] = parse_dates(habits_df_filtered["Date"])
    habits_df_filtered["Date"] = habits_df_filtered["Date"].dt.strftime("%d-%m-%Y")
    habits_df_filtered["Date"] = pd.to_datetime(habits_df_filtered["Date"], format="%d-%m-%Y")

    # Filter the DataFrame based on the provided date range

    filtered_df = habits_df_filtered[ (habits_df_filtered["Date"] >= start_date) &    
                                     (habits_df_filtered["Date"] <= end_date) ]      # vectorised operation, df[condition]

    # if invalid date range, filtered_df will be empty
    return filtered_df


        






        























 


 




