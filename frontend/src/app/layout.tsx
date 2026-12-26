import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import { Navbar } from "@/components/Navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "ProofStack AI — Evidence-Backed Autonomous Research",
  description:
    "Evidence-first autonomous research workspace built on multi-agent orchestration, Knowledge Graph intelligence, and reproducible reports.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="flex min-h-screen flex-col bg-zinc-950 text-zinc-100 antialiased">
        <Navbar />
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
          {children}
        </main>
        <footer className="border-t border-zinc-800/80 bg-zinc-950/80">
          <div className="mx-auto flex max-w-6xl flex-col items-start justify-between gap-3 px-4 py-5 text-xs text-zinc-500 sm:flex-row sm:items-center sm:px-6">
            <p>
              ProofStack AI — Evidence-first autonomous research (MIT License)
            </p>
            <div className="flex flex-wrap items-center gap-4">
              <Link href="/dashboard" className="hover:text-zinc-300">
                Dashboard
              </Link>
              <Link href="/research" className="hover:text-zinc-300">
                Research Workspace
              </Link>
              <Link href="/knowledge-graph" className="hover:text-zinc-300">
                Knowledge Graph
              </Link>
              <a
                href="https://github.com/karan-rajput872/ProofStack-AI"
                target="_blank"
                rel="noreferrer"
                className="hover:text-zinc-300"
              >
                GitHub
              </a>
            </div>
          </div>
        </footer>
      </body>
    </html>
  );
}
