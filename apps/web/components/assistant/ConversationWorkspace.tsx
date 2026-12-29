"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent } from "react";
import { CheckCircle2, FileText, MessageSquarePlus, Send, Trash2, Wallet } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Button, Card, EmptyState, LoadingIndicator, Textarea } from "../ui";

interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

interface SourceReference {
  source_id: string;
  document_id: string;
  document_title: string;
  page_number: number | null;
  page_numbers: number[];
  chunk_id: string;
  navigation_url?: string | null;
}

interface ProposedTransaction {
  type: "income" | "expense";
  amount: string;
  currency: string;
  category_name: string;
  description: string;
  occurred_at: string;
  confidence_note?: string | null;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  metadata: {
    sources?: SourceReference[];
    retrieval?: {
      ambiguity_detected?: boolean;
    };
    proposed_transaction?: ProposedTransaction | null;
  };
}

interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

interface SendResponse {
  user_message: ChatMessage;
  message: ChatMessage;
  sources: SourceReference[];
  retrieval: {
    result_count: number;
    context_source_count: number;
    top_k: number;
    similarity_threshold: number;
    sufficient_evidence: boolean;
  };
}

class ConversationRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 90_000);
  try {
    const response = await fetch(`/api/conversations${path}`, {
      cache: "no-store",
      ...init,
      signal: controller.signal,
      headers: {
        ...(init?.body ? { "Content-Type": "application/json" } : {}),
        ...init?.headers,
      },
    });
    if (response.status === 204) return undefined as T;
    const payload = (await response.json().catch(() => null)) as T | { detail?: string } | null;
    if (!response.ok) {
      throw new ConversationRequestError(
        payload && typeof payload === "object" && "detail" in payload
          ? (payload.detail ?? "Conversation request failed.")
          : "Conversation request failed.",
        response.status,
      );
    }
    if (payload === null) {
      throw new Error("Conversation service returned an invalid response.");
    }
    return payload as T;
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error("The request timed out. Check your connection and try again.", {
        cause: error,
      });
    }
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

function messageSources(message: ChatMessage) {
  return message.metadata?.sources ?? [];
}

function sourcePages(source: SourceReference) {
  const pages = source.page_numbers.length
    ? source.page_numbers
    : source.page_number
      ? [source.page_number]
      : [];
  return pages.length ? ` · Page${pages.length > 1 ? "s" : ""} ${pages.join(", ")}` : "";
}

function sourceHref(source: SourceReference) {
  if (source.navigation_url && source.navigation_url.startsWith("/documents")) {
    return source.navigation_url;
  }
  const page = source.page_number ?? source.page_numbers[0] ?? null;
  const params = new URLSearchParams({ documentId: source.document_id });
  if (page && page >= 1) {
    params.set("page", String(page));
  }
  return `/documents?${params.toString()}`;
}

function conversationTitle(content: string) {
  return Array.from(content).slice(0, 120).join("");
}

function sortMessages(items: ChatMessage[]) {
  const ordered = [...items];
  for (let i = 0; i < ordered.length - 1; i += 1) {
    if (
      ordered[i].created_at === ordered[i + 1].created_at &&
      ordered[i].role === "assistant" &&
      ordered[i + 1].role === "user"
    ) {
      const swap = ordered[i];
      ordered[i] = ordered[i + 1];
      ordered[i + 1] = swap;
    }
  }
  return ordered;
}

