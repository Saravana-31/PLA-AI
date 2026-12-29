from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.schemas.conversation import ProposedTransaction

MONEY_QUANTUM = Decimal("0.01")

_FINANCE_QUERY_TERMS = (
    "finance",
    "finances",
    "budget",
    "budgets",
    "balance",
    "income",
    "expense",
    "expenses",
    "spent",
    "spend",
    "spending",
    "saving",
    "savings",
    "transaction",
    "transactions",
    "goal",
    "goals",
    "needs",
    "wants",
    "money",
    "salary",
    "allowance",
    "bill",
    "bills",
    "rupee",
    "rupees",
    "inr",
    "usd",
    "₹",
)

_QUESTION_STARTERS = (
    "how",
    "what",
    "why",
    "when",
    "where",
    "who",
    "which",
    "can",
    "could",
    "should",
    "would",
    "did",
    "do",
    "does",
    "is",
    "are",
    "was",
    "were",
    "am",
)

_EXPLICIT_LOG_PREFIXES = (
    "log ",
    "add ",
    "record ",
    "save ",
    "enter ",
    "track ",
)

_INCOME_PATTERNS = (
    r"\bearned\b",
    r"\breceived\b",
    r"\bgot\s+paid\b",
    r"\bcredited\b",
    r"\bdeposited\b",
    r"\b(?:log|add|record|save)\s+(?:an?\s+)?income\b",
    r"\bincome\s+of\b",
    r"\bsalary\s+(?:of|credited|received)\b",
    r"\brefund\s+(?:of|received)\b",
    r"\bcashback\s+(?:of|received)\b",
)

_EXPENSE_PATTERNS = (
    r"\bspent\b",
    r"\bpaid\b",
    r"\bbought\b",
    r"\bpurchased\b",
    r"\bordered\b",
    r"\bcharged\b",
    r"\bdebited\b",
    r"\bcost\s+me\b",
    r"\b(?:log|add|record|save)\s+(?:an?\s+)?expense\b",
    r"\bexpense\s+of\b",
)

_AMOUNT_PATTERN = re.compile(
    r"(?:(?P<curr_pre>₹|rs\.?|inr|usd|\$|eur|€|gbp|£)\s*)?"
    r"(?P<amount>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)"
    r"(?:\s*(?P<curr_post>rs\.?|inr|usd|eur|gbp|rupees?))?",
    re.IGNORECASE,
)

_ISO_DATE_PATTERN = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

_CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    (
        "Food",
        (
            "food",
            "lunch",
            "dinner",
            "breakfast",
            "coffee",
            "tea",
            "snack",
            "snacks",
            "restaurant",
            "cafe",
            "swiggy",
            "zomato",
            "meal",
            "biryani",
            "pizza",
            "burger",
        ),
    ),
    (
        "Groceries",
        (
            "grocery",
            "groceries",
            "vegetable",
            "vegetables",
            "milk",
            "fruits",
            "supermarket",
            "mart",
            "zepto",
            "blinkit",
            "instamart",
            "bigbasket",
        ),
    ),
    (
        "Transport",
        (
            "metro",
            "uber",
            "ola",
            "rapido",
            "bus",
            "train",
            "flight",
            "cab",
            "taxi",
            "auto",
            "petrol",
            "fuel",
            "diesel",
            "parking",
            "toll",
            "transport",
            "commute",
        ),
    ),
    (
        "Utilities",
        (
            "rent",
            "electricity",
            "water",
            "internet",
            "wifi",
            "broadband",
            "recharge",
            "mobile bill",
            "utility",
            "utilities",
            "gas",
            "eb bill",
        ),
    ),
    (
        "Health",
        (
            "medicine",
            "medicines",
            "pharmacy",
            "doctor",
            "hospital",
            "clinic",
            "health",
            "medical",
            "apollo",
        ),
    ),
    (
        "Entertainment",
        (
            "movie",
            "movies",
            "cinema",
            "netflix",
            "spotify",
            "prime",
            "game",
            "games",
            "shopping",
            "clothes",
            "amazon",
            "flipkart",
            "entertainment",
        ),
    ),
    (
        "Education",
        (
            "course",
            "book",
            "books",
            "tuition",
            "education",
            "udemy",
            "coursera",
            "exam",
            "fees",
        ),
    ),
    ("Salary", ("salary", "paycheck", "payroll", "stipend")),
    ("Freelance", ("freelance", "client", "consulting", "gig")),
    ("Investments", ("investment", "dividend", "interest", "mutual fund", "stock")),
]


