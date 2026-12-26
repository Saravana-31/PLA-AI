export const colors = {
  background: "#080810",
  surface: "#10101C",
  elevated: "#181827",
  border: "#26263A",
  borderBright: "#3B3B58",
  primary: "#8B5CF6",
  primaryBright: "#A855F7",
  secondary: "#A5B4FC",
  accent: "#22D3EE",
  text: "#F8FAFC",
  muted: "#A1A1B5",
  success: "#34D399",
  warning: "#FBBF24",
  error: "#F87171",
  information: "#60A5FA",
} as const;

export type ColorToken = keyof typeof colors;
