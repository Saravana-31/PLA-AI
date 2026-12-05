import { Brain } from "lucide-react-native";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../../components/layout/FeaturePlaceholder";

export default function MemoryScreen() {
  return (
    <FeaturePlaceholder
      description="Personal memory management is planned for a future milestone."
      emptyDescription="Saving, organizing, and recalling personal knowledge are not available yet."
      emptyTitle="Personal Memory is planned"
      icon={<Brain color={colors.primary} size={28} />}
      title="Personal Memory"
    />
  );
}