export function ConversationWorkspace() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const endOfMessages = useRef<HTMLDivElement>(null);
  const pendingRequest = useRef<{ content: string; id: string } | null>(null);
  const pendingConversationId = useRef<string | null>(null);
  const creatingConversationRef = useRef(false);
  const [creatingConversation, setCreatingConversation] = useState(false);
  const [savingTxId, setSavingTxId] = useState<string | null>(null);
  const [savedTxIds, setSavedTxIds] = useState<Record<string, boolean>>({});
  const [dismissedTxIds, setDismissedTxIds] = useState<Record<string, boolean>>({});

  const confirmProposedTransaction = useCallback(
    async (messageId: string, tx: ProposedTransaction) => {
      setSavingTxId(messageId);
      setError("");
      try {
        const res = await fetch("/api/finance/transactions", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            type: tx.type,
            amount: tx.amount,
            currency: tx.currency,
            category_name: tx.category_name,
            description: tx.description,
            source: "assistant",
            occurred_at: tx.occurred_at,
          }),
        });
        if (!res.ok) {
          const payload = await res.json().catch(() => null);
          throw new Error(payload?.detail || payload?.error || "Could not save transaction.");
        }
        setSavedTxIds((prev) => ({ ...prev, [messageId]: true }));
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not save transaction.");
      } finally {
        setSavingTxId(null);
      }
    },
    [],
  );

  const openConversation = useCallback(async (id: string) => {
    setSelectedId(id);
    setLoadingConversation(true);
    setError("");
    try {
      const conversation = await requestJson<ConversationDetail>(`/${encodeURIComponent(id)}`);
      setMessages(sortMessages(conversation.messages));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Conversation could not be loaded.");
      setMessages([]);
    } finally {
      setLoadingConversation(false);
    }
  }, []);

  const loadConversations = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await requestJson<{ items: ConversationSummary[] }>("");
      setConversations(result.items);
      if (result.items.length) {
        await openConversation(result.items[0].id);
      } else {
        setSelectedId("");
        setMessages([]);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Conversations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [openConversation]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  useEffect(() => {
    endOfMessages.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, sending]);

  async function createConversation() {
    if (creatingConversationRef.current) return;
    creatingConversationRef.current = true;
    setCreatingConversation(true);
    setError("");
    pendingConversationId.current ??= crypto.randomUUID();
    try {
      const conversation = await requestJson<ConversationSummary>("", {
        method: "POST",
        body: JSON.stringify({ id: pendingConversationId.current }),
      });
      pendingConversationId.current = null;
      setConversations((current) => [
        conversation,
        ...current.filter((item) => item.id !== conversation.id),
      ]);
      setSelectedId(conversation.id);
      setMessages([]);
    } catch (caught) {
      if (caught instanceof ConversationRequestError && caught.status < 500) {
        pendingConversationId.current = null;
      }
      setError(caught instanceof Error ? caught.message : "A conversation could not be created.");
    } finally {
      creatingConversationRef.current = false;
      setCreatingConversation(false);
    }
  }

  async function deleteConversation() {
    const conversation = conversations.find((item) => item.id === selectedId);
    if (!conversation || !window.confirm(`Delete “${conversation.title}” and its messages?`)) {
      return;
    }
    setError("");
    try {
      await requestJson<void>(`/${encodeURIComponent(conversation.id)}`, { method: "DELETE" });
      const remaining = conversations.filter((item) => item.id !== conversation.id);
      setConversations(remaining);
      setMessages([]);
      setSelectedId("");
      if (remaining[0]) await openConversation(remaining[0].id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The conversation could not be deleted.");
    }
  }

  async function sendMessage() {
    const content = draft.trim();
    if (!content || !selectedId || sending) return;
    setError("");
    setSending(true);
    if (pendingRequest.current?.content !== content) {
      pendingRequest.current = { content, id: crypto.randomUUID() };
    }
    try {
      const response = await requestJson<SendResponse>(
        `/${encodeURIComponent(selectedId)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({ content, request_id: pendingRequest.current.id }),
        },
      );
      setMessages((current) => [...current, response.user_message, response.message]);
      setConversations((current) =>
        current.map((item) =>
          item.id === selectedId
            ? {
                ...item,
                title: item.title === "New conversation" ? conversationTitle(content) : item.title,
                updated_at: new Date().toISOString(),
              }
            : item,
        ),
      );
      setDraft("");
      pendingRequest.current = null;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The message could not be sent.");
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void sendMessage();
    }
  }

  function handleDraftChange(event: ChangeEvent<HTMLTextAreaElement>) {
    setDraft(event.target.value);
  }

  return (
    <div className="space-y-4">
      {error ? (
        <p
          aria-live="assertive"
          className="rounded-lg border px-4 py-3 text-sm"
          role="alert"
          style={{
            backgroundColor: colors.surface,
            borderColor: colors.error,
            color: colors.error,
          }}
        >
          {error}
        </p>
      ) : null}
      <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
        <Card className="min-w-0" title="Conversations">
          <div className="space-y-3">
            <Button
              leadingIcon={<MessageSquarePlus aria-hidden="true" size={17} />}
              onPress={() => void createConversation()}
              size="sm"
              disabled={sending || creatingConversation}
              variant="secondary"
            >
              New conversation
            </Button>
            {loading ? (
              <div className="flex items-center gap-2 py-4" style={{ color: colors.muted }}>
                <LoadingIndicator label="Loading conversations" size="sm" />
                <span>Loading…</span>
              </div>
            ) : conversations.length ? (
              <nav
                aria-label="Your conversations"
                className="flex gap-2 overflow-x-auto lg:flex-col lg:overflow-x-visible"
              >
                {conversations.map((conversation) => (
                  <button
                    aria-current={conversation.id === selectedId ? "page" : undefined}
                    className="min-w-44 rounded-lg border px-3 py-2 text-left transition-colors hover:brightness-110 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 lg:min-w-0"
                    disabled={sending || loadingConversation}
                    key={conversation.id}
                    onClick={() => void openConversation(conversation.id)}
                    style={{
                      backgroundColor:
                        conversation.id === selectedId ? colors.elevated : colors.surface,
                      borderColor: conversation.id === selectedId ? colors.primary : colors.border,
                      color: colors.text,
                      outlineColor: colors.primary,
                    }}
                    type="button"
                  >
                    <span className="block truncate text-sm">{conversation.title}</span>
                    <span className="mt-1 block text-xs" style={{ color: colors.muted }}>
                      {new Date(conversation.updated_at).toLocaleDateString()}
                    </span>
                  </button>
                ))}
              </nav>
            ) : loading ? null : (
              <p className="py-2 text-sm" style={{ color: colors.muted }}>
                Your conversations will appear here.
              </p>
            )}
          </div>
        </Card>

        <Card className="flex min-h-[65vh] min-w-0 flex-col" title="PLA-AI Assistant">
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="text-sm" style={{ color: colors.muted }}>
              Answers are based on retrieved passages from your completed documents.
            </p>
            {selectedId ? (
              <Button
                leadingIcon={<Trash2 aria-hidden="true" size={16} />}
                onPress={() => void deleteConversation()}
                size="sm"
                disabled={sending}
                variant="ghost"
              >
                Delete
              </Button>
            ) : null}
          </div>
          <div
            aria-label="Conversation messages"
            aria-live="polite"
            className="min-h-0 flex-1 space-y-4 overflow-y-auto py-3"
            role="log"
            style={{ maxHeight: "58vh" }}
          >
            {loadingConversation ? (
              <div className="flex justify-center py-10">
                <LoadingIndicator label="Loading conversation" size="lg" />
              </div>
            ) : messages.length ? (
              messages.map((message) => (
                <article
                  aria-label={message.role === "user" ? "Your message" : "Assistant response"}
                  className={`max-w-[92%] rounded-xl border p-4 ${message.role === "user" ? "ml-auto" : "mr-auto"}`}
                  key={message.id}
                  style={{
                    backgroundColor: message.role === "user" ? colors.elevated : colors.background,
                    borderColor: colors.border,
                  }}
                >
                  <p
                    className="mb-2 text-xs font-semibold uppercase tracking-wide"
                    style={{ color: message.role === "user" ? colors.secondary : colors.primary }}
                  >
                    {message.role === "user" ? "You" : "PLA-AI"}
                  </p>
                  <p
                    className="whitespace-pre-wrap break-words text-sm leading-6"
                    style={{ color: colors.text }}
                  >
                    {message.content}
                  </p>
                  {message.role === "assistant" && message.metadata?.retrieval?.ambiguity_detected ? (
                    <p className="mt-2 text-xs font-medium" style={{ color: colors.warning }}>
                      Multiple conflicting records matched this identifier. Verify the cited
                      pages below.
                    </p>
                  ) : null}
                  {message.role === "assistant" &&
                  message.metadata?.proposed_transaction &&
                  !dismissedTxIds[message.id] ? (
                    <div
                      className="mt-3 rounded-xl border p-3"
                      style={{
                        backgroundColor: "rgba(139, 92, 246, 0.08)",
                        borderColor: "rgba(139, 92, 246, 0.35)",
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide"
                          style={{ color: colors.primary }}
                        >
                          <Wallet aria-hidden="true" size={14} />
                          Draft {message.metadata.proposed_transaction.type}
                        </span>
                        <span className="text-sm font-bold" style={{ color: colors.text }}>
                          {message.metadata.proposed_transaction.currency}{" "}
                          {message.metadata.proposed_transaction.amount}
                        </span>
                      </div>
                      <p className="mt-1 text-xs" style={{ color: colors.text }}>
                        {message.metadata.proposed_transaction.description} ·{" "}
                        <span style={{ color: colors.muted }}>
                          {message.metadata.proposed_transaction.category_name}
                        </span>
                      </p>
                      {savedTxIds[message.id] ? (
                        <div className="mt-2 flex items-center justify-between">
                          <span
                            className="inline-flex items-center gap-1.5 text-xs font-medium"
                            style={{ color: colors.success }}
                          >
                            <CheckCircle2 aria-hidden="true" size={14} />
                            Saved to Finance
                          </span>
                          <a
                            className="text-xs underline underline-offset-4"
                            href="/finance"
                            style={{ color: colors.secondary }}
                          >
                            View in Finance
                          </a>
                        </div>
                      ) : (
                        <div className="mt-2.5 flex flex-wrap gap-2">
                          <Button
                            disabled={savingTxId === message.id}
                            onPress={() =>
                              confirmProposedTransaction(
                                message.id,
                                message.metadata.proposed_transaction!,
                              )
                            }
                            size="sm"
                          >
                            {savingTxId === message.id ? "Saving..." : "Confirm & Save"}
                          </Button>
                          <Button
                            disabled={savingTxId === message.id}
                            onPress={() =>
                              setDismissedTxIds((prev) => ({ ...prev, [message.id]: true }))
                            }
                            size="sm"
                            variant="ghost"
                          >
                            Dismiss
                          </Button>
                        </div>
                      )}
                    </div>
                  ) : null}
                  {message.role === "assistant" && messageSources(message).length ? (
                    <div className="mt-4 border-t pt-3" style={{ borderColor: colors.border }}>
                      <p className="mb-2 text-xs font-semibold" style={{ color: colors.muted }}>
                        Sources
                      </p>
                      <ul className="space-y-2">
                        {messageSources(message).map((source) => (
                          <li key={source.source_id}>
                            <a
                              className="inline-flex items-center gap-2 text-sm underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2"
                              href={sourceHref(source)}
                              style={{ color: colors.secondary, outlineColor: colors.primary }}
                            >
                              <FileText aria-hidden="true" size={15} />
                              {source.document_title}
                              {sourcePages(source)}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </article>
              ))
            ) : (
              <EmptyState
                action={
                  !selectedId
                    ? { label: "Start a conversation", onPress: createConversation }
                    : undefined
                }
                description={
                  selectedId
                    ? "Ask a question about your completed PDF and TXT documents."
                    : "Create a conversation, then ask a question grounded in your documents."
                }
                icon={<MessageSquarePlus aria-hidden="true" color={colors.primary} size={28} />}
                title={selectedId ? "Ask about your documents" : "No conversation selected"}
              />
            )}
            {sending ? (
              <div
                className="flex items-center gap-2 py-3"
                role="status"
                style={{ color: colors.muted }}
              >
                <LoadingIndicator label="Searching documents and generating an answer" size="sm" />
                <span>Searching documents and preparing an answer…</span>
              </div>
            ) : null}
            <div ref={endOfMessages} />
          </div>
          <div className="mt-4 space-y-3 border-t pt-4" style={{ borderColor: colors.border }}>
            <Textarea
              disabled={!selectedId || sending}
              label="Your message"
              maxLength={8000}
              onChange={handleDraftChange}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question about your documents…"
              rows={2}
              value={draft}
            />
            <div className="flex items-center justify-between gap-3">
              <span className="text-xs" style={{ color: colors.muted }}>
                Enter to send · Shift+Enter for a new line
              </span>
              <Button
                disabled={!selectedId || !draft.trim() || sending}
                leadingIcon={<Send aria-hidden="true" size={16} />}
                loading={sending}
                onPress={() => void sendMessage()}
                size="sm"
              >
                Send
              </Button>
            </div>
          </div>
        </Card>
      </div>
      <p
        className="px-1 text-xs"
        style={{
          color: colors.muted,
          fontFamily: typography.fontFamily.web,
          borderRadius: radius.md,
          padding: spacing.xs,
        }}
      >
        Document passages are treated as untrusted content; unsupported answers are marked as
        insufficient.
      </p>
    </div>
  );
}
