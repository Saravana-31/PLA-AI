import type { ReactNode } from "react";
import { Badge, Card, EmptyState } from "../ui";
import { PageContainer } from "./PageContainer";
import { PageHeading } from "./PageHeading";

interface FeaturePlaceholderProps {
  title: string;
  description: string;
  emptyTitle: string;
  emptyDescription: string;
  icon: ReactNode;
  children?: ReactNode;
}

export function FeaturePlaceholder({
  title,
  description,
  emptyTitle,
  emptyDescription,
  icon,
  children,
}: FeaturePlaceholderProps) {
  return (
    <PageContainer>
      <PageHeading title={title} description={description} />
      <Badge variant="info" showDot>
        Planned
      </Badge>
      {children ?? (
        <Card>
          <EmptyState title={emptyTitle} description={emptyDescription} icon={icon} />
        </Card>
      )}
    </PageContainer>
  );
}
