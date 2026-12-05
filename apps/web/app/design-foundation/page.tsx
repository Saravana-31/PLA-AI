import { colors, radius, spacing, typography } from "@pla-ai/design-tokens";
import Link from "next/link";

const palette = Object.entries(colors);
const typeSamples = [
  ["Heading 1", typography.heading1],
  ["Heading 2", typography.heading2],
  ["Heading 3", typography.heading3],
  ["Body", typography.body],
  ["Caption", typography.caption],
] as const;
const spacingSamples = Object.entries(spacing);
const radiusSamples = Object.entries(radius);

export default function DesignFoundationPage() {
  return (
    <main
      className="mx-auto min-h-screen w-full max-w-6xl px-5 py-12 sm:px-8 sm:py-16"
      style={{ padding: `${spacing["2xl"] * 2}px ${spacing.xl}px` }}
    >
      <header className="mb-10">
        <h1
          style={{
            fontSize: typography.heading1.fontSize,
            fontWeight: typography.heading1.fontWeight,
          }}
        >
          PLA-AI
        </h1>
        <p className="mt-2" style={{ color: colors.muted, fontSize: typography.body.fontSize }}>
          Shared design foundation
        </p>
        <Link
          className="mt-3 inline-flex min-h-11 items-center underline underline-offset-4 focus-visible:outline focus-visible:outline-2"
          href="/design-system"
          style={{ color: colors.secondary, outlineColor: colors.primary }}
        >
          Open the UI component playground
        </Link>
        <Link
          className="mt-3 inline-flex min-h-11 items-center underline underline-offset-4 focus-visible:outline focus-visible:outline-2"
          href="/"
          style={{ color: colors.secondary, outlineColor: colors.primary }}
        >
          Return to PLA-AI home
        </Link>
      </header>

      <section className="mb-10">
        <h2 className="mb-4" style={sectionHeadingStyle}>
          Color palette
        </h2>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {palette.map(([name, value]) => (
            <div key={name} className="p-3" style={cardStyle}>
              <div
                className="mb-3 h-12 w-full"
                style={{ backgroundColor: value, borderRadius: radius.sm }}
              />
              <p style={{ fontSize: typography.body.fontSize }}>{name}</p>
              <p style={{ color: colors.muted, fontSize: typography.caption.fontSize }}>{value}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="mb-10">
        <h2 className="mb-4" style={sectionHeadingStyle}>
          Typography
        </h2>
        <div className="space-y-4 p-5" style={cardStyle}>
          {typeSamples.map(([name, style]) => (
            <p key={name} style={{ fontSize: style.fontSize, fontWeight: style.fontWeight }}>
              {name} sample
            </p>
          ))}
        </div>
      </section>

      <section className="mb-10">
        <h2 className="mb-4" style={sectionHeadingStyle}>
          Spacing
        </h2>
        <div className="space-y-3 p-5" style={cardStyle}>
          {spacingSamples.map(([name, value]) => (
            <div key={name} className="flex items-center gap-4">
              <span className="w-16" style={{ fontSize: typography.caption.fontSize }}>
                {name}: {value}
              </span>
              <div
                className="h-3"
                style={{
                  width: value * 4,
                  backgroundColor: colors.primary,
                  borderRadius: radius.sm,
                }}
              />
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2 className="mb-4" style={sectionHeadingStyle}>
          Radius
        </h2>
        <div className="flex flex-wrap gap-3">
          {radiusSamples.map(([name, value]) => (
            <div
              key={name}
              className="flex min-h-20 min-w-24 items-center justify-center p-4"
              style={{
                backgroundColor: colors.elevated,
                border: `1px solid ${colors.border}`,
                borderRadius: value,
                fontSize: typography.caption.fontSize,
              }}
            >
              {name}: {value}
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}

const sectionHeadingStyle = {
  color: colors.secondary,
  fontSize: typography.heading3.fontSize,
  fontWeight: typography.heading3.fontWeight,
};

const cardStyle = {
  backgroundColor: colors.surface,
  border: `1px solid ${colors.border}`,
  borderRadius: radius.lg,
};
