from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.schemas.finance import CsvColumnMapping, TransactionType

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

_CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Food", ("swiggy", "zomato", "food", "restaurant", "cafe", "mess", "hotel", "bakery", "coffee", "tea", "lunch", "dinner")),
    ("Groceries", ("zepto", "blinkit", "instamart", "bigbasket", "grocery", "groceries", "supermarket", "mart", "dmart", "reliance fresh")),
    ("Transport", ("uber", "ola", "rapido", "metro", "irctc", "rail", "petrol", "fuel", "diesel", "fastag", "toll", "bus", "flight")),
    ("Utilities", ("electricity", "bescom", "tneb", "water", "airtel", "jio", "vi ", "broadband", "wifi", "recharge", "rent", "gas")),
    ("Health", ("pharmacy", "apollo", "medplus", "hospital", "clinic", "medical", "doctor", "health")),
    ("Entertainment", ("netflix", "spotify", "prime", "hotstar", "movie", "bookmyshow", "amazon", "flipkart", "myntra", "shopping")),
    ("Education", ("udemy", "coursera", "college", "tuition", "university", "exam", "book")),
    ("Salary", ("salary", "payroll", "stipend", "wages")),
    ("Freelance", ("freelance", "consulting", "payout", "razorpay", "stripe")),
    ("Investments", ("zerodha", "groww", "sip", "mutual fund", "dividend", "interest")),
]


@dataclass(frozen=True)
class ParsedCsvRow:
    row_number: int
    occurred_at: datetime
    tx_type: TransactionType
    amount: Decimal
    currency: str
    category_name: str
    description: str
    source_record_key: str


@dataclass(frozen=True)
class CsvParseResult:
    headers: list[str]
    suggested_mapping: CsvColumnMapping
    total_rows: int
    rows: list[ParsedCsvRow]
    errors: list[str]


def _pick_header(headers: list[str], candidates: tuple[str, ...]) -> str | None:
    by_lower = {h.strip().casefold(): h for h in headers if h and h.strip()}
    for cand in candidates:
        if cand in by_lower:
            return by_lower[cand]
    for cand in candidates:
        for low, orig in by_lower.items():
            if cand in low:
                return orig
    return None


def auto_detect_mapping(headers: list[str], override: CsvColumnMapping | None = None) -> CsvColumnMapping:
    return CsvColumnMapping(
        date_column=(override.date_column if override and override.date_column else None)
        or _pick_header(headers, ("date", "txn date", "transaction date", "value date", "posted date", "occurred_at")),
        description_column=(override.description_column if override and override.description_column else None)
        or _pick_header(headers, ("description", "narration", "particulars", "remarks", "details", "merchant", "memo")),
        amount_column=(override.amount_column if override and override.amount_column else None)
        or _pick_header(headers, ("amount", "txn amount", "transaction amount")),
        debit_column=(override.debit_column if override and override.debit_column else None)
        or _pick_header(headers, ("debit", "withdrawal", "withdrawal amt", "debit amount", "dr")),
        credit_column=(override.credit_column if override and override.credit_column else None)
        or _pick_header(headers, ("credit", "deposit", "deposit amt", "credit amount", "cr")),
        type_column=(override.type_column if override and override.type_column else None)
        or _pick_header(headers, ("type", "dr/cr", "cr/dr", "txn type", "transaction type")),
        category_column=(override.category_column if override and override.category_column else None)
        or _pick_header(headers, ("category", "category_name")),
        reference_column=(override.reference_column if override and override.reference_column else None)
        or _pick_header(headers, ("reference", "ref", "utr", "chq/ref no", "transaction id", "txn id")),
    )


def _parse_date(raw: str) -> datetime | None:
    cleaned = raw.strip()
    if not cleaned:
        return None

    iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", cleaned)
    if iso:
        try:
            d = date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
            return datetime(d.year, d.month, d.day, 12, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    dmy = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})", cleaned)
    if dmy:
        day, month, year = int(dmy.group(1)), int(dmy.group(2)), int(dmy.group(3))
        if year < 100:
            year += 2000
        try:
            d = date(year, month, day)
            return datetime(d.year, d.month, d.day, 12, 0, tzinfo=timezone.utc)
        except ValueError:
            return None

    named = re.match(
        r"^(\d{1,2})[\s,-]+([A-Za-z]{3,9})[\s,-]+(\d{2,4})",
        cleaned,
    )
    if named:
        day = int(named.group(1))
        month = _MONTH_MAP.get(named.group(2).casefold())
        year = int(named.group(3))
        if year < 100:
            year += 2000
        if month:
            try:
                d = date(year, month, day)
                return datetime(d.year, d.month, d.day, 12, 0, tzinfo=timezone.utc)
            except ValueError:
                return None

    return None


