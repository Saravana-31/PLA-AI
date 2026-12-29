export interface OcrRecognitionResult {
  text: string;
}

interface MlKitFrame {
  top: number;
  left: number;
  width?: number;
  height?: number;
}

interface MlKitLine {
  text?: string;
  frame?: MlKitFrame;
}

interface MlKitBlock {
  text?: string;
  frame?: MlKitFrame;
  lines?: MlKitLine[];
}

interface MlKitResult {
  text?: string;
  blocks?: MlKitBlock[];
}

interface MlKitRecognizer {
  recognize: (uri: string) => Promise<MlKitResult | null>;
}

/**
 * Reconstruct reading-order lines from ML Kit bounding boxes so multi-column
 * receipts (e.g. "GRAND TOTAL" on the left, "588.00" on the right) stay on the same line.
 */
export function reconstructLinesFromMlKitResult(result: MlKitResult): string {
  const positionedLines: { text: string; top: number; left: number; height: number }[] = [];

  for (const block of result.blocks ?? []) {
    for (const line of block.lines ?? []) {
      const text = (line.text ?? "").trim();
      if (!text || !line.frame || typeof line.frame.top !== "number" || typeof line.frame.left !== "number") {
        continue;
      }
      positionedLines.push({
        text,
        top: line.frame.top,
        left: line.frame.left,
        height: typeof line.frame.height === "number" && line.frame.height > 0 ? line.frame.height : 24,
      });
    }
  }

  if (positionedLines.length < 2) {
    return (result.text ?? "").trim();
  }

  positionedLines.sort((a, b) => a.top - b.top || a.left - b.left);

  const heights = positionedLines.map((l) => l.height).sort((a, b) => a - b);
  const medianHeight = heights[Math.floor(heights.length / 2)] || 24;
  const rowTolerance = Math.max(12, medianHeight * 0.65);

  const rows: typeof positionedLines[] = [];
  for (const item of positionedLines) {
    const lastRow = rows[rows.length - 1];
    if (lastRow && Math.abs(item.top - lastRow[0].top) <= rowTolerance) {
      lastRow.push(item);
    } else {
      rows.push([item]);
    }
  }

  return rows
    .map((row) =>
      row
        .sort((a, b) => a.left - b.left)
        .map((item) => item.text)
        .join(" "),
    )
    .join("\n")
    .trim();
}

export async function recognizeTextFromImage(imageUri: string): Promise<OcrRecognitionResult> {
  if (!imageUri || !imageUri.trim()) {
    throw new Error("A valid image URI is required for OCR.");
  }

  let recognizer: MlKitRecognizer | null = null;

  try {
    const mod = await import("@react-native-ml-kit/text-recognition");
    const candidate = (mod.default ?? mod) as unknown;
    if (
      candidate &&
      typeof candidate === "object" &&
      "recognize" in candidate &&
      typeof (candidate as MlKitRecognizer).recognize === "function"
    ) {
      recognizer = candidate as MlKitRecognizer;
    }
  } catch (error) {
    throw new Error(
      "On-device ML Kit OCR requires an Android development build (not supported in Expo Go).",
      { cause: error },
    );
  }

  if (!recognizer) {
    throw new Error(
      "On-device ML Kit OCR native module is unavailable in this runtime. Use a development build or paste/upload PDF/TXT.",
    );
  }

  let result: MlKitResult | null;
  try {
    result = await recognizer.recognize(imageUri);
  } catch (error) {
    const msg = error instanceof Error ? error.message : "OCR recognition failed.";
    if (/linked|native|null|undefined/i.test(msg)) {
      throw new Error(
        "On-device ML Kit OCR native module is not linked in this client. Build a custom Android dev client.",
        { cause: error },
      );
    }
    throw new Error(`Could not read text from image: ${msg}`, { cause: error });
  }

  const text = result ? reconstructLinesFromMlKitResult(result) : "";
  if (!text) {
    throw new Error(
      "No readable text was detected. Ensure the receipt is well-lit, sharp, and try again.",
    );
  }

  return { text };
}
