export interface OcrRecognitionResult {
  text: string;
}

interface MlKitRecognizer {
  recognize: (uri: string) => Promise<{ text?: string } | null>;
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

  let result: { text?: string } | null;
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

  const text = (result?.text ?? "").trim();
  if (!text) {
    throw new Error(
      "No readable text was detected. Ensure the receipt is well-lit, sharp, and try again.",
    );
  }

  return { text };
}
