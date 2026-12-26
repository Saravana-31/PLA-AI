export const glass = {
  primary: {
    background: "rgba(16, 16, 28, 0.72)",
    border: "rgba(255, 255, 255, 0.11)",
    highlight: "rgba(255, 255, 255, 0.16)",
    shadow: "0 24px 48px -18px rgba(0, 0, 0, 0.65)",
  },
  secondary: {
    background: "rgba(24, 24, 39, 0.62)",
    border: "rgba(255, 255, 255, 0.08)",
    highlight: "rgba(255, 255, 255, 0.1)",
    shadow: "0 14px 32px -14px rgba(0, 0, 0, 0.5)",
  },
  floating: {
    background: "rgba(12, 12, 22, 0.82)",
    border: "rgba(139, 92, 246, 0.28)",
    highlight: "rgba(168, 85, 247, 0.22)",
    shadow: "0 20px 50px -12px rgba(0, 0, 0, 0.75)",
  },
  highlight: {
    background:
      "linear-gradient(135deg, rgba(139, 92, 246, 0.18) 0%, rgba(16, 16, 28, 0.82) 55%, rgba(34, 211, 238, 0.12) 100%)",
    border: "rgba(168, 85, 247, 0.38)",
    highlight: "rgba(34, 211, 238, 0.24)",
    shadow: "0 24px 56px -16px rgba(139, 92, 246, 0.32)",
  },
} as const;

export type GlassVariant = keyof typeof glass;
