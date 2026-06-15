import io
import csv
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional

from database import init_db, upsert_ticket
from kb_store import init_kb_files
from rag_engine import process_query

app = FastAPI(title="Customer Support RAG API")

class AskRequest(BaseModel):
    question: Optional[str] = None
    q: Optional[str] = None
    provider: Optional[str] = None # Allow query-level LLM provider selection

@app.on_event("startup")
async def startup_event():
    # Setup database and local files on startup
    init_db()
    init_kb_files()

@app.get("/api/health")
async def health_check():
    return {"status": "healthy"}

@app.post("/api/ask")
async def ask_question(request: AskRequest):
    # Retrieve question from either 'question' or 'q'
    query = request.question or request.q
    if not query:
        raise HTTPException(status_code=400, detail="Question is required. Use 'question' or 'q' field.")
    
    try:
        response_data = process_query(query, provider=request.provider)
        return JSONResponse(content=response_data)
    except Exception as e:
        print(f"Error in ask_question endpoint: {e}")
        # Return fallback error formatted as required JSON schema
        return JSONResponse(
            status_code=500,
            content={
                "Q": query,
                "A": [{"1": f"An internal system error occurred: {str(e)}"}],
                "confidence": "low",
                "source_found": False
            }
        )

@app.post("/api/tickets/upload-csv")
async def upload_tickets_csv(file: UploadFile = File(...)):
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are allowed.")
        
    try:
        contents = await file.read()
        # Decode and handle CSV parsing
        decoded = contents.decode('utf-8')
        csv_file = io.StringIO(decoded)
        reader = csv.DictReader(csv_file)
        
        # Valid ticket table columns (all lowercase to match case-insensitively)
        valid_cols = {
            "ticketid", "masterticket", "generatedtime", "createdate", "updateddate", "createuser",
            "subject", "status", "priority", "casecategory", "casetype", "producttype",
            "issuestartdate", "issueenddate", "maxprocessingtime", "percentage", "sladescription",
            "escalationmailsent", "assigneeteam", "assignee", "customername", "customercontactnumber",
            "accountid", "profileid", "serviceid", "region", "subcity", "zone", "woreda", "kebele",
            "poboxnumber", "cdrname", "operation", "resultcode", "result_desc"
        }
        
        row_count = 0
        for row in reader:
            # Clean headers (strip spaces and lowercase)
            cleaned_row = {}
            for k, v in row.items():
                if k is None:
                    continue
                header = k.strip().lower()
                if header in valid_cols:
                    val = v.strip() if v else None
                    # Convert empty strings to None
                    if val == "":
                        val = None
                    cleaned_row[header] = val
            
            # Ensure ticketid is present
            if not cleaned_row.get("ticketid"):
                continue
                
            # Type conversions
            # 1. maxprocessingtime to int
            if cleaned_row.get("maxprocessingtime") is not None:
                try:
                    cleaned_row["maxprocessingtime"] = int(cleaned_row["maxprocessingtime"])
                except ValueError:
                    cleaned_row["maxprocessingtime"] = None
                    
            # 2. percentage to float
            if cleaned_row.get("percentage") is not None:
                try:
                    cleaned_row["percentage"] = float(cleaned_row["percentage"])
                except ValueError:
                    cleaned_row["percentage"] = None
                    
            # 3. escalationmailsent to bool
            if cleaned_row.get("escalationmailsent") is not None:
                val_lower = str(cleaned_row["escalationmailsent"]).lower()
                cleaned_row["escalationmailsent"] = val_lower in ("true", "1", "t", "y", "yes")
            else:
                cleaned_row["escalationmailsent"] = False
                
            # Perform upsert
            upsert_ticket(cleaned_row)
            row_count += 1
            
        return {"status": "success", "rows_imported": row_count}
        
    except Exception as e:
        print(f"Error importing CSV: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process CSV file: {str(e)}")
