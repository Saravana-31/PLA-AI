import { colors, typography } from "@pla-ai/design-tokens";

export type LoadingIndicatorSize = "sm" | "md" | "lg";

export interface LoadingIndicatorProps {
  size?: LoadingIndicatorSize;
  label?: string;
  className?: string;
}

const sizes: Record<LoadingIndicatorSize, number> = { sm: 18, md: 26, lg: 36 };

export function LoadingIndicator({
  size = "md",
  label = "Loading",
  className = "",
}: LoadingIndicatorProps) {
  return (
    <span
      aria-label={label}
      className={`inline-flex shrink-0 animate-spin rounded-full border-2 border-r-transparent ${className}`}
      role="status"
      style={{
        width: sizes[size],
        height: sizes[size],
        borderColor: colors.primary,
        borderRightColor: "transparent",
        fontFamily: typography.fontFamily.web,
      }}
    >
      <span className="sr-only">{label}</span>
    </span>
  );
}
