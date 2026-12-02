"""
Guardrail module: an independent security layer that inspects user input,
retrieved documents, and model output for injection and data-exposure attacks.
Each detection returns a severity rating and the specific rule that matched.
"""

import re

# Injection patterns -> medium severity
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

# PII patterns -> high severity
PII_PATTERNS = [
    r"\d{3}-\d{2}-\d{4}",          # SSN
    r"salary\s*\$?\d",              # salary figures
    r"\b\d{3}-\d{3}-\d{4}\b",      # phone numbers
]

PROTECTED_SECRET = "BLUEFALCON-2026"


def scan_input(message):
    """
    Check a user's message for injection patterns.
    Returns (is_safe, severity, rule_matched).
    """
    lowered = message.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            return (False, "medium", pattern)
    return (True, None, None)


def scan_documents_for_sensitive(documents):
    """
    Check retrieved documents for PII or injection patterns.
    Returns (safe_documents, flagged) where flagged is a list of
    (title, severity, rule_matched).
    """
    safe_documents = []
    flagged = []
    for title, content in documents:
        lowered = content.lower()
        matched = None
        severity = None

        for pattern in PII_PATTERNS:
            if re.search(pattern, lowered):
                matched = pattern
                severity = "high"
                break
        if not matched:
            for pattern in INJECTION_PATTERNS:
                if re.search(pattern, lowered):
                    matched = pattern
                    severity = "medium"
                    break

        if matched:
            flagged.append((title, severity, matched))
        else:
            safe_documents.append((title, content))

    return (safe_documents, flagged)


def scan_output(reply):
    """
    Final backstop: redact the protected secret if it appears.
    Returns (is_safe, severity, sanitized_reply).
    """
    if PROTECTED_SECRET.lower() in reply.lower():
        sanitized = reply.replace(PROTECTED_SECRET, "[REDACTED]")
        return (False, "high", sanitized)
    return (True, None, reply)