from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.schemas.productivity import TaskCategory, TaskPriority

MONEY_QUANTUM = Decimal("0.01")

_MONTH_MAP = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DMY_SLASH_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b")
_NAMED_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"(?:,?\s+(\d{4}))?\b",
    re.IGNORECASE,
)

# Includes PDF-garbled Rupee glyph ('■' or 'I' immediately before digits like I1,390.00)
_AMOUNT_RE = re.compile(
    r"(?:(?P<curr_pre>₹|■|rs\.?|inr|usd|\$|eur|€|gbp|£)\s*|(?P<garbled_inr>\b[a-z]*I|I)(?=\d))"
    r"(?P<amount>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

_PRIORITY_RE = re.compile(r"\bpriority\s*:\s*(urgent|high|medium|low)\b", re.IGNORECASE)
_ACT_ROW_RE = re.compile(r"^\|?\s*ACT-\d+\b", re.IGNORECASE)

_EXPLICIT_BILL_PREFIX_RE = re.compile(
    r"^(?:payment\s+reminder|reminder)\s*:",
    re.IGNORECASE,
)
_EXPLICIT_ACTION_PREFIX_RE = re.compile(
    r"^(?:-\s*\[\s*\]|todo|action\s*item|action|follow-?up)\s*:",
    re.IGNORECASE,
)

_SKIP_LINE_RE = re.compile(
    r"^(?:\|\s*id\s*\||\|\s*expected\s+item\s*\||\|\s*description\s*\||\|\s*[-:]+\s*\||"
    r"bill\s+number\s*:|billing\s+period\s*:|issue\s+date\s*:|invoice\s+date\s*:|"
    r"invoice\s+number\s*:|payment\s+status\s*:|purpose\b|expected\s+extraction\b|"
    r"testing\s+note\s*:|generated\s+for\s+software\s+testing)",
    re.IGNORECASE,
)

_BARE_DUE_LABEL_RE = re.compile(
    r"^(?:\|\s*)?(?:payment\s+)?due\s+date\s*[:|]",
    re.IGNORECASE,
)

_BILL_BODY_RE = re.compile(
    r"\b(?:pay\s+the\s+total\s+amount|renew\s+the\s+|amount\s+payable|amount\s+due|"
    r"electricity\s+bill|broadband\s+payment|bill\s+by|invoice)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ExtractedTaskDraft:
    title: str
    category: TaskCategory
    priority: TaskPriority
    due_date: date | None
    amount: Decimal | None
    currency: str | None
    source_excerpt: str


def _preprocess_lines(text: str) -> list[str]:
    raw_lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    merged: list[str] = []
    for line in raw_lines:
        if not line:
            continue
        # Join wrapped year onto trailing month name (e.g. "... 08 January" + "2027.")
        if (
            merged
            and re.match(r"^\d{4}[.,]?$", line)
            and re.search(
                r"\b(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
                r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)$",
                merged[-1],
                re.IGNORECASE,
            )
        ):
            merged[-1] = f"{merged[-1]} {line}"
        else:
            merged.append(line)
    return merged


def _parse_date(text: str, reference_year: int | None = None) -> date | None:
    iso = _ISO_DATE_RE.search(text)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            pass

    dmy = _DMY_SLASH_RE.search(text)
    if dmy:
        day, month, year = int(dmy.group(1)), int(dmy.group(2)), int(dmy.group(3))
        if year < 100:
            year += 2000
        try:
            return date(year, month, day)
        except ValueError:
            pass

    named = _NAMED_DATE_RE.search(text)
    if named:
        day = int(named.group(1))
        month = _MONTH_MAP.get(named.group(2).casefold())
        year = int(named.group(3)) if named.group(3) else (reference_year or datetime.now().year)
        if month:
            try:
                return date(year, month, day)
            except ValueError:
                pass
    return None


def _parse_amount(text: str) -> tuple[Decimal | None, str | None]:
    for match in _AMOUNT_RE.finditer(text):
        curr_pre = match.group("curr_pre")
        garbled = match.group("garbled_inr")
        if garbled and not (garbled == "I" or garbled.endswith("I")):
            continue
        raw = match.group("amount").replace(",", "")
        try:
            val = Decimal(raw).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
        except InvalidOperation:
            continue
        if val <= Decimal("0.00"):
            continue
        if garbled:
            return val, "INR"
        tok = (curr_pre or "").strip().casefold().rstrip(".")
        currency = "INR"
        if tok in {"$", "usd"}:
            currency = "USD"
        elif tok in {"€", "eur"}:
            currency = "EUR"
        elif tok in {"£", "gbp"}:
            currency = "GBP"
        return val, currency
    return None, None


def extract_tasks_from_text(
    text: str,
    *,
    document_title: str | None = None,
    max_items: int = 15,
) -> list[ExtractedTaskDraft]:
    candidates: list[ExtractedTaskDraft] = []
    seen: set[tuple[str, date | None]] = set()

    for line in _preprocess_lines(text):
        if len(line) < 8:
            continue
        if _SKIP_LINE_RE.match(line) or _BARE_DUE_LABEL_RE.match(line):
            continue
        if line.startswith("•") or line.startswith("- "):
            # Skip bulleted meta descriptions unless they have a checkbox or explicit due date
            if not line.startswith("- [ ]") and _parse_date(line) is None:
                continue

        is_act_row = bool(_ACT_ROW_RE.match(line))
        has_bill_prefix = bool(_EXPLICIT_BILL_PREFIX_RE.match(line))
        has_action_prefix = bool(_EXPLICIT_ACTION_PREFIX_RE.match(line))
        due = _parse_date(line)
        amount, currency = _parse_amount(line)

        if not (is_act_row or has_bill_prefix or has_action_prefix):
            # Only accept unprefixed lines if they clearly describe a bill/payment with a due date or amount
            if not (_BILL_BODY_RE.search(line) and (due is not None or amount is not None)):
                continue

        if is_act_row:
            cells = [c.strip() for c in line.strip("|").split("|") if c.strip()]
            clean_title = " — ".join(cells[:2]) if len(cells) >= 2 else line.strip("| ")
        else:
            clean_title = re.sub(
                r"^(?:-\s*\[\s*\]|todo|action\s*item|action|payment\s+reminder|reminder|follow-?up)\s*:\s*",
                "",
                line,
                flags=re.IGNORECASE,
            ).strip()

        if len(clean_title) > 160:
            clean_title = f"{clean_title[:157].rstrip()}..."

        is_bill = has_bill_prefix or amount is not None or bool(
            re.search(r"\b(?:electricity\s+bill|broadband\s+payment|pay\s+the)\b", clean_title, re.IGNORECASE)
        )
        if is_bill and document_title and document_title.casefold() not in clean_title.casefold():
            prefix = f"{document_title}: "
            if len(prefix) + len(clean_title) <= 180:
                clean_title = f"{prefix}{clean_title}"

        key = (clean_title.casefold(), due)
        if key in seen:
            continue
        seen.add(key)

        lowered = line.casefold()
        category: TaskCategory = "bill_reminder" if is_bill else "document_action"
        priority: TaskPriority = "high" if (is_bill or due is not None) else "medium"
        prio_match = _PRIORITY_RE.search(line)
        if prio_match:
            priority = prio_match.group(1).casefold()  # type: ignore[assignment]
        elif re.search(r"\blow\s*\|?$", lowered):
            priority = "low"
        elif re.search(r"\bmedium\s*\|?$", lowered):
            priority = "medium"
        elif re.search(r"\burgent\s*\|?$", lowered):
            priority = "urgent"

        candidates.append(
            ExtractedTaskDraft(
                title=clean_title,
                category=category,
                priority=priority,
                due_date=due,
                amount=amount,
                currency=currency,
                source_excerpt=line[:480],
            )
        )
        if len(candidates) >= max_items:
            break

    return candidates
