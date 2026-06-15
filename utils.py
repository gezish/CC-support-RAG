import re

def split_query(text: str) -> list:
    """
    Splits a user query into individual sentences/questions.
    Handles splitting by question marks, newlines, and periods (avoiding abbreviations).
    """
    if not text or not text.strip():
        return []
    
    # Split by newlines first to preserve paragraph breaks
    paragraphs = [p.strip() for p in text.split('\n') if p.strip()]
    
    sentences = []
    for para in paragraphs:
        # Split on '.', '?', '!' followed by whitespace or end of string,
        # avoiding single uppercase letters (abbreviations/initials) and 2-letter titles (like Dr., Mr.)
        parts = re.split(r'((?<!\b[A-Z])(?<!\b[A-Z][a-z])[\.\?!])(?:\s+|$)', para)
        
        # Reconstruct sentences with their punctuation
        for i in range(0, len(parts) - 1, 2):
            sentence = parts[i].strip()
            punctuation = parts[i+1]
            if sentence:
                sentences.append(sentence + punctuation)
                
        # Handle trailing part if any
        if len(parts) % 2 == 1:
            last_part = parts[-1].strip()
            if last_part:
                if not last_part.endswith('.') and not last_part.endswith('?') and not last_part.endswith('!'):
                    last_part += '.'
                sentences.append(last_part)
                
    return [s for s in sentences if s.strip()]

def extract_metadata(text: str) -> dict:
    """
    Extracts ticketid, accountid, customercontactnumber, and customername using regex patterns.
    """
    metadata = {
        "ticketid": None,
        "accountid": None,
        "customercontactnumber": None,
        "customername": None
    }
    
    if not text:
        return metadata

    # Case-insensitive matching
    text_lower = text.lower()
    
    # 1. Extract Ticket ID
    # Patterns: TK-1234, TKT-1234, TK1234, ticket id 1234, ticket #1234
    ticket_patterns = [
        r'\b(tk-\d+)\b',
        r'\b(tkt-\d+)\b',
        r'\b(tk\d+)\b',
        r'\b(tkt\d+)\b',
        r'ticket\s*(?:id|number|#)?\s*[:\-#]?\s*([a-z0-9\-]+)'
    ]
    for pattern in ticket_patterns:
        match = re.search(pattern, text_lower)
        if match:
            # Clean and get the captured group (non-empty)
            val = next((g for g in match.groups() if g), None)
            if val:
                metadata["ticketid"] = val.upper()
                break
                
    # 2. Extract Account ID
    # Patterns: ACC-1234, ACC1234, account id 1234, account #1234
    account_patterns = [
        r'\b(acc-\d+)\b',
        r'\b(acc\d+)\b',
        r'account\s*(?:id|number|#)?\s*[:\-#]?\s*([a-z0-9\-]+)'
    ]
    for pattern in account_patterns:
        match = re.search(pattern, text_lower)
        if match:
            val = next((g for g in match.groups() if g), None)
            if val:
                metadata["accountid"] = val.upper()
                break

    # 3. Extract Customer Contact Number (Ethiopian or General formats)
    # Patterns: +251..., 09..., or standard digits > 9 characters
    contact_patterns = [
        r'(\+?251\s*9\d{8})\b',
        r'\b(09\d{8})\b',
        r'(?:phone|contact|number|mobile)\s*(?:number|id)?\s*[:\-#]?\s*(\+?[0-9\-]{9,15})'
    ]
    for pattern in contact_patterns:
        match = re.search(pattern, text_lower if "phone" in text_lower or "contact" in text_lower else text)
        if match:
            val = next((g for g in match.groups() if g), None)
            if val:
                # Clean phone number (remove spaces, dashes)
                cleaned_phone = re.sub(r'[\s\-]', '', val)
                metadata["customercontactnumber"] = cleaned_phone
                break

    # 4. Extract Customer Name
    # Patterns: my name is [name], I am [name], this is [name]
    name_patterns = [
        r'my name is\s+([a-z]+(?:\s+[a-z]+){0,2})',
        r'i am\s+([a-z]+(?:\s+[a-z]+){0,2})',
        r'this is\s+([a-z]+(?:\s+[a-z]+){0,2})',
        r'customer name\s*(?:is)?\s*[:\-]?\s*([a-z]+(?:\s+[a-z]+){0,2})'
    ]
    for pattern in name_patterns:
        match = re.search(pattern, text_lower)
        if match:
            val = match.group(1).strip()
            # Title case the name
            if val and len(val) > 2:
                # Find matching portion in original case to preserve spelling
                start_idx = text_lower.find(val)
                if start_idx != -1:
                    orig_val = text[start_idx:start_idx + len(val)].strip()
                    metadata["customername"] = orig_val
                    break
                else:
                    metadata["customername"] = val.title()
                    break

    return metadata
