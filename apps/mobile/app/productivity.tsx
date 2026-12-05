import { ListTodo } from "lucide-react-native";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../components/layout/FeaturePlaceholder";

export default function ProductivityScreen() {
  return (
    <FeaturePlaceholder
      description="Task and schedule management will be introduced in a future milestone."
      emptyDescription="Productivity tools are planned and are not available yet."
      emptyTitle="Productivity is planned"
      icon={<ListTodo color={colors.primary} size={28} />}
      title="Productivity"
    />
  );
}
