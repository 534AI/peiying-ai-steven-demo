import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "培英 AI 行政平台 - Steven",
  description: "香港培英中学 校务处 Steven 行政文员 AI 数智化子系统",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-Hant">
      <body>{children}</body>
    </html>
  );
}
