import { Files } from "lucide-react-native";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../../components/layout/FeaturePlaceholder";

export default function DocumentsScreen() {
  return (
    <FeaturePlaceholder
      description="Document upload, indexing, and retrieval will be implemented in a later milestone."
      emptyDescription="There are no documents here because document handling is not available yet."
      emptyTitle="Documents are planned"
      icon={<Files color={colors.primary} size={28} />}
      title="Documents"
    />
  );
}
