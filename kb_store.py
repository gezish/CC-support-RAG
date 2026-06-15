import os
import json
import difflib
from pathlib import Path

# Paths
DATA_DIR = Path("data")
FAQ_PATH = DATA_DIR / "faqs.json"
KB_DIR = DATA_DIR / "kb"
POLICIES_PATH = KB_DIR / "policies.json"

DEFAULT_FAQS = [
    {
        "question": "How do I reset my password?",
        "answer": "Go to the login page. Click 'Forgot Password'. Enter your registered email address. Follow the reset link sent to your inbox."
    },
    {
        "question": "What is the return policy?",
        "answer": "Items can be returned within 30 days of purchase. Items must be in original condition with receipts. Refunds will be issued to the original payment method."
    },
    {
        "question": "How can I contact customer support?",
        "answer": "You can reach us via email at support@company.com. You can call our hotline at 1-800-555-0199. We are available 24/7."
    },
    {
        "question": "What is your refund processing time?",
        "answer": "Once we receive your returned item, we process it within 3-5 business days. The refund may take an additional 2-10 business days to appear on your bank statement depending on your financial institution."
    }
]

DEFAULT_POLICIES = [
    {
        "title": "Account Security Policy",
        "content": "Users must enable two-factor authentication (2FA) to access enterprise features. Passwords must be updated every 90 days. Accounts with 5 failed login attempts will be temporarily locked for 15 minutes."
    },
    {
        "title": "Service Level Agreement (SLA)",
        "content": "Priority 1 (Critical) tickets must be resolved within 4 hours. Priority 2 (High) tickets must be resolved within 24 hours. Priority 3 (Medium) tickets must be resolved within 3 business days. Priority 4 (Low) tickets must be resolved within 5 business days."
    }
]

def init_kb_files():
    """Initializes default files if they do not exist."""
    DATA_DIR.mkdir(exist_ok=True)
    KB_DIR.mkdir(exist_ok=True)
    
    if not FAQ_PATH.exists():
        with open(FAQ_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_FAQS, f, indent=4)
        print(f"Created default FAQ file at {FAQ_PATH}")
        
    if not POLICIES_PATH.exists():
        with open(POLICIES_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_POLICIES, f, indent=4)
        print(f"Created default Policies file at {POLICIES_PATH}")

def load_faqs() -> list:
    init_kb_files()
    try:
        with open(FAQ_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading FAQs: {e}")
        return []

def load_policies() -> list:
    init_kb_files()
    try:
        with open(POLICIES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"Error loading policies: {e}")
        return []

def get_string_similarity(a: str, b: str) -> float:
    """Returns sequence matcher similarity ratio between two strings (lowered)."""
    return difflib.SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()

STOP_WORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "aren't", "as", "at",
    "be", "because", "been", "before", "being", "below", "between", "both", "but", "by", "can", "can't", "cannot",
    "could", "couldn't", "did", "didn't", "do", "does", "doesn't", "doing", "don't", "down", "during", "each", "few",
    "for", "from", "further", "had", "hadn't", "has", "hasn't", "have", "haven't", "having", "he", "he'd", "he'll",
    "he's", "her", "here", "here's", "hers", "herself", "him", "himself", "his", "how", "how's", "i", "i'd", "i'll",
    "i'm", "i've", "if", "in", "into", "is", "isn't", "it", "it's", "its", "itself", "let's", "me", "more", "most",
    "mustn't", "my", "myself", "no", "nor", "not", "of", "off", "on", "once", "only", "or", "other", "ought", "our",
    "ours", "ourselves", "out", "over", "own", "same", "shan't", "she", "she'd", "she'll", "she's", "should",
    "shouldn't", "so", "some", "such", "than", "that", "that's", "the", "their", "theirs", "them", "themselves",
    "then", "there", "there's", "these", "they", "they'd", "they'll", "they're", "they've", "this", "those",
    "through", "to", "too", "under", "until", "up", "very", "was", "wasn't", "we", "we'd", "we'll", "we're",
    "we've", "were", "weren't", "what", "what's", "when", "when's", "where", "where's", "which", "while", "who",
    "who's", "whom", "why", "why's", "with", "won't", "would", "wouldn't", "you", "you'd", "you'll", "you're",
    "you've", "your", "yours", "yourself", "yourselves"
}

def get_token_similarity(a: str, b: str) -> float:
    """Returns token overlap Jaccard ratio excluding stop words."""
    tokens_a = {t for t in re_tokenize(a.lower()) if t not in STOP_WORDS}
    tokens_b = {t for t in re_tokenize(b.lower()) if t not in STOP_WORDS}
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a.intersection(tokens_b)
    union = tokens_a.union(tokens_b)
    return len(intersection) / len(union)

def re_tokenize(text: str) -> list:
    return re.findall(r'\b\w+\b', text)

import re

def search_faqs(question: str) -> dict:
    """
    Searches FAQs for matches.
    Returns:
        {
            "exact_match": dict or None,
            "related_matches": list of dicts,
            "suggestions": list of strings (closest questions)
        }
    """
    faqs = load_faqs()
    exact_match = None
    related = []
    
    # Store scores
    scores = []
    for faq in faqs:
        sim_ratio = get_string_similarity(question, faq["question"])
        tok_ratio = get_token_similarity(question, faq["question"])
        scores.append((faq, sim_ratio, tok_ratio))
        
    # Sort by token similarity descending, then sequence similarity descending
    scores.sort(key=lambda x: (x[2], x[1]), reverse=True)
    
    # Check exact match
    best_item = scores[0] if scores else None
    if best_item:
        best_faq, best_sim, best_tok = best_item
        if best_sim >= 0.85 or best_tok >= 0.65:
            exact_match = best_faq
            # Rest can be related if above threshold
            for faq, sim, tok in scores[1:]:
                if tok >= 0.15:
                    related.append(faq)
        else:
            # No exact match, gather related
            for faq, sim, tok in scores:
                if tok >= 0.15:
                    related.append(faq)
                    
    # Prepare suggestions (top 3 closest questions visually by character sequence similarity)
    scores_for_sug = sorted(scores, key=lambda x: x[1], reverse=True)
    suggestions = [item[0]["question"] for item in scores_for_sug[:3]]
    
    return {
        "exact_match": exact_match,
        "related_matches": related,
        "suggestions": suggestions
    }

def search_policies(query: str) -> list:
    """
    Searches policy/KB content for keywords.
    Returns matching policies list.
    """
    policies = load_policies()
    matches = []
    
    tokens_query = set(re_tokenize(query.lower()))
    if not tokens_query:
        return []
        
    for p in policies:
        # Check for title or content overlaps
        tokens_title = set(re_tokenize(p["title"].lower()))
        tokens_content = set(re_tokenize(p["content"].lower()))
        
        # Calculate overlap
        title_overlap = len(tokens_query.intersection(tokens_title))
        content_overlap = len(tokens_query.intersection(tokens_content))
        
        if title_overlap > 0 or content_overlap > 1:
            matches.append({
                "policy": p,
                "score": title_overlap * 2.0 + content_overlap
            })
            
    # Sort by score descending
    matches.sort(key=lambda x: x["score"], reverse=True)
    return [m["policy"] for m in matches]
