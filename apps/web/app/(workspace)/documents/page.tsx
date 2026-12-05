import { Files } from "lucide-react";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../../../components/layout/FeaturePlaceholder";

export default function DocumentsPage() {
  return (
    <FeaturePlaceholder
      description="Document upload, indexing, and retrieval will be implemented in a later milestone."
      emptyDescription="There are no documents here because document handling is not available yet."
      emptyTitle="Documents are planned"
      icon={<Files aria-hidden="true" color={colors.primary} size={28} />}
    />
  );
}
