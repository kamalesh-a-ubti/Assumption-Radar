import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Assumption Radar",
  description: "Role-based decision and assumption tracking platform.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
