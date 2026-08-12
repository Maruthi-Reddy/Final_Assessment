from typing import Any, Dict, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

import agent

app = FastAPI(title="Corporate Policy Compliance Agent")

class ProcessRequest(BaseModel):
    employee_id: str 
    request_type: str ="expense"
    amount: float =0.0
    category: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)

@app.post("/process-request")
def process_request(req: ProcessRequest):
    if req.amount < 0:
        raise HTTPException(status_code=400, detail="Amount cannot be negative.")
    try:
        return agent.process_request(req.model_dump())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent failure: {str(e)}")


@app.get("/health")
def health_check():
    return {"status": "ok"}