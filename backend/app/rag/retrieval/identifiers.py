import re
import unicodedata

_NON_ALNUM_PATTERN = re.compile(r"[^A-Z0-9]+")

DEFAULT_IDENTIFIER_TYPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("roll_number", re.compile(r"\b(?:roll(?:\s*no\.?|\s*number)?|r\.?\s*no\.?)\b", re.IGNORECASE)),
    (
        "registration_number",
        re.compile(r"\b(?:reg(?:istration)?(?:\s*no\.?|\s*number)?|register\s*no\.?)\b", re.IGNORECASE),
    ),
    ("hall_ticket", re.compile(r"\b(?:hall\s*ticket|admit\s*card)\b", re.IGNORECASE)),
    ("hall_number", re.compile(r"\b(?:hall(?:\s*no\.?|\s*number)?|room(?:\s*no\.?|\s*number)?)\b", re.IGNORECASE)),
    ("application_id", re.compile(r"\b(?:application|app(?:lication)?\s*(?:id|no\.?|number))\b", re.IGNORECASE)),
    ("document_id", re.compile(r"\b(?:doc(?:ument)?\s*(?:id|no\.?|number|code)|ref(?:erence)?\s*(?:id|no\.?|code))\b", re.IGNORECASE)),
)


def normalize_identifier(value: str) -> str:
    """Deterministically normalize an identifier while preserving leading zeros."""
    cleaned = unicodedata.normalize("NFKC", value).strip().upper()
    return _NON_ALNUM_PATTERN.sub("", cleaned)


def infer_identifier_type(context: str, value: str) -> str:
    """Infer an identifier type from nearby context and token shape."""
    for identifier_type, pattern in DEFAULT_IDENTIFIER_TYPE_PATTERNS:
        if pattern.search(context):
            return identifier_type
    if value.isdigit():
        return "numeric_reference"
    return "alphanumeric_identifier"
