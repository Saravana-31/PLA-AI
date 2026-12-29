export interface AmountCandidate {
  amount: string;
  label: string;
  confidence: "high" | "medium" | "low";
}

export interface ExtractedBillDetails {
  merchant: string | null;
  amount: string | null;
  amountCandidates: AmountCandidate[];
  hasAmbiguousTotals: boolean;
  subtotal: string | null;
  taxAmount: string | null;
  currency: string;
  date: string | null;
  category: string;
  description: string | null;
  extractedFields: string[];
  inferredFields: string[];
}

const MONTH_MAP: Record<string, string> = {
  jan: "01",
  january: "01",
  feb: "02",
  february: "02",
  mar: "03",
  march: "03",
  apr: "04",
  april: "04",
  may: "05",
  jun: "06",
  june: "06",
  jul: "07",
  july: "07",
  aug: "08",
  august: "08",
  sep: "09",
  sept: "09",
  september: "09",
  oct: "10",
  october: "10",
  nov: "11",
  november: "11",
  dec: "12",
  december: "12",
};

function parseMoneyNumber(raw: string): number | null {
  const normalized = raw.replace(/,/g, "").trim();
  if (!/^\d+(?:\.\d{1,2})?$/.test(normalized)) {
    return null;
  }
  const val = Number(normalized);
  if (!Number.isFinite(val) || val <= 0 || val >= 10_000_000) {
    return null;
  }
  return val;
}

