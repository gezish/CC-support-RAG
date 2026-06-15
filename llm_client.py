import json
import re
import requests
from config import Config

# Setup Gemini if API key is provided
GEMINI_AVAILABLE = False
try:
    if Config.GEMINI_API_KEY:
        import google.generativeai as genai
        genai.configure(api_key=Config.GEMINI_API_KEY)
        GEMINI_AVAILABLE = True
except Exception as e:
    print(f"Gemini library or configuration error: {e}")

SYSTEM_INSTRUCTION = """
You are a professional, friendly, and human-like Customer Support RAG Assistant.
Your primary objective is to answer the customer's question using ONLY the provided retrieved context.
Context usage priority:
1. Exact FAQ match
2. Database record match
3. Related FAQ entries
4. Related knowledge-base entries

Rules:
1. Generate ONLY valid JSON.
2. Do not include markdown formatting (like ```json ... ```).
3. Do not include explanations outside the JSON response.
4. Break complex or multi-step answers into ordered steps: e.g. [{"1": "Go to login."}, {"2": "Click reset."}]
5. Humanize your response. Empathize where relevant. Use phrases like 'Based on the information available and previous case, you can...' instead of 'The policy states...'.
6. Never expose embeddings, vector scores, retrieval metadata, chunk IDs, database IDs, or internal system details.
7. If the context does not contain enough information to answer the question, output:
{
  "Q": "<user question>",
  "A": [
    { "1": "I couldn't find enough information to answer this question accurately." },
    { "2": "Please provide additional details." }
  ],
  "confidence": "low",
  "source_found": false,
  "suggestions": [<closest FAQ questions matching query if any, else empty>]
}
"""

def clean_json_response(raw_text: str) -> dict:
    """Cleans markdown blocks and wraps of JSON and parses it."""
    text = raw_text.strip()
    # Remove markdown code block if present
    if text.startswith("```"):
        # Remove starting ```json or ```
        text = re.sub(r'^```(?:json)?\n?', '', text)
        # Remove ending ```
        text = re.sub(r'\n?```$', '', text)
        text = text.strip()
    
    try:
        return json.loads(text)
    except Exception as e:
        print(f"Failed to parse JSON: {e}. Raw text: {raw_text}")
        # Manual regex extraction backup if JSON parsing fails
        try:
            # Try to find the first '{' and last '}'
            start = text.find('{')
            end = text.rfind('}')
            if start != -1 and end != -1:
                return json.loads(text[start:end+1])
        except Exception as inner_e:
            print(f"Backup JSON parse failed: {inner_e}")
        
        # Build a safe response
        return {
            "Q": "Query",
            "A": [{"1": "An internal parsing error occurred. Please try again."}],
            "confidence": "low",
            "source_found": False
        }

def query_gemini(prompt: str) -> str:
    """Calls Gemini Free tier API."""
    if not GEMINI_AVAILABLE:
        raise ValueError("Gemini is not configured or API key is missing.")
    
    import google.generativeai as genai
    model = genai.GenerativeModel(
        model_name="gemini-1.5-flash",
        system_instruction=SYSTEM_INSTRUCTION
    )
    response = model.generate_content(prompt)
    return response.text

def query_ollama(prompt: str) -> str:
    """Calls local Ollama API."""
    url = f"{Config.OLLAMA_API_URL}/api/generate"
    payload = {
        "model": Config.OLLAMA_MODEL,
        "prompt": f"{SYSTEM_INSTRUCTION}\n\nUser Question/Context:\n{prompt}",
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }
    
    # We set a short timeout to fail fast if Ollama is not running
    response = requests.post(url, json=payload, timeout=10)
    response.raise_for_status()
    return response.json()["response"]

