export const radius = {
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
} as const;

export type RadiusToken = keyof typeof radius;
