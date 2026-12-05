import { colors } from "@pla-ai/design-tokens";

export interface DividerProps {
  orientation?: "horizontal" | "vertical";
  className?: string;
}

export function Divider({ orientation = "horizontal", className = "" }: DividerProps) {
  return (
    <div
      aria-orientation={orientation}
      className={
        orientation === "horizontal"
          ? `h-px w-full ${className}`
          : `h-full w-px self-stretch ${className}`
      }
      role="separator"
      style={{ backgroundColor: colors.border }}
    />
  );
}