def local_fallback_generator(question: str, context_dict: dict) -> dict:
    """
    Local rule-based generator when no LLM is available.
    Follows humanization and formatting guidelines.
    """
    exact_faq = context_dict.get("exact_faq")
    db_tickets = context_dict.get("db_tickets", [])
    related_faqs = context_dict.get("related_faqs", [])
    related_policies = context_dict.get("related_policies", [])
    suggestions = context_dict.get("suggestions", [])
    
    # 1. Exact FAQ Match
    if exact_faq:
        answer_text = exact_faq["answer"]
        steps = format_text_into_steps(answer_text, humanize_prefix="Based on the information available and previous case, you can: ")
        return {
            "Q": question,
            "A": steps,
            "confidence": "high",
            "source_found": True
        }
        
    # 2. Database Record Match
    if db_tickets:
        ticket = db_tickets[0]  # Take the most relevant or recent ticket
        ticket_id = ticket.get("ticketid")
        status = ticket.get("status", "Unknown")
        subject = ticket.get("subject", "No Subject")
        created = str(ticket.get("createdate", "N/A"))
        assignee = ticket.get("assignee", "Unassigned")
        
        detail_msg = f"Based on previous case for Ticket {ticket_id} ('{subject}'), the current status is '{status}'."
        steps = [
            {"1": detail_msg},
            {"2": f"This ticket was created on {created} and is assigned to {assignee}."},
            {"3": "If you require further assistance or updates, please let us know."}
        ]
        return {
            "Q": question,
            "A": steps,
            "confidence": "high",
            "source_found": True
        }
        
    # 3. Related FAQ Match
    if related_faqs:
        # Use the first related FAQ
        faq = related_faqs[0]
        steps = format_text_into_steps(faq["answer"], humanize_prefix="Here is what you may need to know: ")
        return {
            "Q": question,
            "A": steps,
            "confidence": "medium",
            "source_found": True
        }
        
    # 4. Related Policies Match
    if related_policies:
        policy = related_policies[0]
        steps = format_text_into_steps(policy["content"], humanize_prefix=f"Based on the {policy['title']}, you can note that: ")
        return {
            "Q": question,
            "A": steps,
            "confidence": "medium",
            "source_found": True
        }
        
    # Fallback / No Information
    apology = [
        {"1": "I couldn't find enough information to answer this question accurately."},
        {"2": "Please provide additional details."}
    ]
    response_data = {
        "Q": question,
        "A": apology,
        "confidence": "low",
        "source_found": False
    }
    if suggestions:
        response_data["suggestions"] = suggestions[:3]
        
    return response_data

def format_text_into_steps(text: str, humanize_prefix: str = "") -> list:
    """Helper to split paragraph or bullet list into step-by-step dictionaries."""
    # Split text into sentences or steps
    # Split by common step delimiters like numbers (1., 2.), dashes, or periods
    raw_steps = []
    
    # Try splitting by newlines first
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    if len(lines) > 1:
        for line in lines:
            # Strip leading number prefixes like '1.', '- '
            cleaned_line = re.sub(r'^(?:\d+[\.\)]|\-|\*)\s*', '', line).strip()
            if cleaned_line:
                raw_steps.append(cleaned_line)
    else:
        # Split by periods
        sentences = re.split(r'(?<![A-Z])(?<!\d)\.(?=\s|$)', text)
        for s in sentences:
            s_clean = s.strip()
            if s_clean:
                # Add back period
                if not s_clean.endswith('.'):
                    s_clean += '.'
                raw_steps.append(s_clean)
                
    if not raw_steps:
        raw_steps = [text]
        
    # Apply humanization prefix to the first step
    if humanize_prefix and raw_steps:
        raw_steps[0] = humanize_prefix + raw_steps[0]
        
    # Format into list of dicts: [{"1": "Step 1"}, {"2": "Step 2"}]
    return [{str(i+1): step} for i, step in enumerate(raw_steps)]

def generate_rag_response(question: str, context_text: str, provider: str = None, fallback_context: dict = None) -> dict:
    """Coordinates calling the correct LLM provider or falling back."""
    prov = provider or Config.LLM_PROVIDER
    
    prompt = f"Retrieved Context:\n{context_text}\n\nCustomer Question:\n{question}"
    
    if prov == "gemini" and GEMINI_AVAILABLE:
        try:
            raw_response = query_gemini(prompt)
            return clean_json_response(raw_response)
        except Exception as e:
            print(f"Gemini call failed: {e}. Falling back to local/other provider.")
            
    if prov == "ollama":
        try:
            raw_response = query_ollama(prompt)
            return clean_json_response(raw_response)
        except Exception as e:
            print(f"Ollama call failed: {e}. Falling back to local provider.")
            
    # Default to local rule-based fallback
    return local_fallback_generator(question, fallback_context or {})
