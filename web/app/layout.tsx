import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Wirepath: follow the wire, see the path",
  description: "News intelligence on a knowledge graph. Every answer shows its sources and the facts that connect them.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#faf8f4] text-stone-900 antialiased">{children}</body>
    </html>
  );
}
