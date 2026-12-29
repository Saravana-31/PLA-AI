import test from "node:test";
import assert from "node:assert/strict";
import { extractBillDetails } from "../bill-ocr.ts";

test("extracts Indian GST receipt details and ignores GSTIN, phone, and invoice numbers", () => {
  const receipt = `
    SRI MURUGAN SUPERMARKET
    GSTIN: 33ABCDE1234F1Z5
    Phone: +91 9876543210
    Bill No: INV-987654
    Date: 20/12/2026
    Subtotal: Rs. 1,000.00
    CGST 9%: 90.00
    SGST 9%: 90.00
    GRAND TOTAL: ₹1,180.00
  `;
  const result = extractBillDetails(receipt);
  assert.equal(result.merchant, "SRI MURUGAN SUPERMARKET");
  assert.equal(result.currency, "INR");
  assert.equal(result.date, "2026-12-20");
  assert.equal(result.subtotal, "1000.00");
  assert.equal(result.taxAmount, "180.00");
  assert.equal(result.amount, "1180.00");
  assert.equal(result.category, "Food");
  assert.ok(result.extractedFields.includes("amount"));
  assert.ok(result.inferredFields.includes("category"));
});

test("recognizes DD MMM YYYY date and flags ambiguous totals when multiple candidates tie", () => {
  const receipt = `
    Metro Cab Services
    Date: 05 Jan 2027
    Fare Rs. 320.00
    Toll Rs. 60.00
  `;
  const result = extractBillDetails(receipt);
  assert.equal(result.date, "2027-01-05");
  assert.equal(result.category, "Travel");
  assert.equal(result.hasAmbiguousTotals, true);
  assert.ok(result.amountCandidates.length >= 2);
});

test("handles empty or unreadable OCR text without inventing values", () => {
  const result = extractBillDetails("   \n  ");
  assert.equal(result.amount, null);
  assert.equal(result.date, null);
  assert.equal(result.merchant, null);
  assert.equal(result.amountCandidates.length, 0);
});
