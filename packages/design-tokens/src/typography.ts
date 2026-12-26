export const typography = {
  fontFamily: {
    web: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    native: "System",
  },
  hero: { fontSize: 44, fontWeight: "800" },
  heading1: { fontSize: 32, fontWeight: "700" },
  heading2: { fontSize: 22, fontWeight: "600" },
  heading3: { fontSize: 16, fontWeight: "600" },
  body: { fontSize: 14, fontWeight: "400" },
  caption: { fontSize: 12, fontWeight: "400" },
} as const;

export type TypographyToken = keyof typeof typography;
