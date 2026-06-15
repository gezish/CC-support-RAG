import os
import json
from fastapi.testclient import TestClient

# Make sure we use the local config for testing
os.environ["DB_HOST"] = "localhost"
os.environ["DB_PORT"] = "5432"
os.environ["DB_NAME"] = "postgres"
os.environ["DB_USER"] = "postgres"
os.environ["DB_PASSWORD"] = "root"
os.environ["LLM_PROVIDER"] = "local"

from main import app
from database import init_db
from kb_store import load_faqs

client = TestClient(app)

def setup_module(module):
    # Initialize the database and files before running tests
    init_db()

def test_health():
    print("\nRunning Test: Health Check...")
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}
    print(" -> Health Check Passed!")

def test_upload_csv():
    print("\nRunning Test: Upload CSV...")
    # Read sample CSV
    csv_path = "tickets_sample.csv"
    assert os.path.exists(csv_path), "tickets_sample.csv must exist in active directory"
    
    with open(csv_path, "rb") as f:
        response = client.post(
            "/api/tickets/upload-csv",
            files={"file": (csv_path, f, "text/csv")}
        )
    
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["rows_imported"] >= 3
    print(f" -> CSV Upload Passed! Imported {data['rows_imported']} rows.")

def test_exact_faq_match():
    print("\nRunning Test: Exact FAQ Match...")
    response = client.post(
        "/api/ask",
        json={"question": "How do I reset my password?"}
    )
    assert response.status_code == 200
    data = response.json()
    
    # Assert schema
    assert "Q" in data
    assert "A" in data
    assert "confidence" in data
    assert "source_found" in data
    
    assert data["Q"] == "How do I reset my password?"
    assert data["source_found"] is True
    assert data["confidence"] == "high"
    assert len(data["A"]) > 0
    # First step should be formatted as a step dict: {"1": "..."}
    assert "1" in data["A"][0]
    assert "login" in data["A"][0]["1"].lower()
    print(" -> Exact FAQ Match Passed!")
    print("    Response:", json.dumps(data, indent=2))

def test_database_ticket_match():
    print("\nRunning Test: Database Ticket Lookup from Chat Question...")
    response = client.post(
        "/api/ask",
        json={"question": "What is the status of my ticket TK-102? Check for me please."}
    )
    assert response.status_code == 200
    data = response.json()
    
    assert data["source_found"] is True
    assert data["confidence"] == "high"
    # Verify ticket info is in the response steps
    combined_answers = " ".join([list(step.values())[0] for step in data["A"]])
    assert "TK-102" in combined_answers
    assert "Open" in combined_answers
    print(" -> Database Ticket Match Passed!")
    print("    Response:", json.dumps(data, indent=2))

def test_query_splitting_multi_response():
    print("\nRunning Test: Query Splitting and Multi-Response...")
    # Compound question: ticket lookup AND password reset
    question = "My ticket id is TK-101. Also, how do I reset my password?"
    response = client.post(
        "/api/ask",
        json={"question": question}
    )
    assert response.status_code == 200
    data = response.json()
    
    assert data["Q"] == question
    assert data["source_found"] is True
    assert data["confidence"] == "high"
    
    # We should have steps combining both ticket info and reset info
    assert len(data["A"]) >= 3
    combined_answers = " ".join([list(step.values())[0] for step in data["A"]])
    
    # Should contain ticket information
    assert "TK-101" in combined_answers
    assert "Closed" in combined_answers
    
    # Should contain password reset instructions
    assert "login" in combined_answers.lower() or "password" in combined_answers.lower()
    
    # Verify numbering is continuous (1, 2, 3, 4...)
    for idx, step in enumerate(data["A"]):
        step_key = str(idx + 1)
        assert step_key in step, f"Step key {step_key} missing in index {idx}"
        
    print(" -> Query Splitting & Multi-Response Passed!")
    print("    Response:", json.dumps(data, indent=2))

def test_no_information_found_suggestions():
    print("\nRunning Test: No Information Found & Suggestions...")
    question = "Can you teach me how to bake a chocolate cake?"
    response = client.post(
        "/api/ask",
        json={"question": question}
    )
    assert response.status_code == 200
    data = response.json()
    
    assert data["source_found"] is False
    assert data["confidence"] == "low"
    assert "suggestions" in data
    assert len(data["suggestions"]) > 0
    # Suggestions should be valid FAQ questions
    faqs = load_faqs()
    faq_questions = [f["question"] for f in faqs]
    for sug in data["suggestions"]:
        assert sug in faq_questions
        
    print(" -> No Information & Suggestions Passed!")
    print("    Response:", json.dumps(data, indent=2))

if __name__ == "__main__":
    import pytest
    import sys
    sys.exit(pytest.main(["-v", __file__]))
