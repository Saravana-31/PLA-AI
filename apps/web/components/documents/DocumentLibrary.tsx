"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { DragEvent } from "react";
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
  UploadCloud,
} from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Button, Card, EmptyState, Input, LoadingIndicator } from "../ui";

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

const MAX_FILE_SIZE = 15 * 1024 * 1024;
const POLL_INTERVAL_MS = 4000;

function statusVariant(status: DocumentRecord["status"]) {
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

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15_000);
  try {
    const response = await fetch(url, {
      cache: "no-store",
      ...init,
      signal: controller.signal,
    });
    const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
    if (!response.ok) {
      throw new Error(
        payload && typeof payload === "object" && "detail" in payload
          ? (payload.detail ?? "Document request failed.")
          : "Document request failed.",
      );
    }
    return payload as T;
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error("Document request timed out. Check your connection and try again.", {
        cause: error,
      });
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

function uploadWithProgress(file: File, onProgress: (progress: number) => void) {
  return new Promise<DocumentRecord>((resolve, reject) => {
    const request = new XMLHttpRequest();
    const formData = new FormData();
    formData.append("file", file);
    request.open("POST", "/api/documents/upload");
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
      let payload: { document?: DocumentRecord; detail?: string } | DocumentRecord;
      try {
        payload = JSON.parse(request.responseText || "{}") as
          { document?: DocumentRecord; detail?: string } | DocumentRecord;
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
      if (!("document" in payload) || !payload.document) {
        reject(new Error("Document service returned an invalid response."));
        return;
      }
      resolve(payload.document);
    };
    request.send(formData);
  });
}

export function DocumentLibrary() {
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyDocumentId, setBusyDocumentId] = useState("");
  const [selectedDocument, setSelectedDocument] = useState<DocumentRecord | null>(null);
  const [citedDocumentId, setCitedDocumentId] = useState("");
  const [citedPage, setCitedPage] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [docPage, setDocPage] = useState(1);
  const DOCS_PER_PAGE = 6;
  const fileInput = useRef<HTMLInputElement>(null);

  const loadDocuments = useCallback(async () => {
    try {
      const result = await requestJson<{ items: DocumentRecord[] }>("/api/documents");
      setDocuments(result.items);
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Documents could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDocuments();
  }, [loadDocuments]);

  useEffect(() => {
    if (loading || typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const targetId = params.get("documentId")?.trim() ?? "";
    const rawPage = params.get("page");
    const parsedPage = rawPage ? Number.parseInt(rawPage, 10) : Number.NaN;
    const validPage = Number.isFinite(parsedPage) && parsedPage >= 1 ? parsedPage : null;
    if (!targetId) {
      setCitedDocumentId("");
      setCitedPage(null);
      return;
    }
    const matched = documents.find((document) => document.id === targetId) ?? null;
    if (matched) {
      setCitedDocumentId(matched.id);
      setCitedPage(validPage);
      setSelectedDocument(matched);
      const idx = documents.findIndex((d) => d.id === matched.id);
      if (idx >= 0) {
        setDocPage(Math.floor(idx / DOCS_PER_PAGE) + 1);
      }
      setError("");
    } else if (!error) {
      setCitedDocumentId("");
      setCitedPage(null);
      setNotice("The referenced document could not be found in your library.");
    }
  }, [documents, loading, error]);

  useEffect(() => {
    if (!documents.some((document) => ["uploaded", "processing"].includes(document.status))) {
      return;
    }
    const timer = window.setInterval(() => void loadDocuments(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [documents, loadDocuments]);

  const uploadFile = useCallback(
    async (file?: File) => {
      if (!file) return;
      const extension = file.name.split(".").pop()?.toLowerCase();
      if (!["pdf", "txt"].includes(extension ?? "")) {
        setError("Choose a PDF or TXT file.");
        return;
      }
      if (file.size === 0 || file.size > MAX_FILE_SIZE) {
        setError(
          file.size === 0 ? "The selected file is empty." : "Files must be 15 MB or smaller.",
        );
        return;
      }
      setError("");
      setNotice("");
      setUploading(true);
      setUploadProgress(0);
      try {
        await uploadWithProgress(file, setUploadProgress);
        setNotice("Upload complete. Document processing has started.");
        await loadDocuments();
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Upload failed.");
      } finally {
        setUploading(false);
        setUploadProgress(0);
        if (fileInput.current) fileInput.current.value = "";
      }
    },
    [loadDocuments],
  );

  async function showDetails(document: DocumentRecord) {
    try {
      const detail = await requestJson<DocumentRecord>(`/api/documents/${document.id}`);
      setSelectedDocument(detail);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Document details could not be loaded.");
    }
  }

  async function deleteDocument(document: DocumentRecord) {
    if (!window.confirm(`Delete "${document.filename}" and all extracted content?`)) return;
    setBusyDocumentId(document.id);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`/api/documents/${document.id}`, {
        method: "DELETE",
        cache: "no-store",
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
        throw new Error(payload?.detail ?? "Document could not be deleted.");
      }
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      setSelectedDocument((current) => (current?.id === document.id ? null : current));
      setNotice("Document and its extracted content were deleted.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Document could not be deleted.");
    } finally {
      setBusyDocumentId("");
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    void uploadFile(event.dataTransfer.files[0]);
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
    <div className="space-y-5">
      <Card>
        <div
          aria-label="Drop a PDF or TXT file to upload"
          className="rounded-xl border border-dashed p-6 text-center transition-colors sm:p-8"
          onDragEnter={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={(event) => {
            event.preventDefault();
            setDragging(false);
          }}
          onDragOver={(event) => event.preventDefault()}
          onDrop={handleDrop}
          style={{
            borderColor: dragging ? colors.primary : colors.border,
            backgroundColor: dragging ? colors.elevated : "transparent",
            borderRadius: radius.lg,
          }}
        >
          <UploadCloud aria-hidden="true" color={colors.primary} size={30} />
          <p className="mt-3 font-medium" style={{ color: colors.text }}>
            Drop a PDF or TXT file here
          </p>
          <p className="mt-1 text-sm" style={{ color: colors.muted }}>
            Maximum file size: 15 MB. Files are private to your account.
          </p>
          <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
            <Button disabled={uploading} onPress={() => fileInput.current?.click()}>
              {uploading ? `Uploading ${uploadProgress}%` : "Choose document"}
            </Button>
            <Button
              disabled={loading}
              leadingIcon={<RefreshCw aria-hidden="true" size={16} />}
              onPress={() => void loadDocuments()}
              variant="outline"
            >
              Refresh
            </Button>
          </div>
          {uploading ? (
            <progress
              aria-label="Upload progress"
              className="mt-4 block h-2 w-full accent-indigo-400"
              max={100}
              value={uploadProgress}
            />
          ) : null}
          <input
            accept=".pdf,.txt,application/pdf,text/plain"
            className="sr-only"
            onChange={(event) => void uploadFile(event.target.files?.[0])}
            ref={fileInput}
            type="file"
          />
        </div>
      </Card>

      {error ? (
        <p
          aria-live="polite"
          className="flex items-start gap-2 text-sm"
          role="alert"
          style={{ color: colors.error }}
        >
          <AlertCircle aria-hidden="true" className="mt-0.5 shrink-0" size={17} />
          {error}
        </p>
      ) : null}
      {notice ? (
        <p aria-live="polite" className="text-sm" role="status" style={{ color: colors.success }}>
          {notice}
        </p>
      ) : null}

      {selectedDocument ? (
        <Card title="Document details">
          <div className="space-y-2 text-sm" style={{ color: colors.muted }}>
            <p className="break-all">{selectedDocument.filename}</p>
            <p>
              {selectedDocument.mime_type} · {formatBytes(selectedDocument.file_size)}
            </p>
            <p>
              Pages: {selectedDocument.total_pages ?? "Not available"} · Chunks:{" "}
              {selectedDocument.total_chunks}
            </p>
            {citedDocumentId === selectedDocument.id && citedPage !== null ? (
              <p style={{ color: colors.secondary }}>Referenced page: {citedPage}</p>
            ) : null}
            <p>Added {formatDate(selectedDocument.created_at)}</p>
          </div>
        </Card>
      ) : null}

      {loading ? (
        <Card>
          <LoadingIndicator label="Loading your documents" />
        </Card>
      ) : documents.length === 0 && error ? (
        <Card>
          <EmptyState
            description="Check the backend connection, then refresh to try again."
            icon={<AlertCircle aria-hidden="true" color={colors.error} size={25} />}
            title="Documents unavailable"
          />
        </Card>
      ) : documents.length === 0 ? (
        <Card>
          <EmptyState
            description="Uploaded PDF and TXT files will appear here after you add them."
            icon={<FileText aria-hidden="true" color={colors.primary} size={25} />}
            title="No documents yet"
          />
        </Card>
      ) : (
        <div aria-label="Your documents" className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="w-full sm:max-w-xs">
              <Input
                label="Search library"
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setDocPage(1);
                }}
                placeholder="Filter by filename or status..."
                value={searchQuery}
              />
            </div>
            <div
              className="flex items-center gap-2 rounded-xl border px-3 py-2"
              style={{
                backgroundColor: colors.elevated,
                borderColor: "rgba(139, 92, 246, 0.35)",
              }}
            >
              <BookOpen aria-hidden="true" color={colors.accent} size={16} />
              <span className="text-xs font-semibold" style={{ color: colors.text }}>
                {`Page ${safeDocPage} of ${totalDocPages}`}
              </span>
              <span className="text-xs" style={{ color: colors.muted }}>
                {`(${filteredDocuments.length} docs)`}
              </span>
            </div>
          </div>

          {pagedDocuments.length === 0 ? (
            <Card>
              <EmptyState
                description="Try a different filename or clear your search filter."
                icon={<FileText aria-hidden="true" color={colors.primary} size={25} />}
                title="No matching documents"
              />
            </Card>
          ) : (
            <div className="space-y-3 transition-opacity duration-200">
              {pagedDocuments.map((document) => (
            <Card key={document.id}>
              <div className="flex min-w-0 flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex min-w-0 items-start gap-3">
                  <FileText
                    aria-hidden="true"
                    className="mt-1 shrink-0"
                    color={colors.secondary}
                    size={20}
                  />
                  <div className="min-w-0">
                    <p className="break-all font-medium" style={{ color: colors.text }}>
                      {document.filename}
                    </p>
                    <p className="mt-1 text-xs" style={{ color: colors.muted }}>
                      {formatBytes(document.file_size)} · {formatDate(document.created_at)}
                      {document.status === "completed" ? ` · ${document.total_chunks} chunks` : ""}
                    </p>
                    {document.error_message ? (
                      <p className="mt-2 text-sm" style={{ color: colors.error }}>
                        {document.error_message}
                      </p>
                    ) : null}
                  </div>
                </div>
                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <Badge showDot variant={statusVariant(document.status)}>
                    {document.status}
                  </Badge>
                  {document.status === "processing" || document.status === "uploaded" ? (
                    <Clock3 aria-label="Processing" color={colors.warning} size={17} />
                  ) : document.status === "completed" ? (
                    <CheckCircle2 aria-label="Completed" color={colors.success} size={17} />
                  ) : null}
                  <Button onPress={() => void showDetails(document)} size="sm" variant="outline">
                    Details
                  </Button>
                  <Button
                    disabled={busyDocumentId === document.id}
                    leadingIcon={<Trash2 aria-hidden="true" size={16} />}
                    onPress={() => void deleteDocument(document)}
                    size="sm"
                    variant="ghost"
                  >
                    Delete
                  </Button>
                </div>
              </div>
            </Card>
              ))}
            </div>
          )}

          {totalDocPages > 1 ? (
            <div
              className="flex items-center justify-between rounded-xl border px-4 py-3"
              style={{
                backgroundColor: colors.surface,
                borderColor: "rgba(139, 92, 246, 0.3)",
              }}
            >
              <Button
                disabled={safeDocPage <= 1}
                leadingIcon={<ChevronLeft size={16} />}
                onPress={() => setDocPage((p) => Math.max(1, p - 1))}
                size="sm"
                variant="secondary"
              >
                Previous Page
              </Button>
              <span className="text-xs font-medium" style={{ color: colors.muted }}>
                {`Folio ${safeDocPage} / ${totalDocPages}`}
              </span>
              <Button
                disabled={safeDocPage >= totalDocPages}
                onPress={() => setDocPage((p) => Math.min(totalDocPages, p + 1))}
                size="sm"
                trailingIcon={<ChevronRight size={16} />}
                variant="secondary"
              >
                Next Page
              </Button>
            </div>
          ) : null}
        </div>
      )}
      <p
        className="text-xs"
        style={{
          color: colors.muted,
          paddingTop: spacing.xs,
          fontSize: typography.caption.fontSize,
        }}
      >
        Processing runs on this backend instance. A server restart may interrupt an active upload
        job.
      </p>
    </div>
  );
}
