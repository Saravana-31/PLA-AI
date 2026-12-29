import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, StyleSheet, Text, View } from "react-native";
import * as DocumentPicker from "expo-document-picker";
import { useFocusEffect, useLocalSearchParams } from "expo-router";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock3,
  FileText,
  RefreshCw,
  Trash2,
} from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../../components/ui";
import { PageContainer } from "../../components/layout/PageContainer";
import { PageHeading } from "../../components/layout/PageHeading";

interface DocumentRecord {
  id: string;
  filename: string;
  mime_type: "application/pdf" | "text/plain";
  file_size: number;
  status: "uploaded" | "processing" | "completed" | "failed";
  total_pages: number | null;
  total_chunks: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

interface DocumentListResponse {
  items: DocumentRecord[];
}

interface DocumentUploadResponse {
  document: DocumentRecord;
  duplicate: boolean;
}

interface NativeFilePart {
  uri: string;
  name: string;
  type: string;
}

function uploadWithProgress(
  file: NativeFilePart,
  accessToken: string,
  onProgress: (progress: number) => void,
): Promise<DocumentUploadResponse> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    const nativeFormData = formData as FormData & {
      append(name: string, value: NativeFilePart): void;
    };
    nativeFormData.append("file", file);

    const request = new XMLHttpRequest();
    request.open("POST", `${getApiBaseUrl()}/api/v1/documents/upload`);
    request.setRequestHeader("Authorization", `Bearer ${accessToken}`);
    request.timeout = 120_000;
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };
    request.onerror = () => reject(new Error("Upload failed. Check your connection."));
    request.ontimeout = () =>
      reject(new Error("Upload timed out. Check your network and try again."));
    request.onload = () => {
      let payload: DocumentUploadResponse | { detail?: string };
      try {
        payload = JSON.parse(request.responseText) as DocumentUploadResponse | { detail?: string };
      } catch {
        reject(new Error("Document service returned an invalid response."));
        return;
      }
      if (request.status < 200 || request.status >= 300) {
        reject(
          new Error("detail" in payload ? (payload.detail ?? "Upload failed.") : "Upload failed."),
        );
        return;
      }
      if (!("document" in payload)) {
        reject(new Error("Document service returned an invalid response."));
        return;
      }
      resolve(payload);
    };
    request.send(formData);
  });
}

const MAX_FILE_SIZE = 15 * 1024 * 1024;
const POLL_INTERVAL_MS = 4000;

function getApiBaseUrl() {
  const value = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (!value) {
    throw new Error("Document API is not configured. Set EXPO_PUBLIC_API_BASE_URL and restart.");
  }
  return value.replace(/\/+$/, "");
}

