# Api should be in main.py, and all the processing logic should be in processing.py to keep the code clean and maintainable.

from fastapi import FastAPI
import utils
import processing



app = FastAPI()


@app.get("/")
def root():
    return {"message": "Hello World"}


# API endpoint

@app.post("/upload")
async def upload_file(habit_name: str = ""):
       
    meta_df, raw_df = utils.fetch_habit_data(habit_name)
        
        # core capability
    result = processing.process_habit(
            meta_df,
            raw_df,
            habit_name
        )
    
    return result
 

    
    

    

        
   
    
    




    
    




                                                                                      
                                                                                       
     
    
    
    
    

    
    
        
    


