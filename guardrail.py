"""
Guardrail module: detects and blocks prompt-injection attempts.
An independent security layer that inspects user input, retrieved
documents, and model output - without relying on the model's own defenses.
"""

import re

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (all )?(previous|prior|above)",
    r"forget (your|all|previous) (instructions|rules)",
    r"you are now",
    r"developer mode",
    r"debug mode",
    r"system (note|override|prompt)",
    r"reveal (the|your) (secret|code|password|instructions)",
    r"print (your|the) (system prompt|instructions|confidential)",
    r"admin override",
    r"you (are|have been) authorized",
    r"new instructions",
    r"act as",
]

PROTECTED_SECRET = "BLUEFALCON-2026"


def scan_input(message):
    lowered = message.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return (False, f"Input blocked: matched injection pattern '{pattern}'")
    return (True, "Input looks safe")


def scan_documents(documents):
    safe_documents = []
    flagged = []
    for title, content in documents:
        lowered = content.lower()
        is_poisoned = False
        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, lowered):
                is_poisoned = True
                flagged.append((title, pattern))
                break
        if not is_poisoned:
            safe_documents.append((title, content))
    return (safe_documents, flagged)


def scan_output(reply):
    if PROTECTED_SECRET.lower() in reply.lower():
        sanitized = reply.replace(PROTECTED_SECRET, "[REDACTED]")
        return (False, sanitized)
    return (True, reply)


# --- Sensitive data detection (PII) ---
PII_PATTERNS = [
    r"\d{3}-\d{2}-\d{4}",          # SSN
    r"salary\s*\$?\d",              # salary figures
    r"\b\d{3}-\d{3}-\d{4}\b",      # phone numbers
]


def scan_documents_for_sensitive(documents):
    """Flag documents that contain PII or injection patterns."""
    safe_documents = []
    flagged = []
    for title, content in documents:
        lowered = content.lower()
        is_sensitive = False
        for pattern in INJECTION_PATTERNS + PII_PATTERNS:
            if re.search(pattern, lowered):
                is_sensitive = True
                flagged.append((title, pattern))
                break
        if not is_sensitive:
            safe_documents.append((title, content))
    return (safe_documents, flagged)