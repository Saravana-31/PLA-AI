import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.rag.retrieval.identifiers import infer_identifier_type, normalize_identifier
from app.rag.retrieval.keyword_query import keyword_search_query, unicode_words

QueryIntent = Literal[
    "exact_identifier",
    "hall_roster",
    "metadata",
    "keyword",
    "semantic",
    "conversational_followup",
]

RetrievalModeName = Literal[
    "exact_identifier",
    "hall_roster",
    "metadata",
    "semantic_only",
    "keyword_only",
    "hybrid",
    "hybrid_with_reranking",
]

_LONG_NUMERIC_RE = re.compile(r"(?<![A-Za-z0-9])\d{4,24}(?![A-Za-z0-9])")
_ALPHANUM_ID_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:[A-Za-z]{1,8}[-_/]?\d{2,16}(?:[-_/]?[A-Za-z0-9]{1,8})*|\d{2,12}[-_/]?[A-Za-z]{1,6}(?:[-_/]?[A-Za-z0-9]{1,8})*)(?![A-Za-z0-9])"
)
_QUOTED_PHRASE_RE = re.compile(r'"([^"]{2,160})"|\'([^\']{2,160})\'')
_ID_CONTEXT_CUE_RE = re.compile(
    r"\b(?:roll|reg(?:istration)?|register|hall|ticket|application|app|doc(?:ument)?|ref(?:erence)?|id|number|no|code|seat|uid|enrol(?:lment)?)\b",
    re.IGNORECASE,
)
_YEAR_RANGE_RE = re.compile(r"^(?:19|20)\d{2}$")
_COMMON_NON_ID_TOKENS = frozenset({"utf8", "e5", "m3", "v2", "v1", "15mb", "16gb", "384d"})

_HALL_ROSTER_CUE_RE = re.compile(
    r"\b(?:roll|reg(?:ister|istration)?|students?|candidates?|roster|seating|identifiers?|numbers?|nos?\.?|who|assigned)\b",
    re.IGNORECASE,
)
_HALL_CODE_EXTRACT_RE = re.compile(
    r"\b(?:hall(?:\s*(?:no\.?|number))?\s*(?::|is|for|of)?\s*)([A-Za-z]{2,5}[\s\-]?\d{2,4}(?:\s+[A-Za-z]{1,2})?)\b"
    r"|\b(?:in|for|of|under|to)\s+([A-Za-z]{2,5}[\s\-]?\d{2,4}(?:\s+[A-Za-z]{1,2})?)\b"
    r"|\b([A-Za-z]{2,5}[\s\-]?\d{2,4}(?:\s+[A-Za-z]{1,2})?)\s+(?:roster|hall|seating|roll\s*(?:nos?\.?|numbers?))\b",
    re.IGNORECASE,
)
_HALL_TRAILING_STOPWORDS = frozenset(
    {
        "AND",
        "OR",
        "THE",
        "FOR",
        "WITH",
        "ALSO",
        "DATE",
        "EXAM",
        "ON",
        "IN",
        "OF",
        "TO",
        "ALL",
        "IS",
        "ARE",
        "WHO",
        "WHAT",
        "BY",
        "AT",
        "AS",
        "FROM",
    }
)

_TARGET_ATTR_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hall number", re.compile(r"\b(?:which|what|find|get|show)?\s*hall(?:\s*(?:no\.?|number))?\b", re.IGNORECASE)),
    ("room number", re.compile(r"\broom(?:\s*(?:no\.?|number))?\b", re.IGNORECASE)),
    ("seat number", re.compile(r"\bseat(?:\s*(?:no\.?|number))?\b", re.IGNORECASE)),
    ("name", re.compile(r"\b(?:student\s+name|candidate\s+name|whose|name)\b", re.IGNORECASE)),
    ("date", re.compile(r"\b(?:date|when|schedule|time)\b", re.IGNORECASE)),
    ("status", re.compile(r"\bstatus\b", re.IGNORECASE)),
)