def _parse_amount_value(raw: str | None) -> tuple[Decimal | None, bool | None]:
    if raw is None:
        return None, None
    cleaned = raw.strip()
    if not cleaned or cleaned in {"-", "--", "NA", "N/A"}:
        return None, None

    is_credit_hint: bool | None = None
    upper = cleaned.upper()
    if upper.endswith("CR") or upper.startswith("CR "):
        is_credit_hint = True
    elif upper.endswith("DR") or upper.startswith("DR "):
        is_credit_hint = False

    if cleaned.startswith("-") or (cleaned.startswith("(") and cleaned.endswith(")")):
        is_credit_hint = False
    elif cleaned.startswith("+"):
        is_credit_hint = True

    numeric_str = re.sub(r"[^\d.]", "", cleaned)
    if not numeric_str or numeric_str.count(".") > 1:
        return None, None
    try:
        val = Decimal(numeric_str).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None, None
    if val <= Decimal("0.00"):
        return None, None
    return val, is_credit_hint


def _infer_category(description: str, tx_type: TransactionType, explicit_cat: str | None) -> str:
    if explicit_cat and explicit_cat.strip():
        return explicit_cat.strip()[:80]
    lowered = description.casefold()
    for category, keywords in _CATEGORY_KEYWORDS:
        if any(kw in lowered for kw in keywords):
            return category
    return "Salary" if tx_type == "income" else "Other"