def is_finance_query(text: str) -> bool:
    lowered = text.casefold()
    if "₹" in lowered or "$" in lowered:
        return True
    return any(re.search(rf"\b{re.escape(term)}\b", lowered) for term in _FINANCE_QUERY_TERMS)


def _normalize_currency(raw: str | None, default_currency: str) -> str:
    if not raw:
        return default_currency
    token = raw.strip().casefold().rstrip(".")
    if token in {"₹", "rs", "inr", "rupee", "rupees"}:
        return "INR"
    if token in {"$", "usd"}:
        return "USD"
    if token in {"€", "eur"}:
        return "EUR"
    if token in {"£", "gbp"}:
        return "GBP"
    return default_currency


def _suggest_category(
    text: str,
    tx_type: str,
    available_categories: list[str] | None = None,
) -> str:
    lowered = text.casefold()
    inferred = "Salary" if tx_type == "income" else "Other"
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(re.search(rf"\b{re.escape(kw)}\b", lowered) for kw in keywords):
            inferred = category
            break

    if available_categories:
        by_lower = {c.casefold(): c for c in available_categories}
        if inferred.casefold() in by_lower:
            return by_lower[inferred.casefold()]
        for cat_lower, cat_original in by_lower.items():
            if cat_lower in lowered:
                return cat_original
    return inferred


def _extract_date(text: str) -> datetime:
    now = datetime.now(timezone.utc)
    iso_match = _ISO_DATE_PATTERN.search(text)
    if iso_match:
        try:
            parsed = date.fromisoformat(iso_match.group(1))
            return datetime(parsed.year, parsed.month, parsed.day, 12, 0, tzinfo=timezone.utc)
        except ValueError:
            pass
    lowered = text.casefold()
    if re.search(r"\byesterday\b", lowered):
        return now - timedelta(days=1)
    return now


def _extract_description(text: str, amount_span: tuple[int, int], tx_type: str) -> str:
    after = text[amount_span[1] :].strip()
    prep_match = re.search(r"\b(?:on|for|at|from|to)\s+(.+)$", after, re.IGNORECASE)
    if prep_match:
        candidate = prep_match.group(1)
    else:
        full_prep = re.search(r"\b(?:on|for|at|from)\s+([^,.!?]+)", text, re.IGNORECASE)
        candidate = full_prep.group(1) if full_prep else ""

    cleaned = _ISO_DATE_PATTERN.sub("", candidate)
    cleaned = re.sub(r"\b(?:today|yesterday)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,!?:;-")
    if cleaned:
        return cleaned[:200]
    return "Income" if tx_type == "income" else "Expense"


def parse_transaction_intent(
    text: str,
    *,
    default_currency: str = "INR",
    available_categories: list[str] | None = None,
) -> ProposedTransaction | None:
    stripped = text.strip()
    if not stripped:
        return None
    lowered = stripped.casefold()

    has_explicit_log = lowered.startswith(_EXPLICIT_LOG_PREFIXES)
    if stripped.endswith("?") and not has_explicit_log:
        return None
    first_word = lowered.split(maxsplit=1)[0]
    if first_word in _QUESTION_STARTERS and not has_explicit_log:
        return None

    is_income = any(re.search(pat, lowered) for pat in _INCOME_PATTERNS)
    is_expense = any(re.search(pat, lowered) for pat in _EXPENSE_PATTERNS)
    if not is_income and not is_expense:
        return None

    tx_type = "income" if is_income and not is_expense else "expense"

    # Strip ISO date before scanning for monetary amount so "2026" isn't mistaken for an amount.
    scan_text = _ISO_DATE_PATTERN.sub(" ", stripped)
    chosen_match: re.Match[str] | None = None
    for match in _AMOUNT_PATTERN.finditer(scan_text):
        has_currency = bool(match.group("curr_pre") or match.group("curr_post"))
        if has_currency:
            chosen_match = match
            break
        if chosen_match is None:
            chosen_match = match

    if chosen_match is None:
        return None

    raw_num = chosen_match.group("amount").replace(",", "")
    try:
        amount = Decimal(raw_num).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None

    if amount <= Decimal("0.00") or amount >= Decimal("100000000.00"):
        return None

    currency = _normalize_currency(
        chosen_match.group("curr_pre") or chosen_match.group("curr_post"),
        default_currency,
    )
    category_name = _suggest_category(stripped, tx_type, available_categories)
    description = _extract_description(scan_text, chosen_match.span(), tx_type)
    occurred_at = _extract_date(stripped)

    return ProposedTransaction(
        type=tx_type,
        amount=f"{amount:.2f}",
        currency=currency,
        category_name=category_name,
        description=description,
        occurred_at=occurred_at.isoformat(),
        confidence_note="Drafted from your message — review and confirm to save.",
    )
