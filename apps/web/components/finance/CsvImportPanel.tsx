"use client";

import { useState } from "react";
import type { ChangeEvent } from "react";
import { FileSpreadsheet, Upload } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, Input } from "../ui";
import {
  financeRequestJson,
  formatMoney,
  type CsvColumnMapping,
  type CsvImportResponse,
} from "../../lib/finance/types";

interface CsvImportPanelProps {
  onImported: () => void;
  onClose: () => void;
}

export function CsvImportPanel({ onImported, onClose }: CsvImportPanelProps) {
  const [csvContent, setCsvContent] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [pdfPassword, setPdfPassword] = useState("");
  const [fileName, setFileName] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [mapping, setMapping] = useState<CsvColumnMapping>({});
  const [preview, setPreview] = useState<CsvImportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function runPreview(
    opts: { csvText?: string; pdf?: File | null; curr: string; colMap?: CsvColumnMapping; password?: string },
  ) {
    setLoading(true);
    setError(null);
    try {
      let res: CsvImportResponse;
      if (opts.pdf) {
        const formData = new FormData();
        formData.append("file", opts.pdf);
        formData.append("currency", opts.curr.trim().toUpperCase() || "INR");
        formData.append("dry_run", "true");
        if (opts.password?.trim()) {
          formData.append("password", opts.password.trim());
        }
        const rawRes = await fetch("/api/finance/import/pdf", {
          method: "POST",
          body: formData,
          cache: "no-store",
        });
        const payload = await rawRes.json().catch(() => null);
        if (!rawRes.ok) {
          throw new Error(payload?.detail || "Could not parse PDF statement.");
        }
        res = payload as CsvImportResponse;
      } else {
        res = await financeRequestJson<CsvImportResponse>("/api/finance/import/csv", {
          method: "POST",
          body: JSON.stringify({
            csv_content: opts.csvText ?? "",
            currency: opts.curr.trim().toUpperCase() || "INR",
            dry_run: true,
            column_mapping: opts.colMap ?? null,
          }),
        });
      }
      setPreview(res);
      setMapping(res.suggested_mapping);
      if (res.errors.length > 0 && res.valid_rows === 0) {
        setError(res.errors[0]);
      } else if (res.valid_rows === 0) {
        setError("No transactions were detected in this statement.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not parse statement.");
    } finally {
      setLoading(false);
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const isPdf = file.name.toLowerCase().endsWith(".pdf") || file.type === "application/pdf";
    if (isPdf) {
      if (file.size > 15_000_000) {
        setError("PDF statement exceeds the 15 MB limit.");
        return;
      }
      setFileName(file.name);
      setPdfFile(file);
      setCsvContent("");
      await runPreview({ pdf: file, curr: currency, password: pdfPassword });
      return;
    }

    if (file.size > 5_000_000) {
      setError("CSV file exceeds the 5 MB limit.");
      return;
    }
    const text = await file.text();
    setFileName(file.name);
    setPdfFile(null);
    setCsvContent(text);
    await runPreview({ csvText: text, curr: currency });
  }

  async function handleConfirmImport() {
    if (!csvContent && !pdfFile) return;
    setLoading(true);
    setError(null);
    try {
      let res: CsvImportResponse;
      if (pdfFile) {
        const formData = new FormData();
        formData.append("file", pdfFile);
        formData.append("currency", currency.trim().toUpperCase() || "INR");
        formData.append("dry_run", "false");
        if (pdfPassword.trim()) {
          formData.append("password", pdfPassword.trim());
        }
        const rawRes = await fetch("/api/finance/import/pdf", {
          method: "POST",
          body: formData,
          cache: "no-store",
        });
        const payload = await rawRes.json().catch(() => null);
        if (!rawRes.ok) {
          throw new Error(payload?.detail || "PDF import failed.");
        }
        res = payload as CsvImportResponse;
      } else {
        res = await financeRequestJson<CsvImportResponse>("/api/finance/import/csv", {
          method: "POST",
          body: JSON.stringify({
            csv_content: csvContent,
            currency: currency.trim().toUpperCase() || "INR",
            dry_run: false,
            column_mapping: mapping,
          }),
        });
      }
      setPreview(res);
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Statement import failed.");
    } finally {
      setLoading(false);
    }
  }

  const headers = !pdfFile ? (preview?.detected_headers ?? []) : [];

  return (
    <Card title="Import Bank / UPI Statement (PDF or CSV)">
      <div style={{ display: "grid", gap: spacing.md }}>
        <p style={{ color: colors.muted, fontSize: typography.caption.fontSize }}>
          Upload a 1-year bank or UPI statement in <strong>.PDF</strong> or <strong>.CSV</strong>{" "}
          format (up to 5,000 rows). Duplicate rows are automatically skipped.
        </p>

        <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.sm, alignItems: "flex-end" }}>
          <label
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 8,
              padding: "10px 14px",
              borderRadius: radius.md,
              border: `1px solid ${colors.border}`,
              backgroundColor: colors.elevated,
              color: colors.text,
              cursor: "pointer",
              fontSize: typography.body.fontSize,
            }}
          >
            <Upload size={16} color={colors.primary} />
            <span>{fileName || "Choose .PDF or .CSV"}</span>
            <input
              accept=".pdf,.csv,application/pdf,text/csv"
              onChange={(e) => void handleFileChange(e)}
              style={{ display: "none" }}
              type="file"
            />
          </label>
          <div style={{ width: 110 }}>
            <Input
              label="Currency"
              maxLength={3}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              value={currency}
            />
          </div>
          {pdfFile && (
            <div style={{ width: 190 }}>
              <Input
                label="PDF Password (if locked)"
                onChange={(e) => setPdfPassword(e.target.value)}
                placeholder="Optional"
                type="password"
                value={pdfPassword}
              />
            </div>
          )}
          {(csvContent || pdfFile) && (
            <Button
              disabled={loading}
              onPress={() =>
                void runPreview({
                  csvText: csvContent,
                  pdf: pdfFile,
                  curr: currency,
                  colMap: mapping,
                  password: pdfPassword,
                })
              }
              size="sm"
              variant="secondary"
            >
              Re-preview
            </Button>
          )}
          <Button onPress={onClose} size="sm" variant="ghost">
            Close
          </Button>
        </div>

        {error && (
          <div style={{ color: colors.error, fontSize: typography.body.fontSize }}>{error}</div>
        )}

        {headers.length > 0 && (
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: spacing.sm,
            }}
          >
            {(
              [
                ["date_column", "Date column"],
                ["description_column", "Description / Narration"],
                ["amount_column", "Amount (single)"],
                ["debit_column", "Debit / Withdrawal"],
                ["credit_column", "Credit / Deposit"],
                ["type_column", "Type (CR/DR)"],
              ] as const
            ).map(([field, label]) => (
              <label
                key={field}
                style={{ display: "grid", gap: 4, fontSize: typography.caption.fontSize, color: colors.muted }}
              >
                {label}
                <select
                  onChange={(e) =>
                    setMapping((prev) => ({ ...prev, [field]: e.target.value || null }))
                  }
                  style={{
                    backgroundColor: colors.elevated,
                    color: colors.text,
                    border: `1px solid ${colors.border}`,
                    borderRadius: radius.md,
                    padding: "8px 10px",
                  }}
                  value={mapping[field] ?? ""}
                >
                  <option value="">(None / Auto)</option>
                  {headers.map((h) => (
                    <option key={h} value={h}>
                      {h}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
        )}

        {preview && (
          <div style={{ display: "grid", gap: spacing.sm }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: spacing.xs, alignItems: "center" }}>
              <FileSpreadsheet size={16} color={colors.accent} />
              <Badge variant="info">{`Total: ${preview.total_rows}`}</Badge>
              <Badge variant="success">{`Valid: ${preview.valid_rows}`}</Badge>
              <Badge variant="warning">{`Duplicates: ${preview.skipped_duplicates}`}</Badge>
              {preview.status === "completed" ? (
                <Badge variant="success">{`Imported: ${preview.imported_rows}`}</Badge>
              ) : null}
              <span style={{ color: colors.muted, fontSize: typography.caption.fontSize }}>
                {`Income ${formatMoney(preview.total_income, currency)} · Expense ${formatMoney(preview.total_expense, currency)}`}
              </span>
            </div>

            {preview.preview_rows.length > 0 && (
              <div
                style={{
                  maxHeight: 240,
                  overflowY: "auto",
                  border: `1px solid ${colors.border}`,
                  borderRadius: radius.md,
                }}
              >
                {preview.preview_rows.slice(0, 10).map((r) => (
                  <div
                    key={r.source_record_key}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      gap: spacing.sm,
                      padding: "8px 12px",
                      borderBottom: `1px solid ${colors.border}`,
                      fontSize: typography.caption.fontSize,
                      opacity: r.is_duplicate ? 0.55 : 1,
                    }}
                  >
                    <span style={{ color: colors.text }}>
                      {r.occurred_at.slice(0, 10)} · {r.description} ({r.category_name})
                      {r.is_duplicate ? " [Duplicate]" : ""}
                    </span>
                    <span
                      style={{
                        color: r.type === "income" ? colors.success : colors.error,
                        fontWeight: 600,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {r.type === "income" ? "+" : "-"}
                      {formatMoney(r.amount, r.currency)}
                    </span>
                  </div>
                ))}
              </div>
            )}

            {preview.status === "dry_run" && preview.valid_rows > preview.skipped_duplicates && (
              <Button disabled={loading} onPress={() => void handleConfirmImport()}>
                {loading
                  ? "Importing..."
                  : `Import ${preview.valid_rows - preview.skipped_duplicates} Transactions`}
              </Button>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
