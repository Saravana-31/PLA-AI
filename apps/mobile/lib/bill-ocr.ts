export interface ExtractedBillDetails {
  amount: string | null;
  category: string;
  date: string | null;
  description: string | null;
}

export function extractBillDetails(rawText: string): ExtractedBillDetails {
  const cleanText = rawText.replace(/\s+/g, " ").trim();
  const upper = cleanText.toUpperCase();

  const candidates: { amount: number; priority: number }[] = [];

  const totalPatterns = [
    /(?:GRAND\s*TOTAL|NET\s*AMOUNT|BILL\s*AMOUNT|AMOUNT\s*PAYABLE|TOTAL\s*DUE|TOTAL|PAYABLE)[\s:]*(?:RS\.?|INR|₹)?\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)/gi,
    /(?:RS\.?|INR|₹)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)\s*(?:TOTAL|AMOUNT|PAYABLE)/gi,
  ];
  for (const pattern of totalPatterns) {
    for (const match of upper.matchAll(pattern)) {
      const val = Number(match[1].replace(/,/g, ""));
      if (Number.isFinite(val) && val > 0 && val < 10_000_000) {
        candidates.push({ amount: val, priority: 10 });
      }
    }
  }

  const currencyPattern = /(?:RS\.?|INR|₹)\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)/gi;
  for (const match of upper.matchAll(currencyPattern)) {
    const val = Number(match[1].replace(/,/g, ""));
    if (Number.isFinite(val) && val > 0 && val < 10_000_000) {
      candidates.push({ amount: val, priority: 7 });
    }
  }

  const decimalPattern = /\b(\d+\.\d{2})\b/g;
  for (const match of upper.matchAll(decimalPattern)) {
    const val = Number(match[1]);
    if (Number.isFinite(val) && val > 0 && val < 10_000_000) {
      candidates.push({ amount: val, priority: 4 });
    }
  }

  candidates.sort((a, b) => b.priority - a.priority || b.amount - a.amount);
  const amount = candidates.length > 0 ? candidates[0].amount.toFixed(2) : null;

  const isoDateMatch = cleanText.match(/\b(20\d{2}-\d{2}-\d{2})\b/);
  const date = isoDateMatch ? isoDateMatch[1] : null;

  const lower = cleanText.toLowerCase();
  let category = "Other";
  if (/(grocery|supermarket|restaurant|cafe|food|dinner|lunch|coffee)/.test(lower)) {
    category = "Food";
  } else if (/(uber|ola|cab|metro|flight|fuel|petrol|travel|bus|train)/.test(lower)) {
    category = "Travel";
  } else if (/(pharmacy|hospital|clinic|medical|health|medicine)/.test(lower)) {
    category = "Health";
  } else if (/(electricity|water|internet|broadband|mobile|bill|utility)/.test(lower)) {
    category = "Utilities";
  }

  const firstLine = rawText
    .split(/\r?\n/)
    .map((line) => line.trim())
    .find((line) => line.length >= 3);

  return {
    amount,
    category,
    date,
    description: firstLine ? `Scanned bill: ${firstLine.slice(0, 80)}` : "Scanned bill",
  };
}
