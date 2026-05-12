import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "学术文献智能审查系统",
  description: "Multi-agent academic literature review system",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN">
      <body className="bg-base text-[#c9d1d9] antialiased">{children}</body>
    </html>
  );
}