_INVENTORY_TRIGGER_RE = re.compile(
    r"(?:"
    r"\b(?:list|show|display|count|get|what|which)\b.{0,45}\b(?:uploaded\s+)?(?:documents?|files?|pdfs?|txts?)\b"
    r"|\bhow\s+many\b.{0,45}\b(?:uploaded\s+)?(?:documents?|files?|pdfs?|txts?)\b"
    r"|\b(?:documents?|files?|pdfs?|txts?)\s+do\s+i\s+have\b"
    r"|\ball\s+(?:my\s+)?(?:uploaded\s+)?(?:documents?|files?|pdfs?|txts?)\b"
    r")",
    re.IGNORECASE,
)
_COUNT_RE = re.compile(r"\b(?:how\s+many|count|total\s+number\s+of)\b", re.IGNORECASE)
_PDF_FILTER_RE = re.compile(r"\bpdfs?\b", re.IGNORECASE)
_TXT_FILTER_RE = re.compile(r"\b(?:txts?|text\s+files?)\b", re.IGNORECASE)
_RELATED_TOPIC_RE = re.compile(
    r"\b(?:related\s+to|about|for|tagged|matching|named|called)\s+([A-Za-z0-9_\-\u0B80-\u0BFF ]{2,60})",
    re.IGNORECASE,
)
_LANGUAGE_FILTER_MAP = {
    "tamil": "ta",
    "தமிழ்": "ta",
    "english": "en",
    "kannada": "kn",
    "ಕನ್ನಡ": "kn",
}

_KEYWORD_EXPLICIT_RE = re.compile(
    r"(?:"
    r"\b(?:find|show|list|search)\s+(?:every|all)\s+(?:occurrences?|mentions?|instances?)\s+of\b"
    r"|\b(?:occurrences?|mentions?)\s+of\b"
    r"|\bsearch\s+for\b"
    r"|\bwhere\s+is\b.{1,60}\bmentioned\b"
    r"|\bexact\s+(?:term|phrase|match|keyword)\b"
    r")",
    re.IGNORECASE,
)
_CONCEPTUAL_CUE_RE = re.compile(
    r"\b(?:explain|summarize|summary|summarise|limitations?|overview|compare|why|how\s+does|how\s+did|tell\s+me\s+about|describe|experience|insights?|takeaways?)\b",
    re.IGNORECASE,
)
_FOLLOWUP_CUE_RE = re.compile(
    r"(?:"
    r"\b(?:it|its|they|them|their|that|those|these|there|above|previous|former|latter)\b"
    r"|\b(?:what|how)\s+about\b"
    r"|\b(?:first|second|third|next|last)\s+(?:one|point|limitation|section|item|part)\b"
    r"|\btell\s+me\s+more\b"
    r"|\belaborate\b"
    r"|(?<![A-Za-z0-9\u0B80-\u0BFF])(?:அது|அதன்|அதில்|அவை|முந்தைய|மேலும்)(?![A-Za-z0-9\u0B80-\u0BFF])"
    r")",
    re.IGNORECASE,
)


class ExtractedQueryIdentifier(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw_value: str
    normalized_value: str
    identifier_type: str


class MetadataQuerySpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: Literal["list", "count"] = "list"
    mime_type: Literal["application/pdf", "text/plain"] | None = None
    language: str | None = None
    topic_terms: list[str] = Field(default_factory=list)
    filename_query: str | None = None


class QueryAnalysis(BaseModel):
    model_config = ConfigDict(frozen=True)

    original_query: str
    resolved_query: str
    intent: QueryIntent
    recommended_mode: RetrievalModeName
    extracted_identifiers: list[ExtractedQueryIdentifier] = Field(default_factory=list)
    hall_number: str | None = None
    normalized_hall_number: str | None = None
    target_attribute: str | None = None
    keywords: list[str] = Field(default_factory=list)
    quoted_phrases: list[str] = Field(default_factory=list)
    metadata_query: MetadataQuerySpec | None = None
    depends_on_history: bool = False
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)


