import type { Metadata } from "next";
import type { ReactNode } from "react";
import { colors, typography } from "@pla-ai/design-tokens";
import "./globals.css";

export const metadata: Metadata = {
  title: "PLA-AI | Personal Intelligence Workspace",
  description: "A personal intelligence workspace for knowledge, documents, and everyday thinking.",
  icons: {
    icon: "/pla-logo.png",
    apple: "/pla-logo.png",
  },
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
