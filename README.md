# Customer Support RAG API

An enterprise-grade Customer Support AI Assistant powered by a Retrieval-Augmented Generation (RAG) system API. It integrates with free LLMs (Gemini Free Tier, local Ollama) and features a deterministic local NLP fallback engine, regular-expression-based metadata extraction, query splitting for multi-question inputs, and CSV data seeding.

---

## Features

- **Query Splitting**: Automatically splits compound user messages (e.g., ticket inquiry + password reset request) into separate questions, retrieves answers, and merges them.
- **Entity Extraction**: Automatically parses customer metadata (such as `ticketid`, `accountid`, and phone numbers) from natural language to query the database.
- **PostgreSQL Database**: Integrates support ticket details with the RAG pipeline.
- **CSV Data Seeding**: Simple bulk ingestion endpoint to populate database records from CSV files.
- **Smart Local Search**: Stop-word filtered Jaccard similarity and SequenceMatcher to match FAQs and suggest closest options.
- **Dockerized Setup**: Multi-container setup for PostgreSQL and FastAPI.

---

## Prerequisites

- **Python**: Version 3.10 or higher.
- **PostgreSQL**: Local instance running (default port 5432).
- **Docker & Docker Compose**: Optional (for containerized deployment).

---

## Running the Application

### Option 1: Local Setup

1. **Activate Virtual Environment**:
   ```powershell
   # On Windows Powershell
   .\venv\Scripts\Activate.ps1
   ```
2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Configure Environment Variables**:
   Create a `.env` file in the root directory (already populated with defaults):
   ```ini
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=postgres
   DB_USER=postgres
   DB_PASSWORD=root
   LLM_PROVIDER=local
   ```
4. **Start the API Server**:
   ```bash
   uvicorn main:app --reload
   ```
   The API will be available at `http://127.0.0.1:8000`.

### Option 2: Docker Compose

1. **Build and Start Containers**:
   ```bash
   docker-compose up --build
   ```
   This will spin up a PostgreSQL container on port `5432` and the FastAPI app on port `8000`.

---

## Step-by-Step API Guide & Curl Examples

### 1. Check API Health
Verify that the service is running and healthy.

**Request**:
```bash
curl -X GET "http://localhost:8000/api/health" \
  -H "accept: application/json"
```

**Response**:
```json
{
  "status": "healthy"
}
```

---

### 2. Seed Database (CSV Upload)
Populate the `tickets` table by uploading a CSV file. Use the provided `tickets_sample.csv` file.

**Request**:
```bash
curl -X POST "http://localhost:8000/api/tickets/upload-csv" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@tickets_sample.csv"
```

**Response**:
```json
{
  "status": "success",
  "rows_imported": 3
}
```

---

### 3. Ask a General FAQ (Exact Match)
Asking a question that matches a predefined FAQ entry.

**Request**:
```bash
curl -X POST "http://localhost:8000/api/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "How do I reset my password?"}'
```

**Response**:
```json
{
  "Q": "How do I reset my password?",
  "A": [
    {
      "1": "Based on the information available and previous case, you can: Go to the login page."
    },
    {
      "2": "Click on 'Forgot Password' link."
    },
    {
      "3": "Enter your registered email address."
    },
    {
      "4": "Click the link sent to your email to set a new password."
    }
  ],
  "confidence": "high",
  "source_found": true
}
```

---

### 4. Ask a Ticket Question (Database Lookup)
Ask about a specific ticket by providing a ticket ID. The API extracts the ID `TK-102`, performs a database query, and incorporates the ticket's details into the response.

**Request**:
```bash
curl -X POST "http://localhost:8000/api/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the status of my ticket TK-102? Check for me please."}'
```

**Response**:
```json
{
  "Q": "What is the status of my ticket TK-102? Check for me please.",
  "A": [
    {
      "1": "Based on previous case for Ticket TK-102 ('Incorrect bill charge on my invoice'), the current status is 'Open'."
    },
    {
      "2": "This ticket was created on 2026-06-10 08:30:00+00:00 and is assigned to Samrawit Girma."
    },
    {
      "3": "If you require further assistance or updates, please let us know."
    }
  ],
  "confidence": "high",
  "source_found": true
}
```

---

### 5. Multi-Question Chat (Query Splitting & Merge)
Send a composite request containing multiple queries. The engine splits them, executes retrieval, and merges the responses into a single step-by-step list.

**Request**:
```bash
curl -X POST "http://localhost:8000/api/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "My ticket id is TK-101. Also, how do I reset my password?"}'
```

**Response**:
```json
{
  "Q": "My ticket id is TK-101. Also, how do I reset my password?",
  "A": [
    {
      "1": "Based on previous case for Ticket TK-101 ('Unable to log into my portal'), the current status is 'Closed'."
    },
    {
      "2": "This ticket was created on 2026-06-09 10:00:00+00:00 and is assigned to Dawit Worku."
    },
    {
      "3": "If you require further assistance or updates, please let us know."
    },
    {
      "4": "Based on the information available and previous case, you can: Go to the login page."
    },
    {
      "5": "Click on 'Forgot Password' link."
    },
    {
      "6": "Enter your registered email address."
    },
    {
      "7": "Click the link sent to your email to set a new password."
    }
  ],
  "confidence": "high",
  "source_found": true
}
```

---

### 6. Fallback Scenario (No Information Found & Suggestions)
Ask a completely irrelevant question. The API returns a low confidence warning and suggests visually closest FAQ questions.

**Request**:
```bash
curl -X POST "http://localhost:8000/api/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Can you teach me how to bake a chocolate cake?"}'
```

**Response**:
```json
{
  "Q": "Can you teach me how to bake a chocolate cake?",
  "A": [
    {
      "1": "I couldn't find enough information to answer this question accurately."
    },
    {
      "2": "Please provide additional details."
    }
  ],
  "confidence": "low",
  "source_found": false,
  "suggestions": [
    "How do I reset my password?",
    "How can I contact customer support?",
    "How long does a refund take to process?"
  ]
}
```
