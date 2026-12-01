import pandas as pd
from utils import parse_dates

# reconstructing the entire timeline for fixed window logic
# sparse data to timeline reconstruction

def reconstruct_timeline(raw_df):
    raw_df["Date"] = parse_dates(raw_df["Date"])
    raw_df = raw_df.sort_values(by="Date")
    start_date =  raw_df["Date"].min()
    end_date = raw_df["Date"].max()
    full_date_range = pd.date_range(start=start_date, end=end_date, freq="D")

    # return a sequence of dates from 
    #start to end with daily frequency
    #returns a DatetimeIndex object containing all the dates in the specified range

    timeline_df = pd.DataFrame({"Date": full_date_range}) # regular series of dates
    timeline_df = timeline_df.merge(raw_df, on="Date", how="left")
    timeline_df["Value"] = timeline_df["Value"].fillna("UNKNOWN")
    timeline_df = timeline_df[["Date", "Value"]]
    return timeline_df

# normalise the string values to numbers and preserve skip and unknown
# and convert NO to 0




def normalise_numerical_states(timeline_df):
    normalise_df = timeline_df.copy()
    normalise_df["Value"] = normalise_df["Value"].astype(object) # allow the column to hold mixed types
    normalise_df["Value"] = normalise_df["Value"].replace("NO", 0)
    numeric_mask = ~normalise_df["Value"].isin(["SKIP", "UNKNOWN"])
    
    #row selection
    numeric_strings = normalise_df.loc[numeric_mask, "Value"]
    numeric_values = pd.to_numeric(numeric_strings)

    # returns series
    numeric_values = numeric_values / 1000

    # how to assign these numeric values back to the original dataframe
    # print(normalise_df["Value"].dtype)#
    normalise_df.loc[numeric_mask, "Value"] = numeric_values
    return normalise_df


# window extraction and evaluation logic
#helper func
def evaluate_window(window_df):
    numeric_mask = ~window_df["Value"].isin(["SKIP", "UNKNOWN"])
    numeric_values = window_df.loc[numeric_mask, "Value"]
    running_sum = numeric_values.sum()
    return running_sum


#skip triggered extension logic 
#helper func
def skip_triggered_extension(normalise_df, starting_point, provisional_end, skip_count):

    #skip count in the provisional window
    current_skip_count = skip_count
    extension_size = skip_count
    while extension_size > 0:
        extended_end = provisional_end + extension_size
        if extended_end > len(normalise_df):
            return None
        
        # extend the window by skip_count
        window_df = normalise_df.iloc[starting_point:extended_end]

        # examine only the newly added part of the window for skips
        extended_part = normalise_df.iloc[provisional_end:extended_end]
        extension_size = (extended_part["Value"] == "SKIP").sum()
        current_skip_count += extension_size

        # preparing state for next extension if needed
        provisional_end = extended_end
    return window_df, current_skip_count, extended_end        


#helper func
# determine window status based on target value and presence of unknowns
def determine_window_status(target_value, window_df):
    running_sum = evaluate_window(window_df)
    if running_sum >= target_value:
        return 1
    unknown_mask = window_df["Value"] == "UNKNOWN"
    if unknown_mask.any():
        return "unresolved"
    return 0
    

    
# window object with default params 
#helper func
def create_window_object(
    window_number,
    window_df,
    result,
    extension=False,
    extension_length=None,
    skip_dates=None,
    partial_window=False
):
    
    return{
                "window_number": window_number,
                "start_date": window_df.iloc[0]["Date"].strftime("%d/%m/%Y"),
                "end_date": window_df.iloc[-1]["Date"].strftime("%d/%m/%Y"), 
                "result": result,
                "extension": extension,
                "extension_length": int(extension_length) if extension_length is not None else None,
                "skip_dates": skip_dates,
                "window_length": len(window_df),
                "partial_window": partial_window


            }

#create windows
def extract_windows(normalise_df, frequency_denominator, target_value):

    # engagement entries mask 
    engagement_mask = ~normalise_df["Value"].isin(["UNKNOWN"])
    
    # if all are unknowns then there are no engagements and we can return an empty list of windows or a specific message indicating no engagements
    if not engagement_mask.any():
        return []
    
    #first engagement index
    # .index returns indices values 
    first_engagement_index = normalise_df[engagement_mask].index[0]

    #starting_point and end of the provisional window
    starting_point = first_engagement_index

    # windows of success and failure and unresolved
    windows = []
    window_number = 1
    
    while True:
        provisional_end = starting_point + frequency_denominator
        if provisional_end > len(normalise_df):
            break 

        # slice the window
        window_df = normalise_df.iloc[starting_point:provisional_end]

   
        # determine the type of window based on the presence of skips
        skip_count = (window_df["Value"] == "SKIP").sum()

        # one kind of window with no skips
        if skip_count == 0:
            result = determine_window_status(target_value, window_df)
            window_object = create_window_object(
                                    window_number,
                                    window_df,
                                     result=result
                                            )
            windows.append(window_object)
            
            # starting point of the next window
            starting_point = provisional_end
            window_number += 1

        #another kind of window with skips
        else:


            # check if rescue is required
            running_sum = evaluate_window(window_df)

            # check whether extension is needed
            if running_sum >= target_value:

                # no rescue is needed
                window_object = create_window_object(
                                        window_number,
                                        window_df,
                                        result=1
                                                )
                windows.append(window_object)
                
                # starting point of the next window
                starting_point = provisional_end
                window_number += 1

        # window extension logic
        #attempt rescue through extension
            else:
                result = skip_triggered_extension(normalise_df, starting_point, provisional_end, skip_count)
                if result is None:
                    break
                else:
                    window_df, current_skip_count, extended_end = result

                # meta data for the extended window
                skip_count = current_skip_count
                skip_mask = window_df["Value"] == "SKIP"
                skip_dates = window_df.loc[skip_mask, "Date"] 

                # here .loc is returning a series
                skip_dates = skip_dates.dt.strftime("%d/%m/%Y").tolist()

                # determine window status
                result = determine_window_status(target_value, window_df)

                
                window_object = create_window_object(
                                            window_number,
                                            window_df,
                                            result=result,
                                            extension=True,
                                            extension_length=skip_count,
                                            skip_dates=skip_dates
                                                    )
                windows.append(window_object)

                # starting point of the next window
                starting_point = extended_end
                window_number += 1
                
                # here the line was removed startpoint >= len(normalise_df) 

     # handle last partial window if it exists
    if starting_point < len(normalise_df):
        window_df = normalise_df.iloc[starting_point:len(normalise_df)]

        # evaluate window
        running_sum = evaluate_window(window_df)
        if running_sum >= target_value:
            window_object = create_window_object(
                                        window_number,
                                        window_df,
                                        result=1,
                                        partial_window=True
                                        )
            windows.append(window_object)
        else:
            window_object = create_window_object(
                                        window_number,
                                        window_df,
                                        result="unresolved",
                                        partial_window=True
                                        )
            windows.append(window_object)



    return windows 

