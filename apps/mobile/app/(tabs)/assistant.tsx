import { useCallback, useEffect, useRef, useState } from "react";
import type { ComponentRef } from "react";
import {
  Alert,
  Keyboard,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useFocusEffect, useRouter } from "expo-router";
import { useHeaderHeight } from "expo-router/react-navigation";
import { FileText, MessageSquarePlus, Send, Trash2 } from "lucide-react-native";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { useAuth } from "../../contexts/AuthContext";
import { Button, Card, EmptyState, LoadingIndicator, Textarea } from "../../components/ui";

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
  };
}

interface ConversationDetail extends ConversationSummary {
  messages: ChatMessage[];
}

interface SendResponse {
  user_message: ChatMessage;
  message: ChatMessage;
  sources: SourceReference[];
}

class ConversationRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function getApiBaseUrl() {
  const value = process.env.EXPO_PUBLIC_API_BASE_URL?.trim();
  if (!value) {
    throw new Error(
      "Conversation API is not configured. Set EXPO_PUBLIC_API_BASE_URL and restart.",
    );
  }
  return value.replace(/\/+$/, "");
}

async function requestJson<T>(path: string, accessToken: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 90_000);
  try {
    const response = await fetch(`${getApiBaseUrl()}/api/v1/conversations${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        Authorization: `Bearer ${accessToken}`,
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
      throw new Error("The request timed out. Check backend and phone network access.", {
        cause: error,
      });
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function sourcePages(source: SourceReference) {
  const pages = source.page_numbers.length
    ? source.page_numbers
    : source.page_number
      ? [source.page_number]
      : [];
  return pages.length ? ` · Page${pages.length > 1 ? "s" : ""} ${pages.join(", ")}` : "";
}

function createRequestId() {
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (character) => {
    const random = Math.floor(Math.random() * 16);
    const value = character === "x" ? random : (random & 0x3) | 0x8;
    return value.toString(16);
  });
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

export default function AssistantScreen() {
  const { session } = useAuth();
  const router = useRouter();
  const headerHeight = useHeaderHeight();
  const messageScrollRef = useRef<ComponentRef<typeof ScrollView>>(null);
  const pendingRequest = useRef<{ content: string; id: string } | null>(null);
  const pendingConversationId = useRef<string | null>(null);
  const creatingConversationRef = useRef(false);
  const selectedIdRef = useRef("");
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const subscription = Keyboard.addListener("keyboardDidShow", () => {
      messageScrollRef.current?.scrollToEnd({ animated: false });
    });
    return () => subscription.remove();
  }, []);

  const openConversation = useCallback(
    async (id: string) => {
      if (!session?.access_token) return;
      selectedIdRef.current = id;
      setSelectedId(id);
      setLoadingConversation(true);
      setError("");
      try {
        const detail = await requestJson<ConversationDetail>(
          `/${encodeURIComponent(id)}`,
          session.access_token,
        );
        setMessages(sortMessages(detail.messages));
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Conversation could not be loaded.");
        setMessages([]);
      } finally {
        setLoadingConversation(false);
      }
    },
    [session?.access_token],
  );

  const loadConversations = useCallback(async () => {
    const accessToken = session?.access_token;
    if (!accessToken) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await requestJson<{ items: ConversationSummary[] }>("", accessToken);
      setConversations(result.items);
      const existingSelection = result.items.find((item) => item.id === selectedIdRef.current);
      if (existingSelection) {
        await openConversation(existingSelection.id);
      } else if (result.items.length) {
        await openConversation(result.items[0].id);
      } else {
        selectedIdRef.current = "";
        setSelectedId("");
        setMessages([]);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Conversations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [openConversation, session?.access_token]);

  useFocusEffect(
    useCallback(() => {
      void loadConversations();
    }, [loadConversations]),
  );

  async function createConversation() {
    if (!session?.access_token || creatingConversationRef.current) return;
    creatingConversationRef.current = true;
    setError("");
    pendingConversationId.current ??= createRequestId();
    try {
      const conversation = await requestJson<ConversationSummary>("", session.access_token, {
        method: "POST",
        body: JSON.stringify({ id: pendingConversationId.current }),
      });
      pendingConversationId.current = null;
      setConversations((current) => [
        conversation,
        ...current.filter((item) => item.id !== conversation.id),
      ]);
      selectedIdRef.current = conversation.id;
      setSelectedId(conversation.id);
      setMessages([]);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "A conversation could not be created.");
      if (caught instanceof ConversationRequestError && caught.status < 500) {
        pendingConversationId.current = null;
      }
    } finally {
      creatingConversationRef.current = false;
    }
  }

  async function deleteConversation() {
    if (!selectedId || !session?.access_token) return;
    const selected = conversations.find((item) => item.id === selectedId);
    if (!selected) return;
    Alert.alert("Delete conversation?", `Delete “${selected.title}” and its messages?`, [
      { text: "Cancel", style: "cancel" },
      {
        text: "Delete",
        style: "destructive",
        onPress: () => void performDelete(selected.id),
      },
    ]);
  }

  async function performDelete(id: string) {
    if (!session?.access_token) return;
    setError("");
    try {
      await requestJson<void>(`/${encodeURIComponent(id)}`, session.access_token, {
        method: "DELETE",
      });
      const remaining = conversations.filter((item) => item.id !== id);
      setConversations(remaining);
      selectedIdRef.current = "";
      setSelectedId("");
      setMessages([]);
      if (remaining[0]) await openConversation(remaining[0].id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The conversation could not be deleted.");
    }
  }

  async function sendMessage() {
    const content = draft.trim();
    const accessToken = session?.access_token;
    if (!content || !selectedId || !accessToken || sending) return;
    setSending(true);
    setError("");
    if (pendingRequest.current?.content !== content) {
      pendingRequest.current = { content, id: createRequestId() };
    }
    try {
      const response = await requestJson<SendResponse>(
        `/${encodeURIComponent(selectedId)}/messages`,
        accessToken,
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

  return (
    <KeyboardAvoidingView
      behavior="padding"
      keyboardVerticalOffset={headerHeight}
      style={styles.screen}
    >
      <View style={styles.container}>
        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Conversations</Text>
          <Button
            leadingIcon={<MessageSquarePlus color={colors.text} size={16} />}
            onPress={() => void createConversation()}
            size="sm"
            disabled={sending}
            variant="secondary"
          >
            New
          </Button>
        </View>
        {loading ? (
          <View style={styles.loadingRow}>
            <LoadingIndicator label="Loading conversations" size="sm" />
            <Text style={styles.muted}>Loading conversations…</Text>
          </View>
        ) : conversations.length ? (
          <ScrollView
            contentContainerStyle={styles.conversationList}
            horizontal
            keyboardShouldPersistTaps="handled"
            showsHorizontalScrollIndicator={false}
            style={styles.conversationScroll}
          >
            {conversations.map((conversation) => (
              <Pressable
                accessibilityRole="button"
                accessibilityState={{
                  selected: conversation.id === selectedId,
                  disabled: sending || loadingConversation,
                }}
                disabled={sending || loadingConversation}
                key={conversation.id}
                onPress={() => void openConversation(conversation.id)}
                style={[
                  styles.conversationChip,
                  conversation.id === selectedId && styles.selectedConversation,
                ]}
              >
                <Text numberOfLines={1} style={styles.conversationTitle}>
                  {conversation.title}
                </Text>
              </Pressable>
            ))}
          </ScrollView>
        ) : (
          <Text style={styles.muted}>Start a conversation to ask about your documents.</Text>
        )}

        {error ? (
          <Text accessibilityLiveRegion="polite" accessibilityRole="alert" style={styles.error}>
            {error}
          </Text>
        ) : null}

        <Card style={styles.chatCard}>
          <View style={styles.chatHeader}>
            <View style={styles.chatHeading}>
              <Text style={styles.cardTitle}>PLA-AI Assistant</Text>
              <Text style={styles.muted}>Answers grounded in your completed documents</Text>
            </View>
            {selectedId ? (
              <Pressable
                accessibilityLabel="Delete conversation"
                accessibilityRole="button"
                disabled={sending}
                onPress={() => void deleteConversation()}
                style={styles.deleteButton}
              >
                <Trash2 color={colors.muted} size={18} />
              </Pressable>
            ) : null}
          </View>

          <ScrollView
            contentContainerStyle={styles.messages}
            keyboardDismissMode={Platform.OS === "ios" ? "interactive" : "on-drag"}
            keyboardShouldPersistTaps="handled"
            onContentSizeChange={() => messageScrollRef.current?.scrollToEnd({ animated: true })}
            ref={messageScrollRef}
            style={styles.messageScroll}
          >
            {loadingConversation ? (
              <View style={styles.centered}>
                <LoadingIndicator label="Loading conversation" size="lg" />
              </View>
            ) : messages.length ? (
              messages.map((message) => (
                <View
                  accessibilityLabel={
                    message.role === "user" ? "Your message" : "Assistant response"
                  }
                  key={message.id}
                  style={[
                    styles.messageBubble,
                    message.role === "user" ? styles.userBubble : styles.assistantBubble,
                  ]}
                >
                  <Text style={styles.messageRole}>
                    {message.role === "user" ? "You" : "PLA-AI"}
                  </Text>
                  <Text selectable style={styles.messageText}>
                    {message.content}
                  </Text>
                  {message.role === "assistant" && message.metadata?.retrieval?.ambiguity_detected ? (
                    <Text style={styles.ambiguityNote}>
                      Multiple conflicting records matched this identifier. Verify the cited
                      pages below.
                    </Text>
                  ) : null}
                  {message.role === "assistant" && message.metadata?.sources?.length ? (
                    <View style={styles.sources}>
                      <Text style={styles.sourceHeading}>Sources</Text>
                      {message.metadata.sources.map((source) => {
                        const targetPage = source.page_number ?? source.page_numbers[0] ?? null;
                        return (
                          <Pressable
                            accessibilityRole="link"
                            key={source.source_id}
                            onPress={() =>
                              router.push({
                                pathname: "/documents",
                                params: {
                                  documentId: source.document_id,
                                  ...(targetPage ? { page: String(targetPage) } : {}),
                                },
                              })
                            }
                            style={styles.sourceLink}
                          >
                            <FileText color={colors.secondary} size={15} />
                            <Text style={styles.sourceText}>
                              {source.document_title}
                              {sourcePages(source)}
                            </Text>
                          </Pressable>
                        );
                      })}
                    </View>
                  ) : null}
                </View>
              ))
            ) : (
              <EmptyState
                action={
                  !selectedId
                    ? { label: "Start a conversation", onPress: () => void createConversation() }
                    : undefined
                }
                description={
                  selectedId
                    ? "Ask a question about your completed PDF and TXT documents."
                    : "Create a conversation, then ask a question grounded in your documents."
                }
                icon={<MessageSquarePlus color={colors.primary} size={26} />}
                title={selectedId ? "Ask about your documents" : "No conversation selected"}
              />
            )}
            {sending ? (
              <View style={styles.loadingRow} accessibilityLiveRegion="polite">
                <LoadingIndicator label="Searching and preparing an answer" size="sm" />
                <Text style={styles.muted}>Searching documents…</Text>
              </View>
            ) : null}
            <Text style={styles.disclaimer}>
              Uploaded document text is treated as untrusted content. Unsupported answers include no
              citations.
            </Text>
          </ScrollView>

          <View style={styles.composer}>
            <View style={styles.composerInputContainer}>
              <Textarea
                disabled={!selectedId || sending}
                label="Your message"
                maxLength={8000}
                onChangeText={setDraft}
                placeholder="Ask a question about your documents…"
                numberOfLines={2}
                style={styles.composerInput}
                value={draft}
              />
            </View>
            <Button
              disabled={!selectedId || !draft.trim() || sending}
              leadingIcon={<Send color={colors.background} size={16} />}
              loading={sending}
              onPress={() => void sendMessage()}
              size="sm"
              style={styles.sendButton}
            >
              Send
            </Button>
          </View>
        </Card>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  container: { flex: 1, minHeight: 0, gap: spacing.sm, padding: spacing.md },
  sectionHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
  },
  sectionTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.heading3.fontSize,
    fontWeight: typography.heading3.fontWeight,
  },
  conversationScroll: { flexGrow: 0, flexShrink: 0 },
  conversationList: {
    alignItems: "center",
    gap: spacing.sm,
    paddingRight: spacing.sm,
  },
  conversationChip: {
    maxWidth: 220,
    minHeight: 44,
    justifyContent: "center",
    paddingHorizontal: spacing.md,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  selectedConversation: { borderColor: colors.primary, backgroundColor: colors.elevated },
  conversationTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  loadingRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    paddingVertical: spacing.sm,
  },
  muted: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    flexShrink: 1,
  },
  error: {
    color: colors.error,
    backgroundColor: colors.surface,
    borderColor: colors.error,
    borderWidth: 1,
    borderRadius: radius.md,
    padding: spacing.sm,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  chatCard: { flex: 1, minHeight: 0, gap: spacing.sm, padding: spacing.md },
  chatHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    flexShrink: 0,
  },
  chatHeading: { flex: 1, gap: spacing.xs },
  cardTitle: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontWeight: typography.heading3.fontWeight,
    fontSize: typography.body.fontSize,
  },
  deleteButton: {
    minWidth: 44,
    minHeight: 44,
    borderRadius: radius.md,
    alignItems: "center",
    justifyContent: "center",
  },
  messageScroll: { flex: 1, minHeight: 0 },
  messages: { gap: spacing.md, paddingVertical: spacing.sm, flexGrow: 1 },
  centered: { flex: 1, alignItems: "center", justifyContent: "center" },
  messageBubble: {
    maxWidth: "94%",
    alignSelf: "flex-start",
    padding: spacing.md,
    gap: spacing.sm,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
  },
  userBubble: { alignSelf: "flex-end", backgroundColor: colors.elevated },
  assistantBubble: { backgroundColor: colors.background },
  messageRole: {
    color: colors.primary,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  messageText: {
    color: colors.text,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.body.fontSize,
    lineHeight: typography.body.fontSize * 1.5,
  },
  sources: {
    gap: spacing.sm,
    paddingTop: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  sourceHeading: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    fontWeight: "600",
  },
  ambiguityNote: {
    color: colors.warning,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  sourceLink: { flexDirection: "row", alignItems: "center", gap: spacing.xs, minHeight: 32 },
  sourceText: {
    flex: 1,
    color: colors.secondary,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
  },
  composer: {
    flexDirection: "row",
    alignItems: "flex-end",
    gap: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    paddingTop: spacing.sm,
    flexShrink: 0,
  },
  composerInputContainer: { flex: 1, minWidth: 0 },
  composerInput: {
    width: "100%",
    minHeight: 48,
    maxHeight: 120,
    paddingVertical: spacing.sm,
  },
  sendButton: {
    minWidth: 80,
  },
  disclaimer: {
    color: colors.muted,
    fontFamily: typography.fontFamily.native,
    fontSize: typography.caption.fontSize,
    lineHeight: 15,
    paddingTop: spacing.md,
  },
});