function stripNonMonetaryIdentifiers(line: string): string {
  return line
    .replace(/\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/gi, " ") // GSTIN
    .replace(/(?:\+91[\s-]?)?[6-9]\d{9}\b/g, " ") // Indian phone numbers
    .replace(/\b(?:INV|BILL|RCPT|REC|TXN|REF|ORDER|GSTIN|TIN|PAN)[\s:#-]*[A-Z0-9-]{3,}/gi, " ")
    .replace(/\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b/g, " ") // Dates
    .replace(/\b20\d{2}[/-]\d{1,2}[/-]\d{1,2}\b/g, " ");
}

function extractDate(rawText: string): string | null {
  // 1. ISO YYYY-MM-DD
  const iso = rawText.match(/\b(20\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b/);
  if (iso) {
    return `${iso[1]}-${iso[2].padStart(2, "0")}-${iso[3].padStart(2, "0")}`;
  }

  // 2. Indian DD/MM/YYYY or DD-MM-YYYY (with optional OCR spaces around separators)
  const dmy = rawText.match(/\b(0?[1-9]|[12]\d|3[01])\s*[/-]\s*(0?[1-9]|1[0-2])\s*[/-]\s*(20\d{2}|\d{2})\b/);
  if (dmy) {
    const year = dmy[3].length === 2 ? `20${dmy[3]}` : dmy[3];
    return `${year}-${dmy[2].padStart(2, "0")}-${dmy[1].padStart(2, "0")}`;
  }

  // 3. DD MMM YYYY or DD Month YYYY (e.g. 20 Dec 2026)
  const named = rawText.match(
    /\b(0?[1-9]|[12]\d|3[01])[\s,-]+([A-Za-z]{3,9})[\s,-]+(20\d{2})\b/,
  );
  if (named) {
    const month = MONTH_MAP[named[2].toLowerCase()];
    if (month) {
      return `${named[3]}-${month}-${named[1].padStart(2, "0")}`;
    }
  }

  return null;
}

function extractMerchant(rawText: string): string | null {
  const lines = rawText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.length >= 3);

  for (const line of lines.slice(0, 6)) {
    const lower = line.toLowerCase();
    if (
      /^(tax\s*invoice|invoice|receipt|cash\s*memo|bill\b|gstin|phone|tel|mob|date|time|table|order)/.test(
        lower,
      )
    ) {
      continue;
    }
    if (/^\d[\d\s:/.-]*$/.test(line)) {
      continue;
    }
    if (/[a-zA-Z]{2,}/.test(line)) {
      return line.slice(0, 80);
    }
  }
  return null;
}

export function extractBillDetails(rawText: string): ExtractedBillDetails {
  // Repair OCR-split decimals like "588. 00" -> "588.00"
  const normalizedText = rawText.replace(/(\d)\.\s+(\d{2})\b/g, "$1.$2");
  const lines = normalizedText
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);

  const upperFull = normalizedText.toUpperCase();
  let currency = "INR";
  if (/(?:₹|RS\.?|INR|GSTIN|CGST|SGST|IGST)/.test(upperFull)) {
    currency = "INR";
  } else if (/\$/.test(rawText)) {
    currency = "USD";
  } else if (/€/.test(rawText)) {
    currency = "EUR";
  }

  let subtotal: number | null = null;
  let taxTotal = 0;
  let hasTax = false;
  const candidateMap = new Map<string, { amount: number; label: string; score: number }>();

  const addCandidate = (val: number, label: string, score: number) => {
    const key = val.toFixed(2);
    const existing = candidateMap.get(key);
    if (!existing || score > existing.score) {
      candidateMap.set(key, { amount: val, label, score });
    }
  };

  const moneyRegex = /(?:RS\.?|INR|₹|\$|€)?\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)/gi;

  for (let i = 0; i < lines.length; i += 1) {
    const rawLine = lines[i];
    const sanitized = stripNonMonetaryIdentifiers(rawLine);
    const upper = sanitized.toUpperCase();

    // Subtotal
    if (/(?:SUB[\s-]*TOTAL|TAXABLE\s*(?:VALUE|AMT|AMOUNT)|ITEM\s*TOTAL)/.test(upper)) {
      for (const m of upper.matchAll(moneyRegex)) {
        const val = parseMoneyNumber(m[1]);
        if (val !== null) {
          subtotal = val;
        }
      }
      continue;
    }

    // Tax / GST
    if (/(?:\bCGST\b|\bSGST\b|\bIGST\b|\bGST\b|\bTAX\b|\bVAT\b)/.test(upper) && !/TOTAL/.test(upper)) {
      const withoutPct = upper.replace(/\d+(?:\.\d+)?\s*%/g, " ");
      const matches = [...withoutPct.matchAll(moneyRegex)]
        .map((m) => parseMoneyNumber(m[1]))
        .filter((v): v is number => v !== null);
      if (matches.length > 0) {
        taxTotal += matches[matches.length - 1];
        hasTax = true;
      }
      continue;
    }

    // High-confidence Grand Total / Amount Paid / Net Payable
    if (/(?:GRAND\s*TOTAL|NET\s*(?:AMOUNT|PAYABLE)|AMOUNT\s*(?:PAID|PAYABLE|DUE)|TOTAL\s*(?:PAYABLE|DUE|AMOUNT)|BALANCE\s*DUE)/.test(upper)) {
      let foundOnLine = false;
      for (const m of upper.matchAll(moneyRegex)) {
        const val = parseMoneyNumber(m[1]);
        if (val !== null) {
          addCandidate(val, "Grand Total", 100);
          foundOnLine = true;
        }
      }
      // If ML Kit split "GRAND TOTAL" and ": 588.00" onto adjacent lines, check next 2 lines
      if (!foundOnLine) {
        for (let offset = 1; offset <= 2 && i + offset < lines.length; offset += 1) {
          const nextUpper = stripNonMonetaryIdentifiers(lines[i + offset]).toUpperCase();
          for (const m of nextUpper.matchAll(moneyRegex)) {
            const val = parseMoneyNumber(m[1]);
            if (val !== null) {
              addCandidate(val, "Grand Total", 100);
              foundOnLine = true;
            }
          }
          if (foundOnLine) break;
        }
      }
      continue;
    }

    // Medium-confidence Total
    if (/\bTOTAL\b/.test(upper)) {
      for (const m of upper.matchAll(moneyRegex)) {
        const val = parseMoneyNumber(m[1]);
        if (val !== null) {
          addCandidate(val, "Total", 80);
        }
      }
      continue;
    }

    // Currency-prefixed amounts
    for (const m of upper.matchAll(/(?:RS\.?|INR|₹|\$|€)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)/gi)) {
      const val = parseMoneyNumber(m[1]);
      if (val !== null) {
        addCandidate(val, "Currency Amount", 60);
      }
    }

    // Decimal amounts
    for (const m of upper.matchAll(/\b(\d+\.\d{2})\b/g)) {
      const val = parseMoneyNumber(m[1]);
      if (val !== null) {
        addCandidate(val, "Decimal Amount", 40);
      }
    }
  }

  const sortedCandidates = [...candidateMap.values()].sort(
    (a, b) => b.score - a.score || b.amount - a.amount,
  );

  // Exclude pure subtotal from top total candidates if a higher total exists
  const filteredCandidates =
    subtotal !== null && sortedCandidates.length > 1
      ? sortedCandidates.filter((c) => Math.abs(c.amount - subtotal!) > 0.001 || c.score >= 80)
      : sortedCandidates;

  const amountCandidates: AmountCandidate[] = filteredCandidates.slice(0, 4).map((c) => ({
    amount: c.amount.toFixed(2),
    label: c.label,
    confidence: c.score >= 95 ? "high" : c.score >= 75 ? "medium" : "low",
  }));

  const topScore = sortedCandidates[0]?.score ?? 0;
  const tiedTop = sortedCandidates.filter((c) => c.score === topScore);
  const hasAmbiguousTotals = tiedTop.length > 1 && topScore < 100;

  const amount = amountCandidates.length > 0 ? amountCandidates[0].amount : null;
  const date = extractDate(normalizedText);
  const merchant = extractMerchant(normalizedText);

  const lower = normalizedText.toLowerCase();
  let category = "Other";
  if (/(grocery|supermarket|mart|restaurant|cafe|food|dinner|lunch|breakfast|coffee|bakery|sweet|mess|hotel|bhavan|parota|parotta|biryani|noodles|chappathi|chapati|dosa|idli|thali|canteen|dhaba|tiffin|meals)/.test(lower)) {
    category = "Food";
  } else if (/(uber|ola|cab|metro|flight|fuel|petrol|diesel|travel|bus|train|irctc|toll)/.test(lower)) {
    category = "Travel";
  } else if (/(pharmacy|hospital|clinic|medical|health|medicine|diagnostic|lab)/.test(lower)) {
    category = "Health";
  } else if (/(electricity|water|internet|broadband|mobile|recharge|utility|bescom|airtel|jio)/.test(lower)) {
    category = "Utilities";
  } else if (/(amazon|flipkart|mall|store|apparel|fashion|shopping|electronics)/.test(lower)) {
    category = "Shopping";
  }

  const extractedFields: string[] = [];
  const inferredFields: string[] = [];
  if (merchant) extractedFields.push("merchant");
  if (amount) extractedFields.push("amount");
  if (subtotal !== null) extractedFields.push("subtotal");
  if (hasTax) extractedFields.push("tax");
  if (date) extractedFields.push("date");
  inferredFields.push("category");

  const taxStr = hasTax && taxTotal > 0 ? taxTotal.toFixed(2) : null;
  const subtotalStr = subtotal !== null ? subtotal.toFixed(2) : null;

  const summaryParts: string[] = [];
  if (merchant) summaryParts.push(merchant);
  if (subtotalStr) summaryParts.push(`Subtotal: ${subtotalStr}`);
  if (taxStr) summaryParts.push(`GST/Tax: ${taxStr}`);

  return {
    merchant,
    amount,
    amountCandidates,
    hasAmbiguousTotals,
    subtotal: subtotalStr,
    taxAmount: taxStr,
    currency,
    date,
    category,
    description: summaryParts.length > 0 ? summaryParts.join(" · ").slice(0, 200) : null,
    extractedFields,
    inferredFields,
  };
}
