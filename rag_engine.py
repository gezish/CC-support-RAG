import json
from utils import split_query, extract_metadata
from database import query_tickets
from kb_store import search_faqs, search_policies
from llm_client import generate_rag_response

def process_query(user_query: str, provider: str = None) -> dict:
    """
    Main RAG engine pipeline.
    1. Extracts general metadata.
    2. Splits query into sub-questions.
    3. Retrieves context for each sub-question.
    4. Generates responses.
    5. Merges multi-query responses if needed.
    """
    if not user_query or not user_query.strip():
        return {
            "Q": "",
            "A": [{"1": "Please enter a valid question."}],
            "confidence": "low",
            "source_found": False
        }
        
    # Extract overall metadata to pass down or use globally
    global_metadata = extract_metadata(user_query)
    
    # Split query into sub-questions
    sub_questions = split_query(user_query)
    
    # Process each sub-question
    sub_responses = []
    
    for sq in sub_questions:
        # Extract sub-question specific metadata
        sq_metadata = extract_metadata(sq)
        
        # Merge metadata (sub-question specific overrides global)
        active_metadata = {k: sq_metadata[k] or global_metadata[k] for k in global_metadata}
        
        # 1. Retrieve FAQ Matches
        faq_results = search_faqs(sq)
        exact_faq = faq_results["exact_match"]
        related_faqs = faq_results["related_matches"]
        suggestions = faq_results["suggestions"]
        
        # 2. Retrieve Database Tickets if metadata is extracted
        db_tickets = []
        # Filter active metadata to ignore keys that are None
        db_filters = {k: v for k, v in active_metadata.items() if v is not None}
        if db_filters:
            db_tickets = query_tickets(db_filters)
            
        # 3. Retrieve Related Policies/KB
        related_policies = search_policies(sq)
        
        # Build prompt context text for LLM
        context_parts = []
        if exact_faq:
            context_parts.append(f"FAQ Exact Match:\nQuestion: {exact_faq['question']}\nAnswer: {exact_faq['answer']}")
        if db_tickets:
            # Only include the first few tickets to keep context clean
            context_parts.append("Database Support Ticket Records:\n" + json.dumps(db_tickets[:3], indent=2, default=str))
        if related_faqs:
            faq_text = "\n".join([f"- Q: {f['question']}\n  A: {f['answer']}" for f in related_faqs[:3]])
            context_parts.append(f"Related FAQs:\n{faq_text}")
        if related_policies:
            policy_text = "\n".join([f"- Title: {p['title']}\n  Content: {p['content']}" for p in related_policies[:2]])
            context_parts.append(f"Related Policies & Product Info:\n{policy_text}")
            
        context_text = "\n\n".join(context_parts) if context_parts else "No relevant context found."
        
        # Check if we found any sources at all
        source_found = bool(exact_faq or db_tickets or related_faqs or related_policies)
        
        # Setup fallback context dictionary for local generator
        fallback_context = {
            "exact_faq": exact_faq,
            "db_tickets": db_tickets,
            "related_faqs": related_faqs,
            "related_policies": related_policies,
            "suggestions": suggestions
        }
        
        # Generate response for this sub-question
        response = generate_rag_response(
            question=sq,
            context_text=context_text,
            provider=provider,
            fallback_context=fallback_context
        )
        
        sub_responses.append(response)
        
    # Merge sub-responses
    return merge_responses(user_query, sub_responses)

def merge_responses(original_query: str, responses: list) -> dict:
    """
    Merges multiple sub-responses into a single standard JSON response.
    """
    if not responses:
        return {
            "Q": original_query,
            "A": [{"1": "I couldn't find enough information to answer this question accurately."}],
            "confidence": "low",
            "source_found": False
        }
        
    if len(responses) == 1:
        # Single response - just update the Q to be the original user query
        resp = responses[0]
        resp["Q"] = original_query
        return resp
        
    # Multiple responses
    merged_steps = []
    confidence_levels = ["low", "medium", "high"]
    max_conf_idx = 0
    source_found_any = False
    all_suggestions = []
    
    step_num = 1
    for resp in responses:
        # Accumulate source found
        if resp.get("source_found", False):
            source_found_any = True
            
        # Accumulate max confidence
        conf = resp.get("confidence", "low").lower()
        if conf in confidence_levels:
            idx = confidence_levels.index(conf)
            if idx > max_conf_idx:
                max_conf_idx = idx
                
        # Accumulate suggestions
        if "suggestions" in resp:
            all_suggestions.extend(resp["suggestions"])
            
        # Append steps with renumbered keys
        steps = resp.get("A", [])
        for step_dict in steps:
            for val in step_dict.values():
                merged_steps.append({str(step_num): val})
                step_num += 1
                
    # If no answers were generated
    if not merged_steps:
        merged_steps = [{"1": "I couldn't find enough information to answer this question accurately."}]
        
    result = {
        "Q": original_query,
        "A": merged_steps,
        "confidence": confidence_levels[max_conf_idx],
        "source_found": source_found_any
    }
    
    # Include suggestions if source was not found anywhere
    if not source_found_any and all_suggestions:
        # De-duplicate suggestions
        seen = set()
        dedup_suggestions = []
        for s in all_suggestions:
            if s not in seen:
                seen.add(s)
                dedup_suggestions.append(s)
        result["suggestions"] = dedup_suggestions[:3]
        
    return result
