import { Brain } from "lucide-react";
import { colors } from "@pla-ai/design-tokens";
import { FeaturePlaceholder } from "../../../components/layout/FeaturePlaceholder";

export default function MemoryPage() {
  return (
    <FeaturePlaceholder
      description="Personal memory management is planned for a future milestone."
      emptyDescription="Saving, organizing, and recalling personal knowledge are not available yet."
      emptyTitle="Personal Memory is planned"
      icon={<Brain aria-hidden="true" color={colors.primary} size={28} />}
    />
  );
}
