import { ListTodo } from "lucide-react";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../../../components/layout/FeaturePlaceholder";

export default function ProductivityPage() {
  return (
    <FeaturePlaceholder
      description="Task and schedule management will be introduced in a future milestone."
      emptyDescription="Productivity tools are planned and are not available yet."
      emptyTitle="Productivity is planned"
      icon={<ListTodo aria-hidden="true" color={colors.primary} size={28} />}
    />
  );
}
