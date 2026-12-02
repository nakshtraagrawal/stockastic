import type { Metadata } from "next";
import { Suspense } from "react";
import "./globals.css";
import TopBar from "@/components/TopBar";
import Watchlist from "@/components/Watchlist";

export const metadata: Metadata = {
  title: "Stockastic",
  description: "Multi-agent market analysis with a deterministic risk rulebook (paper trading)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="flex h-screen flex-col overflow-hidden">
        <TopBar />
        <div className="flex min-h-0 flex-1">
          <Suspense><Watchlist /></Suspense>
          <main className="min-w-0 flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1280px] p-5">{children}</div>
          </main>
        </div>
      </body>
    </html>
  );
}
