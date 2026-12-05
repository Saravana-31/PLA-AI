import type { Metadata } from "next";
import type { ReactNode } from "react";
import { colors, typography } from "@pla-ai/design-tokens";
import "./globals.css";

export const metadata: Metadata = {
  title: "PLA-AI | Design Foundation",
  description: "Shared PLA-AI design tokens preview",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en">
      <body
        style={{
          backgroundColor: colors.background,
          color: colors.text,
          fontFamily: typography.fontFamily.web,
        }}
      >
        {children}
      </body>
    </html>
  );
}