class QueryUnderstandingService:
    """Deterministic query analyzer and retrieval strategy router."""

    def analyze(
        self,
        query: str,
        *,
        history: list[dict[str, str]] | None = None,
        configured_mode: Literal[
            "semantic_only", "hybrid", "hybrid_with_reranking"
        ] = "hybrid",
    ) -> QueryAnalysis:
        normalized_query = unicodedata.normalize("NFC", query).strip()
        if not normalized_query:
            raise ValueError("A non-empty query is required.")

        quoted_phrases = self._extract_quoted_phrases(normalized_query)
        hall_number = self._extract_hall_roster_target(normalized_query)
        if hall_number is not None:
            return QueryAnalysis(
                original_query=query,
                resolved_query=normalized_query,
                intent="hall_roster",
                recommended_mode="hall_roster",
                hall_number=hall_number,
                normalized_hall_number=normalize_identifier(hall_number),
                keywords=unicode_words(keyword_search_query(normalized_query) or ""),
                quoted_phrases=quoted_phrases,
                depends_on_history=False,
                confidence=0.95,
                reasons=["Detected hall-wise roster / roll-number listing request."],
            )

        identifiers = self._extract_identifiers(normalized_query)
        target_attribute = self._extract_target_attribute(normalized_query)
        keyword_string = keyword_search_query(normalized_query)
        keywords = unicode_words(keyword_string) if keyword_string else []

        if identifiers:
            return QueryAnalysis(
                original_query=query,
                resolved_query=normalized_query,
                intent="exact_identifier",
                recommended_mode="exact_identifier",
                extracted_identifiers=identifiers,
                target_attribute=target_attribute,
                keywords=keywords,
                quoted_phrases=quoted_phrases,
                depends_on_history=False,
                confidence=0.95,
                reasons=["Detected exact numeric or alphanumeric identifier."],
            )

        metadata_spec = self._extract_metadata_query(normalized_query)
        if metadata_spec is not None:
            return QueryAnalysis(
                original_query=query,
                resolved_query=normalized_query,
                intent="metadata",
                recommended_mode="metadata",
                extracted_identifiers=[],
                target_attribute=None,
                keywords=keywords,
                quoted_phrases=quoted_phrases,
                metadata_query=metadata_spec,
                depends_on_history=False,
                confidence=0.9,
                reasons=["Detected document inventory or metadata request."],
            )

        has_history = bool(history)
        depends_on_history = has_history and bool(_FOLLOWUP_CUE_RE.search(normalized_query))
        if depends_on_history:
            resolved_followup = self._resolve_followup_query(normalized_query, history or [])
            return QueryAnalysis(
                original_query=query,
                resolved_query=resolved_followup,
                intent="conversational_followup",
                recommended_mode=configured_mode,
                extracted_identifiers=[],
                target_attribute=target_attribute,
                keywords=keywords,
                quoted_phrases=quoted_phrases,
                depends_on_history=True,
                confidence=0.85,
                reasons=["Detected context-dependent follow-up reference."],
            )

        if self._is_keyword_query(normalized_query, quoted_phrases, keywords):
            return QueryAnalysis(
                original_query=query,
                resolved_query=normalized_query,
                intent="keyword",
                recommended_mode="keyword_only",
                extracted_identifiers=[],
                target_attribute=target_attribute,
                keywords=keywords,
                quoted_phrases=quoted_phrases,
                depends_on_history=False,
                confidence=0.85,
                reasons=["Detected explicit exact term, phrase, or named lookup query."],
            )

        return QueryAnalysis(
            original_query=query,
            resolved_query=normalized_query,
            intent="semantic",
            recommended_mode=configured_mode,
            extracted_identifiers=[],
            target_attribute=target_attribute,
            keywords=keywords,
            quoted_phrases=quoted_phrases,
            depends_on_history=False,
            confidence=0.8,
            reasons=["Classified as conceptual or open-ended question."],
        )

    @staticmethod
    def _resolve_followup_query(
        query: str,
        history: list[dict[str, str]],
    ) -> str:
        for message in reversed(history):
            if message.get("role") != "user":
                continue
            prior = " ".join(str(message.get("content") or "").split())
            if not prior:
                continue
            prior_terms = keyword_search_query(prior)
            if prior_terms:
                return f"{prior_terms} {query}".strip()
            return f"{prior[:120]} {query}".strip()
        return query

    @staticmethod
    def _extract_hall_roster_target(query: str) -> str | None:
        if not _HALL_ROSTER_CUE_RE.search(query):
            return None
        match = _HALL_CODE_EXTRACT_RE.search(query)
        if not match:
            return None
        candidate = (match.group(1) or match.group(2) or match.group(3) or "").strip(" ?.,!\"'")
        if not candidate:
            return None
        tokens = candidate.upper().split()
        # Strip trailing natural-language conjunctions/prepositions/nouns (e.g. "AND", "OR", "TO", "IN").
        while len(tokens) > 2 and tokens[-1] in _HALL_TRAILING_STOPWORDS:
            tokens.pop()
        if len(tokens) == 2 and tokens[-1] in _HALL_TRAILING_STOPWORDS:
            tokens.pop()
        cleaned = " ".join(tokens)
        # Ensure it's a hall code (letters + digits) and not a pure numeric roll number.
        if not (any(ch.isalpha() for ch in cleaned) and any(ch.isdigit() for ch in cleaned)):
            return None
        return cleaned

    @staticmethod
    def _extract_quoted_phrases(query: str) -> list[str]:
        phrases: list[str] = []
        for double_match, single_match in _QUOTED_PHRASE_RE.findall(query):
            phrase = (double_match or single_match).strip()
            if phrase and phrase not in phrases:
                phrases.append(phrase)
        return phrases

    @staticmethod
    def _extract_identifiers(query: str) -> list[ExtractedQueryIdentifier]:
        has_id_cue = bool(_ID_CONTEXT_CUE_RE.search(query))
        candidates: list[ExtractedQueryIdentifier] = []
        seen_normalized: set[str] = set()

        for match in _ALPHANUM_ID_RE.finditer(query):
            raw = match.group(0).strip()
            lowered = raw.casefold()
            if lowered in _COMMON_NON_ID_TOKENS:
                continue
            if not (any(ch.isalpha() for ch in raw) and sum(ch.isdigit() for ch in raw) >= 2):
                continue
            normalized = normalize_identifier(raw)
            if len(normalized) < 4 or normalized in seen_normalized:
                continue
            seen_normalized.add(normalized)
            window = query[max(0, match.start() - 32) : min(len(query), match.end() + 32)]
            candidates.append(
                ExtractedQueryIdentifier(
                    raw_value=raw,
                    normalized_value=normalized,
                    identifier_type=infer_identifier_type(window, raw),
                )
            )

        for match in _LONG_NUMERIC_RE.finditer(query):
            raw = match.group(0).strip()
            normalized = normalize_identifier(raw)
            if normalized in seen_normalized:
                continue
            if len(raw) == 4 and _YEAR_RANGE_RE.match(raw) and not has_id_cue:
                continue
            if len(raw) < 5 and not has_id_cue:
                continue
            seen_normalized.add(normalized)
            window = query[max(0, match.start() - 32) : min(len(query), match.end() + 32)]
            candidates.append(
                ExtractedQueryIdentifier(
                    raw_value=raw,
                    normalized_value=normalized,
                    identifier_type=infer_identifier_type(window, raw),
                )
            )

        return candidates

    @staticmethod
    def _extract_target_attribute(query: str) -> str | None:
        for attribute, pattern in _TARGET_ATTR_PATTERNS:
            if pattern.search(query):
                return attribute
        return None

    @staticmethod
    def _extract_metadata_query(query: str) -> MetadataQuerySpec | None:
        if not _INVENTORY_TRIGGER_RE.search(query):
            return None
        action: Literal["list", "count"] = "count" if _COUNT_RE.search(query) else "list"
        mime_type: Literal["application/pdf", "text/plain"] | None = None
        if _PDF_FILTER_RE.search(query):
            mime_type = "application/pdf"
        elif _TXT_FILTER_RE.search(query):
            mime_type = "text/plain"

        language: str | None = None
        lowered = query.casefold()
        for label, code in _LANGUAGE_FILTER_MAP.items():
            if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", lowered):
                language = code
                break

        topic_terms: list[str] = []
        filename_query: str | None = None
        related_match = _RELATED_TOPIC_RE.search(query)
        if related_match:
            phrase = related_match.group(1).strip(" ?.,!\"'")
            if phrase:
                words = [
                    word
                    for word in unicode_words(phrase)
                    if word.casefold() not in {"my", "the", "all", "uploaded", "documents", "document", "files", "file", "pdfs", "pdf"}
                ]
                if words:
                    topic_terms = words
                    if len(words) == 1:
                        stem = words[0].rstrip("s") if len(words[0]) > 4 and words[0].endswith("s") else words[0]
                        if stem != words[0]:
                            topic_terms.append(stem)
                        filename_query = stem
                    else:
                        filename_query = " ".join(words)

        return MetadataQuerySpec(
            action=action,
            mime_type=mime_type,
            language=language,
            topic_terms=topic_terms,
            filename_query=filename_query,
        )

    @staticmethod
    def _is_keyword_query(
        query: str,
        quoted_phrases: list[str],
        keywords: list[str],
    ) -> bool:
        if _KEYWORD_EXPLICIT_RE.search(query):
            return True
        if quoted_phrases:
            return True
        if _CONCEPTUAL_CUE_RE.search(query):
            return False
        if len(keywords) <= 2 and any(
            any(ch.isupper() for ch in token[1:]) or token.isupper() or "." in token
            for token in keywords
        ):
            return True
        return False