def parse_csv_statement(
    csv_text: str,
    *,
    column_mapping: CsvColumnMapping | None = None,
    default_currency: str = "INR",
    max_rows: int = 5000,
) -> CsvParseResult:
    stripped = csv_text.lstrip("\ufeff").strip()
    if not stripped:
        return CsvParseResult(
            headers=[],
            suggested_mapping=CsvColumnMapping(),
            total_rows=0,
            rows=[],
            errors=["CSV content is empty."],
        )

    sample = stripped[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel

    reader = csv.DictReader(io.StringIO(stripped), dialect=dialect)
    headers = [h.strip() for h in (reader.fieldnames or []) if h and h.strip()]
    if not headers:
        return CsvParseResult(
            headers=[],
            suggested_mapping=CsvColumnMapping(),
            total_rows=0,
            rows=[],
            errors=["CSV header row could not be detected."],
        )

    mapping = auto_detect_mapping(headers, column_mapping)
    if not mapping.date_column:
        return CsvParseResult(
            headers=headers,
            suggested_mapping=mapping,
            total_rows=0,
            rows=[],
            errors=["Could not detect a Date column. Please map the Date column manually."],
        )
    if not mapping.amount_column and not (mapping.debit_column or mapping.credit_column):
        return CsvParseResult(
            headers=headers,
            suggested_mapping=mapping,
            total_rows=0,
            rows=[],
            errors=["Could not detect an Amount or Debit/Credit column. Please map it manually."],
        )

    rows: list[ParsedCsvRow] = []
    errors: list[str] = []
    total_rows = 0
    currency = (default_currency or "INR").strip().upper()[:3] or "INR"

    for idx, raw_row in enumerate(reader, start=1):
        if idx > max_rows:
            errors.append(f"Row limit ({max_rows}) reached; remaining rows were skipped.")
            break
        total_rows += 1

        # Normalize keys with stripped header names
        row = {(k.strip() if k else ""): (v or "").strip() for k, v in raw_row.items()}

        occurred_at = _parse_date(row.get(mapping.date_column, ""))
        if occurred_at is None:
            errors.append(f"Row {idx}: invalid or missing date.")
            continue

        tx_type: TransactionType | None = None
        amount: Decimal | None = None

        debit_val, _ = _parse_amount_value(row.get(mapping.debit_column, "") if mapping.debit_column else None)
        credit_val, _ = _parse_amount_value(row.get(mapping.credit_column, "") if mapping.credit_column else None)

        if debit_val is not None and credit_val is None:
            tx_type = "expense"
            amount = debit_val
        elif credit_val is not None and debit_val is None:
            tx_type = "income"
            amount = credit_val
        elif mapping.amount_column:
            amt_val, amt_credit_hint = _parse_amount_value(row.get(mapping.amount_column, ""))
            if amt_val is not None:
                amount = amt_val
                raw_type = (row.get(mapping.type_column, "") if mapping.type_column else "").casefold()
                if any(tok in raw_type for tok in ("cr", "credit", "income", "deposit")):
                    tx_type = "income"
                elif any(tok in raw_type for tok in ("dr", "debit", "expense", "withdraw")):
                    tx_type = "expense"
                elif amt_credit_hint is True:
                    tx_type = "income"
                else:
                    tx_type = "expense"

        if amount is None or tx_type is None:
            errors.append(f"Row {idx}: missing or zero amount.")
            continue

        description = (
            row.get(mapping.description_column, "") if mapping.description_column else ""
        ).strip()
        if not description:
            description = "UPI / Bank Income" if tx_type == "income" else "UPI / Bank Expense"
        description = re.sub(r"\s+", " ", description)[:500]

        explicit_cat = row.get(mapping.category_column, "") if mapping.category_column else None
        category_name = _infer_category(description, tx_type, explicit_cat)

        ref_val = (row.get(mapping.reference_column, "") if mapping.reference_column else "").strip()
        key_seed = f"csv:{occurred_at.date().isoformat()}:{tx_type}:{amount:.2f}:{ref_val or idx}:{description.casefold()}"
        source_record_key = f"csv_{hashlib.sha256(key_seed.encode('utf-8')).hexdigest()[:36]}"

        rows.append(
            ParsedCsvRow(
                row_number=idx,
                occurred_at=occurred_at,
                tx_type=tx_type,
                amount=amount,
                currency=currency,
                category_name=category_name,
                description=description,
                source_record_key=source_record_key,
            )
        )

    return CsvParseResult(
        headers=headers,
        suggested_mapping=mapping,
        total_rows=total_rows,
        rows=rows,
        errors=errors[:25],
    )


_PDF_LINE_DATE_RE = re.compile(
    r"^(?P<date>(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|"
    r"\d{1,2}[\s,-]+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s,-]+\d{2,4}))\b"
    r"(?P<rest>.*)$",
    re.IGNORECASE,
)

_PDF_MONEY_RE = re.compile(
    r"(?:(?P<curr>₹|rs\.?|inr|\$|usd|€|eur|£|gbp)\s*)?"
    r"(?P<num>(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})"
    r"(?:\s*(?P<crdr>CR|DR))?",
    re.IGNORECASE,
)

_INCOME_HINT_RE = re.compile(
    r"\b(?:salary|credited|credit\s+interest|credit|cash\s+deposit|deposit|refund|cashback|"
    r"interest|dividend|received|by\s+transfer|neft[\s/-]+cr|imps[\s/-]+cr|upi[\s/-]+cr)\b"
    r"|(?:^|[\s/])cr[-/]",
    re.IGNORECASE,
)

_OPENING_BALANCE_RE = re.compile(
    r"\b(?:b/f|brought\s+forward|opening\s+balance|carried\s+forward|c/f|closing\s+balance)\b",
    re.IGNORECASE,
)


def parse_pdf_statement_bytes(
    pdf_bytes: bytes,
    *,
    default_currency: str = "INR",
    password: str | None = None,
    max_rows: int = 5000,
) -> CsvParseResult:
    import fitz

    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        return CsvParseResult(
            headers=[],
            suggested_mapping=CsvColumnMapping(),
            total_rows=0,
            rows=[],
            errors=[f"Could not open PDF statement: {exc}"],
        )

    try:
        if doc.needs_pass:
            if not password or not doc.authenticate(password):
                return CsvParseResult(
                    headers=[],
                    suggested_mapping=CsvColumnMapping(),
                    total_rows=0,
                    rows=[],
                    errors=[
                        "This PDF statement is password-protected. Enter the PDF password or upload an unlocked PDF."
                    ],
                )
        raw_lines: list[str] = []
        for page in doc:
            page_text = page.get_text("text", sort=True) or ""
            for line in page_text.splitlines():
                cleaned = re.sub(r"\s+", " ", line).strip()
                if cleaned:
                    raw_lines.append(cleaned)
    finally:
        doc.close()

    # Merge continuation lines onto date-anchored transaction rows
    merged_rows: list[str] = []
    for line in raw_lines:
        if _PDF_LINE_DATE_RE.match(line):
            merged_rows.append(line)
        elif merged_rows and not re.search(
            r"^(?:page\s+\d+|opening\s+balance|closing\s+balance|statement\s+summary|"
            r"date\s+narration|txn\s+date|transaction\s+date)",
            line,
            re.IGNORECASE,
        ):
            # Append wrapped narration/amounts if row doesn't already end with an amount
            if not _PDF_MONEY_RE.search(merged_rows[-1][-25:]):
                merged_rows[-1] = f"{merged_rows[-1]} {line}"

    rows: list[ParsedCsvRow] = []
    errors: list[str] = []
    currency = (default_currency or "INR").strip().upper()[:3] or "INR"
    prev_balance: Decimal | None = None
    total_rows = 0

    for idx, line in enumerate(merged_rows, start=1):
        if len(rows) >= max_rows:
            errors.append(f"Row limit ({max_rows}) reached; remaining rows were skipped.")
            break
        m = _PDF_LINE_DATE_RE.match(line)
        if not m:
            continue
        total_rows += 1
        occurred_at = _parse_date(m.group("date"))
        if occurred_at is None:
            errors.append(f"Row {idx}: invalid date.")
            continue

        rest = m.group("rest").strip()
        money_matches = list(_PDF_MONEY_RE.finditer(rest))
        if not money_matches:
            continue

        parsed_nums: list[tuple[Decimal, str | None, int, int]] = []
        for mm in money_matches:
            try:
                val = Decimal(mm.group("num").replace(",", "")).quantize(
                    MONEY_QUANTUM, rounding=ROUND_HALF_UP
                )
            except InvalidOperation:
                continue
            if val > Decimal("0.00"):
                parsed_nums.append(
                    (val, (mm.group("crdr") or "").upper() or None, mm.start(), mm.end())
                )

        if not parsed_nums:
            continue

        if _OPENING_BALANCE_RE.search(rest):
            prev_balance = parsed_nums[-1][0]
            continue

        tx_type: TransactionType = "expense"
        amount: Decimal
        desc_end = parsed_nums[0][2]

        if len(parsed_nums) >= 2:
            # Usually: [amount, running_balance] (or [debit, credit, balance])
            amount = parsed_nums[0][0]
            crdr_hint = parsed_nums[0][1]
            running_balance = parsed_nums[-1][0]
            if crdr_hint == "CR":
                tx_type = "income"
            elif crdr_hint == "DR":
                tx_type = "expense"
            elif _INCOME_HINT_RE.search(rest):
                tx_type = "income"
            elif prev_balance is not None:
                if running_balance > prev_balance:
                    tx_type = "income"
                elif running_balance < prev_balance:
                    tx_type = "expense"
            prev_balance = running_balance
        else:
            amount, crdr_hint, desc_end, _ = parsed_nums[0]
            if crdr_hint == "CR" or _INCOME_HINT_RE.search(rest):
                tx_type = "income"

        desc_raw = rest[:desc_end].strip(" -|:\t")
        description = re.sub(r"\s+", " ", desc_raw) or (
            "Bank / UPI Income" if tx_type == "income" else "Bank / UPI Expense"
        )
        description = description[:500]
        category_name = _infer_category(description, tx_type, None)

        key_seed = f"pdf:{occurred_at.date().isoformat()}:{tx_type}:{amount:.2f}:{idx}:{description.casefold()}"
        source_record_key = f"pdf_{hashlib.sha256(key_seed.encode('utf-8')).hexdigest()[:36]}"

        rows.append(
            ParsedCsvRow(
                row_number=idx,
                occurred_at=occurred_at,
                tx_type=tx_type,
                amount=amount,
                currency=currency,
                category_name=category_name,
                description=description,
                source_record_key=source_record_key,
            )
        )

    return CsvParseResult(
        headers=["Date", "Description", "Amount", "Type"],
        suggested_mapping=CsvColumnMapping(
            date_column="Date",
            description_column="Description",
            amount_column="Amount",
            type_column="Type",
        ),
        total_rows=total_rows,
        rows=rows,
        errors=errors[:25],
    )

