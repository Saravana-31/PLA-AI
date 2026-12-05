import { colors, spacing, typography } from "@pla-ai/design-tokens";
import { Badge, Card } from "../../../components/ui";

const sections = [
  ["Appearance", "Theme and display preferences will be available here."],
  ["Account", "Account options will be available when authentication is introduced."],
  ["Privacy", "Privacy controls are planned for a future milestone."],
  ["Data management", "Data export and deletion controls are not available yet."],
  ["About PLA-AI", "Personal Life Intelligence Assistant."],
] as const;

export default function SettingsPage() {
  return (
    <div className="space-y-5">
      <p className="max-w-2xl" style={{ color: colors.muted }}>
        Settings are visual placeholders; preferences are not saved or applied.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        {sections.map(([title, description]) => (
          <Card key={title}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2
                style={{
                  color: colors.text,
                  fontSize: typography.body.fontSize,
                  fontWeight: typography.heading3.fontWeight,
                }}
              >
                {title}
              </h2>
              <Badge variant="neutral">{title === "About PLA-AI" ? "About" : "Planned"}</Badge>
            </div>
            <p
              style={{
                color: colors.muted,
                fontSize: typography.body.fontSize,
                paddingTop: spacing.xs,
              }}
            >
              {description}
            </p>
          </Card>
        ))}
      </div>
    </div>
  );
}
