import { MessagesSquare } from "lucide-react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { ConversationWorkspace } from "../../../components/assistant/ConversationWorkspace";

export default function AssistantPage() {
  return (
    <div className="space-y-4">
      <header className="space-y-2">
        <div className="flex items-center gap-2">
          <MessagesSquare aria-hidden="true" color={colors.primary} size={22} />
          <h1
            style={{
              color: colors.text,
              fontSize: typography.heading2.fontSize,
              fontWeight: typography.heading2.fontWeight,
            }}
          >
            Assistant
          </h1>
        </div>
        <p style={{ color: colors.muted, paddingBottom: spacing.xs }}>
          Ask questions grounded in your completed personal documents.
        </p>
      </header>
      <ConversationWorkspace />
    </div>
  );
}
