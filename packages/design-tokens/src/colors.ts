export const colors = {
  background: "#0B0F19",
  surface: "#111827",
  elevated: "#1A2233",
  border: "#273449",
  primary: "#818CF8",
  secondary: "#A5B4FC",
  text: "#F3F4F6",
  muted: "#9CA3AF",
  success: "#34D399",
  warning: "#FBBF24",
  error: "#F87171",
  information: "#60A5FA",
} as const;

export type ColorToken = keyof typeof colors;
