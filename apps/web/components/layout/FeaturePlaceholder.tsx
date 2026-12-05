import type { ReactNode } from "react";
import { colors } from "@pla-ai/design-tokens";
import { Badge, Card, EmptyState } from "../ui";

interface FeaturePlaceholderProps {
  description: string;
  emptyTitle: string;
  emptyDescription: string;
  icon: ReactNode;
  children?: ReactNode;
}

export function FeaturePlaceholder({
  description,
  emptyTitle,
  emptyDescription,
  icon,
  children,
}: FeaturePlaceholderProps) {
  return (
    <div className="space-y-5">
      <p className="max-w-2xl" style={{ color: colors.muted }}>
        {description}
      </p>
      <Badge variant="info" showDot>
        Planned
      </Badge>
      {children ?? (
        <Card className="max-w-3xl">
          <EmptyState title={emptyTitle} description={emptyDescription} icon={icon} />
        </Card>
      )}
    </div>
  );
}
