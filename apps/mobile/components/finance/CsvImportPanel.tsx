import { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import * as DocumentPicker from "expo-document-picker";
import { FileSpreadsheet, Upload } from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, Input, LoadingIndicator } from "../ui";
import {
  formatMoney,
  importCsvStatement,
  importPdfStatement,
  type CsvColumnMapping,
  type CsvImportResponse,
} from "../../lib/finance-api";

interface CsvImportPanelProps {
  token: string;
  onImported: () => void;
  onClose: () => void;
}

export function CsvImportPanel({ token, onImported, onClose }: CsvImportPanelProps) {
  const [csvContent, setCsvContent] = useState("");
  const [pdfAsset, setPdfAsset] = useState<{ uri: string; name: string; type: string } | null>(null);
  const [pdfPassword, setPdfPassword] = useState("");
  const [fileName, setFileName] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [mapping, setMapping] = useState<CsvColumnMapping>({});
  const [preview, setPreview] = useState<CsvImportResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runPreview = async (opts: {
    csvText?: string;
    pdf?: { uri: string; name: string; type: string } | null;
    curr: string;
    colMap?: CsvColumnMapping;
    password?: string;
  }) => {
    setLoading(true);
    setError(null);
    try {
      const res = opts.pdf
        ? await importPdfStatement(token, opts.pdf, {
            currency: opts.curr,
            dry_run: true,
            password: opts.password,
          })
        : await importCsvStatement(token, {
            csv_content: opts.csvText ?? "",
            currency: opts.curr.trim().toUpperCase() || "INR",
            dry_run: true,
            column_mapping: opts.colMap ?? null,
          });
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
  };

  const handlePickStatement = async () => {
    try {
      const picked = await DocumentPicker.getDocumentAsync({
        type: ["application/pdf", "text/csv", "text/comma-separated-values", "*/*"],
        copyToCacheDirectory: true,
      });
      if (picked.canceled || !picked.assets.length) return;
      const asset = picked.assets[0];
      const name = asset.name || "statement";
      const isPdf = name.toLowerCase().endsWith(".pdf") || asset.mimeType === "application/pdf";

      if (isPdf) {
        if (typeof asset.size === "number" && asset.size > 15_000_000) {
          setError("PDF statement exceeds the 15 MB limit.");
          return;
        }
        const pdfObj = { uri: asset.uri, name, type: "application/pdf" };
        setFileName(name);
        setPdfAsset(pdfObj);
        setCsvContent("");
        await runPreview({ pdf: pdfObj, curr: currency, password: pdfPassword });
        return;
      }

      if (typeof asset.size === "number" && asset.size > 5_000_000) {
        setError("CSV file exceeds the 5 MB limit.");
        return;
      }
      const response = await fetch(asset.uri);
      const text = await response.text();
      setFileName(name);
      setPdfAsset(null);
      setCsvContent(text);
      await runPreview({ csvText: text, curr: currency });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not read statement file.");
    }
  };

  const handleConfirmImport = async () => {
    if (!csvContent && !pdfAsset) return;
    setLoading(true);
    setError(null);
    try {
      const res = pdfAsset
        ? await importPdfStatement(token, pdfAsset, {
            currency,
            dry_run: false,
            password: pdfPassword,
          })
        : await importCsvStatement(token, {
            csv_content: csvContent,
            currency: currency.trim().toUpperCase() || "INR",
            dry_run: false,
            column_mapping: mapping,
          });
      setPreview(res);
      onImported();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Statement import failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Card title="Import Bank / UPI Statement (PDF or CSV)">
      <View style={styles.container}>
        <Text style={styles.hint}>
          Pick a 1-year bank or UPI statement in .PDF or .CSV format (up to 5,000 rows). Duplicates
          are automatically skipped.
        </Text>

        <View style={styles.rowWrap}>
          <Button
            disabled={loading}
            leadingIcon={<Upload color={colors.text} size={14} />}
            onPress={() => void handlePickStatement()}
            size="sm"
            variant="secondary"
          >
            {fileName || "Choose .PDF or .CSV"}
          </Button>
          {pdfAsset || csvContent ? (
            <Button
              disabled={loading}
              onPress={() =>
                void runPreview({
                  csvText: csvContent,
                  pdf: pdfAsset,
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
          ) : null}
          <Button onPress={onClose} size="sm" variant="ghost">
            Close
          </Button>
        </View>

        <Input
          label="Currency"
          maxLength={3}
          onChangeText={(v) => setCurrency(v.toUpperCase())}
          value={currency}
        />

        {pdfAsset ? (
          <Input
            label="PDF Password (if locked)"
            onChangeText={setPdfPassword}
            placeholder="Optional"
            value={pdfPassword}
          />
        ) : null}

        {loading ? <LoadingIndicator label="Processing statement" size="sm" /> : null}
        {error ? <Text style={styles.error}>{error}</Text> : null}

        {preview ? (
          <View style={styles.previewBox}>
            <View style={styles.rowWrap}>
              <FileSpreadsheet color={colors.accent} size={16} />
              <Badge variant="info">{`Total: ${preview.total_rows}`}</Badge>
              <Badge variant="success">{`Valid: ${preview.valid_rows}`}</Badge>
              <Badge variant="warning">{`Dup: ${preview.skipped_duplicates}`}</Badge>
              {preview.status === "completed" ? (
                <Badge variant="success">{`Imported: ${preview.imported_rows}`}</Badge>
              ) : null}
            </View>
            <Text style={styles.hint}>
              {`Income ${formatMoney(preview.total_income, currency)} · Expense ${formatMoney(preview.total_expense, currency)}`}
            </Text>

            <ScrollView style={styles.previewScroll}>
              {preview.preview_rows.slice(0, 10).map((r) => (
                <View key={r.source_record_key} style={styles.previewRow}>
                  <Text numberOfLines={1} style={styles.previewDesc}>
                    {`${r.occurred_at.slice(0, 10)} · ${r.description} (${r.category_name})`}
                    {r.is_duplicate ? " [Dup]" : ""}
                  </Text>
                  <Text
                    style={[
                      styles.previewAmt,
                      { color: r.type === "income" ? colors.success : colors.error },
                    ]}
                  >
                    {`${r.type === "income" ? "+" : "-"}${formatMoney(r.amount, r.currency)}`}
                  </Text>
                </View>
              ))}
            </ScrollView>

            {preview.status === "dry_run" && preview.valid_rows > preview.skipped_duplicates ? (
              <Button disabled={loading} onPress={() => void handleConfirmImport()}>
                {loading
                  ? "Importing..."
                  : `Import ${preview.valid_rows - preview.skipped_duplicates} Transactions`}
              </Button>
            ) : null}
          </View>
        ) : null}
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  container: { gap: spacing.sm },
  hint: { color: colors.muted, fontSize: typography.caption.fontSize },
  rowWrap: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: spacing.xs },
  error: { color: colors.error, fontSize: typography.caption.fontSize },
  previewBox: { gap: spacing.sm },
  previewScroll: {
    maxHeight: 200,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
  },
  previewRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: spacing.xs,
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  previewDesc: { flex: 1, color: colors.text, fontSize: typography.caption.fontSize },
  previewAmt: { fontSize: typography.caption.fontSize, fontWeight: "600" },
});
