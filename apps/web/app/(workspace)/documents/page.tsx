import { Files } from "lucide-react";
import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { DocumentLibrary } from "../../../components/documents/DocumentLibrary";

export default function DocumentsPage() {
  return (
    <div className="space-y-5">
      <header className="space-y-2">
        <div className="flex items-center gap-2">
          <Files aria-hidden="true" color={colors.primary} size={22} />
          <h1
            style={{
              color: colors.text,
              fontSize: typography.heading2.fontSize,
              fontWeight: typography.heading2.fontWeight,
            }}
          >
            Documents
          </h1>
        </div>
        <p style={{ color: colors.muted, paddingBottom: spacing.xs }}>
          Upload private PDF and TXT files to build your personal knowledge base.
        </p>
      </header>
      <DocumentLibrary />
    </div>
  );
}
