import { useState } from "react";
import { Image, Pressable, StyleSheet, Text, View } from "react-native";
import * as DocumentPicker from "expo-document-picker";
import * as ImagePicker from "expo-image-picker";
import { Camera, FileText, Image as ImageIcon, RefreshCw, Trash2 } from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, GlassPanel, LoadingIndicator, Textarea } from "../ui";
import { extractBillDetails, type ExtractedBillDetails } from "../../lib/bill-ocr";
import { extractBillFromFile } from "../../lib/finance-api";
import { recognizeTextFromImage } from "../../lib/ocr-engine";

interface BillScannerPanelProps {
  token: string;
  onApplyExtracted: (details: ExtractedBillDetails, selectedAmount: string | null) => void;
  onClose: () => void;
}

const MAX_IMAGE_BYTES = 12 * 1024 * 1024;
const ALLOWED_IMAGE_EXTS = /\.(jpe?g|png|webp)$/i;

export function BillScannerPanel({
  token,
  onApplyExtracted,
  onClose,
}: BillScannerPanelProps) {
  const [imageUri, setImageUri] = useState<string | null>(null);
  const [rawText, setRawText] = useState("");
  const [scanning, setScanning] = useState(false);
  const [scanStatus, setScanStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [parsed, setParsed] = useState<ExtractedBillDetails | null>(null);
  const [selectedAmount, setSelectedAmount] = useState<string | null>(null);

  const runOcrOnImage = async (uri: string) => {
    setScanning(true);
    setError(null);
    setScanStatus("Running on-device ML Kit text recognition...");
    try {
      const { text } = await recognizeTextFromImage(uri);
      setRawText(text);
      const details = extractBillDetails(text);
      setParsed(details);
      setSelectedAmount(details.amount);
      setScanStatus(null);
    } catch (err) {
      setParsed(null);
      setScanStatus(null);
      setError(err instanceof Error ? err.message : "OCR failed on this image.");
    } finally {
      setScanning(false);
    }
  };

  const handleCameraCapture = async () => {
    setError(null);
    const permission = await ImagePicker.requestCameraPermissionsAsync();
    if (!permission.granted) {
      setError("Camera permission is required to capture receipt photos.");
      return;
    }
    const result = await ImagePicker.launchCameraAsync({
      mediaTypes: ["images"],
      quality: 0.85,
      allowsEditing: false,
    });
    if (result.canceled || !result.assets.length) return;
    const asset = result.assets[0];
    if (asset.fileSize && asset.fileSize > MAX_IMAGE_BYTES) {
      setError("Captured image is too large (> 12 MB).");
      return;
    }
    setImageUri(asset.uri);
    await runOcrOnImage(asset.uri);
  };

  const handleGalleryPick = async () => {
    setError(null);
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      setError("Gallery permission is required to select receipt images.");
      return;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      quality: 0.85,
      allowsEditing: false,
    });
    if (result.canceled || !result.assets.length) return;
    const asset = result.assets[0];
    if (asset.fileName && !ALLOWED_IMAGE_EXTS.test(asset.fileName)) {
      setError("Unsupported image format. Choose a JPEG, PNG, or WebP receipt image.");
      return;
    }
    if (asset.fileSize && asset.fileSize > MAX_IMAGE_BYTES) {
      setError("Selected image exceeds 12 MB limit.");
      return;
    }
    setImageUri(asset.uri);
    await runOcrOnImage(asset.uri);
  };

  const handlePickPdfOrTxt = async () => {
    setError(null);
    try {
      const picked = await DocumentPicker.getDocumentAsync({
        type: ["application/pdf", "text/plain"],
        copyToCacheDirectory: true,
      });
      if (picked.canceled || !picked.assets.length) return;
      const asset = picked.assets[0];
      setScanning(true);
      setScanStatus("Extracting text from bill document...");
      const res = await extractBillFromFile(token, {
        uri: asset.uri,
        name: asset.name,
        type: asset.mimeType || "application/octet-stream",
      });
      setImageUri(null);
      setRawText(res.extracted_text);
      const details = extractBillDetails(res.extracted_text);
      setParsed(details);
      setSelectedAmount(details.amount);
      setScanStatus(null);
    } catch (err) {
      setScanStatus(null);
      setError(err instanceof Error ? err.message : "Could not extract text from document.");
    } finally {
      setScanning(false);
    }
  };

  const handleParseManualText = () => {
    setError(null);
    if (!rawText.trim()) {
      setError("Paste receipt text or scan a receipt image/PDF first.");
      return;
    }
    const details = extractBillDetails(rawText);
    setParsed(details);
    setSelectedAmount(details.amount);
  };

  return (
    <GlassPanel variant="highlight">
      <View style={styles.headerRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>Scan Bill (On-Device OCR & PDF/TXT)</Text>
          <Text style={styles.subtitle}>
            Recognizes text on-device via Google ML Kit. Review before saving.
          </Text>
        </View>
        <Button onPress={onClose} size="sm" variant="ghost">
          Close
        </Button>
      </View>

      <View style={styles.actionsRow}>
        <Button
          disabled={scanning}
          leadingIcon={<Camera color={colors.text} size={15} />}
          onPress={() => void handleCameraCapture()}
          size="sm"
        >
          Camera
        </Button>
        <Button
          disabled={scanning}
          leadingIcon={<ImageIcon color={colors.text} size={15} />}
          onPress={() => void handleGalleryPick()}
          size="sm"
          variant="secondary"
        >
          Gallery
        </Button>
        <Button
          disabled={scanning}
          leadingIcon={<FileText color={colors.secondary} size={15} />}
          onPress={() => void handlePickPdfOrTxt()}
          size="sm"
          variant="outline"
        >
          PDF / TXT
        </Button>
      </View>

      {imageUri && (
        <View style={styles.previewBox}>
          <Image resizeMode="contain" source={{ uri: imageUri }} style={styles.previewImage} />
          <View style={styles.actionsRow}>
            <Button
              disabled={scanning}
              leadingIcon={<RefreshCw color={colors.text} size={14} />}
              onPress={() => void runOcrOnImage(imageUri)}
              size="sm"
              variant="secondary"
            >
              Retry OCR
            </Button>
            <Button
              disabled={scanning}
              leadingIcon={<Trash2 color={colors.secondary} size={14} />}
              onPress={() => {
                setImageUri(null);
                setParsed(null);
                setError(null);
              }}
              size="sm"
              variant="outline"
            >
              Remove
            </Button>
          </View>
        </View>
      )}

      {scanning && <LoadingIndicator label={scanStatus || "Scanning bill..."} />}

      {error && <Text style={styles.errorText}>{error}</Text>}

      <Textarea
        label="Recognized / Receipt Text"
        onChangeText={setRawText}
        placeholder="Recognized text appears here, or paste receipt text..."
        value={rawText}
      />

      {!scanning && rawText.trim().length > 0 && (
        <Button onPress={handleParseManualText} size="sm" variant="secondary">
          Re-parse Text
        </Button>
      )}

      {parsed && (
        <View style={styles.resultsBox}>
          <View style={styles.headerRow}>
            <Text style={styles.sectionTitle}>Extraction Preview</Text>
            <Badge variant={parsed.hasAmbiguousTotals ? "warning" : "success"}>
              {parsed.hasAmbiguousTotals ? "Confirm total" : "Ready for review"}
            </Badge>
          </View>

          <Text style={styles.metaText}>
            Extracted: {parsed.extractedFields.join(", ") || "none"} · Inferred:{" "}
            {parsed.inferredFields.join(", ")}
          </Text>

          {parsed.merchant && <Text style={styles.fieldLine}>Merchant: {parsed.merchant}</Text>}
          {parsed.date && <Text style={styles.fieldLine}>Date: {parsed.date}</Text>}
          {parsed.subtotal && (
            <Text style={styles.fieldLine}>
              Subtotal: {parsed.currency} {parsed.subtotal}
            </Text>
          )}
          {parsed.taxAmount && (
            <Text style={styles.fieldLine}>
              Tax/GST: {parsed.currency} {parsed.taxAmount}
            </Text>
          )}
          <Text style={styles.fieldLine}>Suggested Category (inferred): {parsed.category}</Text>

          {parsed.amountCandidates.length > 0 && (
            <View style={{ gap: spacing.xs, marginTop: spacing.xs }}>
              <Text style={styles.metaText}>
                {parsed.amountCandidates.length > 1
                  ? "Select total amount:"
                  : "Detected total amount:"}
              </Text>
              <View style={styles.actionsRow}>
                {parsed.amountCandidates.map((cand) => {
                  const active = selectedAmount === cand.amount;
                  return (
                    <Pressable
                      key={`${cand.label}-${cand.amount}`}
                      onPress={() => setSelectedAmount(cand.amount)}
                      style={[styles.candidateChip, active && styles.candidateChipActive]}
                    >
                      <Text style={styles.candidateText}>
                        {parsed.currency} {cand.amount} ({cand.label})
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            </View>
          )}

          <Button
            onPress={() => onApplyExtracted(parsed, selectedAmount)}
            size="sm"
          >
            Prefill Transaction Form
          </Button>
        </View>
      )}
    </GlassPanel>
  );
}

const styles = StyleSheet.create({
  headerRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    gap: spacing.sm,
  },
  title: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  subtitle: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    marginTop: 2,
  },
  actionsRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: spacing.xs,
    marginTop: spacing.sm,
  },
  previewBox: {
    gap: spacing.xs,
    marginTop: spacing.sm,
    backgroundColor: "rgba(8, 8, 16, 0.55)",
    borderRadius: radius.md,
    padding: spacing.sm,
  },
  previewImage: {
    width: "100%",
    height: 180,
    borderRadius: radius.sm,
  },
  resultsBox: {
    marginTop: spacing.sm,
    padding: spacing.sm,
    borderRadius: radius.md,
    backgroundColor: "rgba(24, 24, 39, 0.72)",
    borderWidth: 1,
    borderColor: colors.border,
    gap: spacing.xs,
  },
  sectionTitle: {
    color: colors.text,
    fontWeight: "600",
    fontSize: typography.body.fontSize,
  },
  fieldLine: {
    color: colors.text,
    fontSize: typography.caption.fontSize,
  },
  metaText: {
    color: colors.muted,
    fontSize: typography.caption.fontSize,
  },
  candidateChip: {
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.elevated,
  },
  candidateChipActive: {
    borderColor: colors.primary,
    backgroundColor: "rgba(139, 92, 246, 0.22)",
  },
  candidateText: {
    color: colors.text,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  errorText: {
    color: colors.error,
    fontSize: typography.caption.fontSize,
    marginTop: spacing.xs,
  },
});
