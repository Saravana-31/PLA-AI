import { MessagesSquare } from "lucide-react";
import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Card } from "../../../components/ui";
import { FeaturePlaceholder } from "../../../components/layout/FeaturePlaceholder";

export default function AssistantPage() {
  return (
    <FeaturePlaceholder
      description="The AI conversation engine will be introduced in a future milestone."
      emptyDescription="Conversations are not available yet. This preview is illustrative only."
      emptyTitle="Assistant is planned"
      icon={<MessagesSquare aria-hidden="true" color={colors.primary} size={28} />}
    >
      <Card
        className="max-w-3xl"
        description="A visual preview, not an active chat."
        title="Conversation preview"
      >
        <div className="space-y-4">
          <Badge variant="neutral">Preview only</Badge>
          <div
            className="ml-auto max-w-[88%] p-4"
            style={{ backgroundColor: colors.elevated, borderRadius: radius.md }}
          >
            <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
              Your prompt will appear here.
            </p>
          </div>
          <div
            className="max-w-[88%] p-4"
            style={{
              backgroundColor: colors.background,
              borderRadius: radius.md,
              padding: spacing.md,
            }}
          >
            <p style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
              Assistant responses will appear here.
            </p>
          </div>
        </div>
      </Card>
    </FeaturePlaceholder>
  );
}