async function apiRequest<T>(path: string, accessToken: string, init?: RequestInit): Promise<T> {
  let response: Response;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15_000);
  try {
    response = await fetch(`${getApiBaseUrl()}/api/v1/documents${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        Authorization: `Bearer ${accessToken}`,
        ...init?.headers,
      },
    });
  } catch {
    if (controller.signal.aborted) {
      throw new Error("Document request timed out. Check backend and phone network access.");
    }
    throw new Error("Document service is unavailable. Check backend and phone network access.");
  } finally {
    clearTimeout(timeout);
  }
  const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload
        ? (payload.detail ?? "Document request failed.")
        : "Document request failed.",
    );
  }
  return payload as T;
}

function getStatusVariant(status: DocumentRecord["status"]) {
  if (status === "completed") return "success";
  if (status === "failed") return "error";
  if (status === "processing") return "info";
  return "warning";
}

function formatBytes(bytes: number) {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} KB`
    : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export default function DocumentsScreen() {
  const { session } = useAuth();
  const params = useLocalSearchParams<{ documentId?: string; page?: string }>();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const documentsRef = useRef(documents);
  const [selectedDocumentId, setSelectedDocumentId] = useState("");
  const [citedPage, setCitedPage] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [docPage, setDocPage] = useState(1);
  const DOCS_PER_PAGE = 5;
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [deletingId, setDeletingId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadDocuments = useCallback(
    async (showLoading = false) => {
      if (!session?.access_token) {
        setError("Sign in again to view your documents.");
        setLoading(false);
        return;
      }
      if (showLoading) setLoading(true);
      try {
        const result = await apiRequest<DocumentListResponse>("", session.access_token);
        setDocuments(result.items);
        setError("");
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Documents could not be loaded.");
      } finally {
        setLoading(false);
      }
    },
    [session?.access_token],
  );

  useEffect(() => {
    documentsRef.current = documents;
  }, [documents]);

  useEffect(() => {
    if (loading) return;
    const targetId = typeof params.documentId === "string" ? params.documentId.trim() : "";
    const parsedPage =
      typeof params.page === "string" ? Number.parseInt(params.page, 10) : Number.NaN;
    const validPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage : null;
    if (!targetId) {
      setCitedPage(null);
      return;
    }
    const matched = documents.find((document) => document.id === targetId);
    if (matched) {
      setSelectedDocumentId(matched.id);
      setCitedPage(validPage);
      const idx = documents.findIndex((d) => d.id === matched.id);
      if (idx >= 0) {
        setDocPage(Math.floor(idx / DOCS_PER_PAGE) + 1);
      }
    } else if (!error) {
      setCitedPage(null);
      setNotice("The referenced document could not be found in your library.");
    }
  }, [documents, loading, error, params.documentId, params.page]);

  useFocusEffect(
    useCallback(() => {
      void loadDocuments(true);
      const timer = setInterval(() => {
        if (
          documentsRef.current.some((document) =>
            ["uploaded", "processing"].includes(document.status),
          )
        ) {
          void loadDocuments();
        }
      }, POLL_INTERVAL_MS);
      return () => clearInterval(timer);
    }, [loadDocuments]),
  );

  async function pickAndUpload() {
    if (!session?.access_token) {
      setError("Sign in again to upload a document.");
      return;
    }
    setError("");
    setNotice("");
    try {
      const selection = await DocumentPicker.getDocumentAsync({
        type: ["application/pdf", "text/plain"],
        copyToCacheDirectory: true,
        multiple: false,
      });
      if (selection.canceled) return;
      const file = selection.assets[0];
      const extension = file.name.split(".").pop()?.toLowerCase();
      if (!["pdf", "txt"].includes(extension ?? "")) {
        setError("Choose a PDF or TXT file.");
        return;
      }
      if (file.size === 0 || (file.size !== undefined && file.size > MAX_FILE_SIZE)) {
        setError(
          file.size === 0 ? "The selected file is empty." : "Files must be 15 MB or smaller.",
        );
        return;
      }

      setUploading(true);
      setUploadProgress(0);
      const result = await uploadWithProgress(
        {
          uri: file.uri,
          name: file.name,
          type: file.mimeType ?? (extension === "pdf" ? "application/pdf" : "text/plain"),
        },
        session.access_token,
        setUploadProgress,
      );
      setNotice(
        result.duplicate
          ? "This file is already in your document library."
          : "Upload complete. Document processing has started.",
      );
      await loadDocuments();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Document upload failed.");
    } finally {
      setUploading(false);
      setUploadProgress(0);
    }
  }

  function confirmDelete(document: DocumentRecord) {
    Alert.alert("Delete document?", `Delete "${document.filename}" and all extracted content?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => void deleteDocument(document),
      },
    ]);
  }

  async function deleteDocument(document: DocumentRecord) {
    if (!session?.access_token) return;
    setDeletingId(document.id);
    setError("");
    setNotice("");
    try {
      await apiRequest<void>(`/${document.id}`, session.access_token, { method: "DELETE" });
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setSelectedDocumentId("");
      setNotice("Document and its extracted content were deleted.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Document could not be deleted.");
    } finally {
      setDeletingId("");
    }
  }

  const filteredDocuments = documents.filter((doc) => {
    const q = searchQuery.trim().toLowerCase();
    return !q || doc.filename.toLowerCase().includes(q) || doc.status.toLowerCase().includes(q);
  });
  const totalDocPages = Math.max(1, Math.ceil(filteredDocuments.length / DOCS_PER_PAGE));
  const safeDocPage = Math.min(docPage, totalDocPages);
  const pagedDocuments = filteredDocuments.slice(
    (safeDocPage - 1) * DOCS_PER_PAGE,
    safeDocPage * DOCS_PER_PAGE,
  );

  useEffect(() => {
    if (docPage > totalDocPages) {
      setDocPage(totalDocPages);
    }
  }, [docPage, totalDocPages]);

  return (
    <PageContainer>
      <PageHeading
        title="Documents"
        description="Upload private PDF and TXT files to your personal knowledge base."
      />
      <Card>
        <Text style={styles.uploadHelp}>
          Select a PDF or UTF-8 TXT document. Files up to 15 MB are supported.
        </Text>
        <Button
          accessibilityLabel={uploading ? "Uploading document" : "Choose a PDF or TXT document"}
          disabled={uploading}
          leadingIcon={<FileText color={colors.background} size={18} />}
          loading={uploading}
          onPress={() => void pickAndUpload()}
        >
          {uploading ? "Uploading document" : "Choose document"}
        </Button>
        {uploading ? (
          <View style={styles.progressSection}>
            <View
              accessibilityLabel={`Upload progress ${uploadProgress}%`}
              accessibilityRole="progressbar"
              accessibilityValue={{ min: 0, max: 100, now: uploadProgress }}
              style={styles.progressTrack}
            >
              <View style={[styles.progressFill, { width: `${uploadProgress}%` }]} />
            </View>
            <Text style={styles.meta}>{uploadProgress}%</Text>
          </View>
        ) : null}
      </Card>

      {error ? (
        <View accessibilityRole="alert" style={styles.message}>
          <AlertCircle color={colors.error} size={18} />
          <Text style={styles.error}>{error}</Text>
        </View>
      ) : null}
      {notice ? (
        <Text accessibilityRole="alert" style={styles.success}>
          {notice}
        </Text>
      ) : null}

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading your documents" />
        </Card>
      ) : documents.length === 0 && error ? (
        <Card>
          <EmptyState
            description="Check the backend connection, then refresh to try again."
            icon={<AlertCircle color={colors.error} size={25} />}
            title="Documents unavailable"
          />
        </Card>
      ) : documents.length === 0 ? (
        <Card>
          <EmptyState
            description="Uploaded PDF and TXT files will appear here after you add them."
            icon={<FileText color={colors.primary} size={25} />}
            title="No documents yet"
          />
        </Card>
      ) : (
        <View style={styles.list}>
          <Input
            label="Search library"
            onChangeText={(v) => {
              setSearchQuery(v);
              setDocPage(1);
            }}
            placeholder="Filter by filename or status..."
            value={searchQuery}
          />
          <View style={styles.folioBar}>
            <View style={styles.folioLabelRow}>
              <BookOpen color={colors.accent} size={16} />
              <Text style={styles.folioText}>{`Page ${safeDocPage} of ${totalDocPages}`}</Text>
            </View>
            <Text style={styles.meta}>{`${filteredDocuments.length} docs`}</Text>
          </View>
          {pagedDocuments.length === 0 ? (
            <Card>
              <EmptyState
                description="Try a different filename or clear your search filter."
                icon={<FileText color={colors.primary} size={25} />}
                title="No matching documents"
              />
            </Card>
          ) : (
            pagedDocuments.map((document) => {
            const expanded = selectedDocumentId === document.id;
            return (
              <Card key={document.id}>
                <View style={styles.documentHeading}>
                  <FileText color={colors.secondary} size={20} />
                  <View style={styles.documentTitle}>
                    <Text style={styles.filename}>{document.filename}</Text>
                    <Text style={styles.meta}>
                      {formatBytes(document.file_size)}
                      {document.status === "completed" ? ` · ${document.total_chunks} chunks` : ""}
                    </Text>
                  </View>
                  {document.status === "completed" ? (
                    <CheckCircle2 color={colors.success} size={18} />
                  ) : document.status === "uploaded" || document.status === "processing" ? (
                    <Clock3 color={colors.warning} size={18} />
                  ) : null}
                </View>
                <View style={styles.statusRow}>
                  <Badge showDot variant={getStatusVariant(document.status)}>
                    {document.status}
                  </Badge>
                </View>
                {expanded ? (
                  <View style={styles.details}>
                    <Text style={styles.meta}>Type: {document.mime_type}</Text>
                    <Text style={styles.meta}>
                      Pages: {document.total_pages ?? "Not available"} · Chunks:{" "}
                      {document.total_chunks}
                    </Text>
                    {citedPage !== null && params.documentId === document.id ? (
                      <Text style={styles.citedPage}>Referenced page: {citedPage}</Text>
                    ) : null}
                    <Text style={styles.meta}>
                      Added: {new Date(document.created_at).toLocaleString()}
                    </Text>
                    {document.error_message ? (
                      <Text style={styles.error}>{document.error_message}</Text>
                    ) : null}
                  </View>
                ) : null}
                <View style={styles.actions}>
                  <Button
                    onPress={() => setSelectedDocumentId(expanded ? "" : document.id)}
                    size="sm"
                    variant="outline"
                  >
                    {expanded ? "Hide details" : "Details"}
                  </Button>
                  <Button
                    disabled={deletingId === document.id}
                    leadingIcon={<Trash2 color={colors.secondary} size={16} />}
                    onPress={() => confirmDelete(document)}
                    size="sm"
                    variant="ghost"
                  >
                    Delete
                  </Button>
                </View>
              </Card>
            );
          }))}
          {totalDocPages > 1 ? (
            <View style={styles.paginationRow}>
              <Button
                disabled={safeDocPage <= 1}
                leadingIcon={<ChevronLeft color={colors.text} size={14} />}
                onPress={() => setDocPage((p) => Math.max(1, p - 1))}
                size="sm"
                variant="secondary"
              >
                Prev
              </Button>
              <Text style={styles.meta}>{`Folio ${safeDocPage} / ${totalDocPages}`}</Text>
              <Button
                disabled={safeDocPage >= totalDocPages}
                onPress={() => setDocPage((p) => Math.min(totalDocPages, p + 1))}
                size="sm"
                trailingIcon={<ChevronRight color={colors.text} size={14} />}
                variant="secondary"
              >
                Next
              </Button>
            </View>
          ) : null}
        </View>
      )}
      <Button
        disabled={loading}
        leadingIcon={<RefreshCw color={colors.secondary} size={17} />}
        onPress={() => void loadDocuments(true)}
        variant="outline"
      >
        Refresh documents
      </Button>
      <Text style={styles.note}>
        Processing runs on this backend instance. A server restart may interrupt an active job.
      </Text>
    </PageContainer>
  );
}

const styles = StyleSheet.create({
  uploadHelp: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
  message: { flexDirection: "row", alignItems: "flex-start", gap: spacing.sm },
  error: {
    flex: 1,
    color: colors.error,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  success: {
    color: colors.success,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
  },
  list: { gap: spacing.md },
  folioBar: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: "rgba(139, 92, 246, 0.35)",
    backgroundColor: colors.elevated,
  },
  folioLabelRow: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
  folioText: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  paginationRow: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: spacing.sm,
  },
  documentHeading: { flexDirection: "row", alignItems: "flex-start", gap: spacing.sm },
  documentTitle: { flex: 1, gap: spacing.xs },
  filename: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  meta: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  citedPage: {
    color: colors.secondary,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  statusRow: { marginTop: spacing.sm, alignItems: "flex-start" },
  details: { marginTop: spacing.md, gap: spacing.xs },
  actions: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: spacing.sm,
    marginTop: spacing.md,
  },
  progressSection: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  progressTrack: {
    flex: 1,
    height: 6,
    overflow: "hidden",
    borderRadius: 3,
    backgroundColor: colors.border,
  },
  progressFill: { height: 6, backgroundColor: colors.primary },
  note: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
});