def build_api_response(windows, normalise_df, frequency_denominator, target_value, habit_name, habit_type):

    # first active entry
    active_entry_mask = ~normalise_df["Value"].isin(["SKIP", "UNKNOWN"])
    if not active_entry_mask.any():
        
        first_active_date = None
        first_active_value = None
    else:
        active_entries_df = normalise_df.loc[active_entry_mask, ["Date", "Value"]]
        first_active_date = active_entries_df.iloc[0]["Date"].strftime("%d-%m-%Y")
        first_active_value = active_entries_df.iloc[0]["Value"]

    #latest engagement entry
    engagement_mask = ~normalise_df["Value"].isin(["UNKNOWN"])
    engagement_entries_df = normalise_df.loc[engagement_mask, ["Date", "Value"]]
    if engagement_entries_df.empty:
        latest_engagement_date = None
        latest_engagement_value = None
    else:    
        latest_engagement_date = engagement_entries_df.iloc[-1]["Date"].strftime("%d-%m-%Y")
        latest_engagement_value = engagement_entries_df.iloc[-1]["Value"]

    #latest complete window status
    if not windows:
        latest_complete_window_status = None
    elif windows[-1].get("partial_window", False):
        if len(windows) == 1:
            latest_complete_window_status = None
        else:
            latest_complete_window_status = windows[len(windows) - 2]["result"]
    else:
        latest_complete_window_status = windows[-1]["result"]

    unresolved_window_count = 0  
    success_window_count = 0
    failure_window_count = 0  

    #unresolved window count, success window count, failure window count
    for window in windows:
        if window["result"] == "unresolved":
            unresolved_window_count += 1
        elif window["result"] == 1:
            success_window_count += 1
        elif window["result"] == 0:
            failure_window_count += 1    

    if not windows:
        partial_window = False
    else:    
        partial_window = windows[-1].get("partial_window", False)  
    
    behavior_context = {
        "habit_name": habit_name,
        "habit_type": habit_type,
        "frequency_denominator": frequency_denominator,
        "target_value": target_value,


        #timeline level info
        "first_active_entry": {
        "date": first_active_date,
        "value": first_active_value
                               },
        "latest_engagement_entry": {
        "date": latest_engagement_date,
        "value": latest_engagement_value
                                   },

        #window level info
        "total_windows": len(windows),
        "latest_complete_window_status": latest_complete_window_status,
        "unresolved_window_count": unresolved_window_count,
        "partial_window": partial_window,
        "extended_windows_count": sum(1 for window in windows if window["extension"]),
        "normal_windows_count": sum(1 for window in windows if not window["extension"]),
        "success_window_count": success_window_count,
        "failure_window_count": failure_window_count


    }
    

    return behavior_context, success_window_count, unresolved_window_count

def calculate_numerical_metrics(windows, success_window_count, unresolved_window_count):
    
    #unresolved and skip does not affect metrics
    total_windows = len(windows) - unresolved_window_count
    consistency = (success_window_count / total_windows) * 100 if total_windows > 0 else 0
    
    #longest streak

    temp_streak = 0
    max_streak = 0
    start_date_temp = None
    streak_start_date = None
    streak_end_date = None
    for window in windows:
        if window["result"] == 1:
            if temp_streak == 0:
                start_date_temp = window["start_date"]
            temp_streak += 1
            if temp_streak > max_streak:
                max_streak = temp_streak
                streak_start_date = start_date_temp
                streak_end_date = window["end_date"]
            

        elif window["result"] == 0:
            temp_streak = 0

#current streak
    current_streak = 0
    for window in reversed(windows):
        if window["result"] == 1:
            current_streak += 1
        else:
            break

    return {
        "Consistency" : round(consistency, 2),
        "Longest_Streak" : {"length": int(max_streak),
                            "start_date": streak_start_date if streak_start_date is not None else None,
                            "end_date": streak_end_date if streak_end_date is not None else None
                            }, 
        "Current_Streak" : int(current_streak),
    }        








    









      

    









    





            



       

    

   





        


        







    
















    