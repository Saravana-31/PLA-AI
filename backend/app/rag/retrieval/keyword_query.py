import unicodedata

ENGLISH_QUERY_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "also",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "before",
        "been",
        "but",
        "by",
        "can",
        "could",
        "describe",
        "did",
        "do",
        "does",
        "for",
        "from",
        "give",
        "here",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "me",
        "my",
        "not",
        "of",
        "on",
        "or",
        "please",
        "show",
        "that",
        "the",
        "their",
        "these",
        "this",
        "those",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "would",
        "your",
    }
)


def unicode_words(text: str) -> list[str]:
    words: list[str] = []
    current: list[str] = []
    for character in text:
        category = unicodedata.category(character)
        if character == "_" or category[0] in {"L", "M", "N"}:
            current.append(character)
        elif current:
            words.append("".join(current))
            current.clear()
    if current:
        words.append("".join(current))
    return words


def keyword_search_query(query: str) -> str | None:
    tokens = unicode_words(query)
    keywords = [
        token
        for token in tokens
        if token.casefold() not in ENGLISH_QUERY_STOP_WORDS
    ]
    return " ".join(keywords) or None
