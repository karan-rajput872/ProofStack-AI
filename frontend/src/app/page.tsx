import Link from "next/link";
import {
  ArrowRight,
  Database,
  FileSearch,
  GitCompare,
  ShieldCheck,
} from "lucide-react";

const PILLARS = [
  {
    icon: Database,
    title: "Persistent Shared Blackboard",
    description:
      "Agents read source material once and write typed observations, analyses, and gaps to structured state that survives across sessions.",
  },
  {
    icon: FileSearch,
    title: "Source-Grounded Provenance",
    description:
      "Every claim links back to its originating document, section, and evidence snippet rather than unverified model memory.",
  },
  {
    icon: GitCompare,
    title: "Contradiction & Gap Detection",
    description:
      "Conflicting findings automatically surface as disputed entries while open questions block premature synthesis.",
  },
  {
    icon: ShieldCheck,
    title: "Convergence-Gated Reports",
    description:
      "Deterministic and adversarial checks verify source coverage and signal closure before producing a final report.",
  },
];

export default function HomePage() {
  return (
    <div className="space-y-12 py-4">
      <section className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-6 sm:p-10">
        <div className="max-w-3xl space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-violet-500/30 bg-violet-500/10 px-3 py-1 text-xs font-medium text-violet-300">
            <span>IRYS Presents Prove &amp; Build</span>
            <span className="text-zinc-500">•</span>
            <span>Challenge 02</span>
          </div>

          <h1 className="text-3xl font-semibold tracking-tight text-zinc-50 sm:text-4xl">
            From AI-generated answers to evidence-backed intelligence.
          </h1>

          <p className="text-base leading-relaxed text-zinc-400">
            ProofStack AI is an evidence-first autonomous research workspace
            built on the Irys Stateful Swarms architecture. Coordinate
            specialized agents around a persistent shared blackboard, track
            every claim to its source, and surface contradictions before
            conclusions are written.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-2 rounded-lg bg-violet-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-violet-500"
            >
              Open Dashboard
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/research"
              className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-2 text-sm font-medium text-zinc-200 transition-colors hover:border-zinc-600 hover:bg-zinc-800"
            >
              Open Research Workspace
            </Link>
          </div>
        </div>
      </section>

      <section aria-labelledby="architecture-pillars" className="space-y-4">
        <div className="flex items-center justify-between">
          <h2
            id="architecture-pillars"
            className="text-sm font-semibold uppercase tracking-wider text-zinc-400"
          >
            Core Architecture Pillars
          </h2>
          <span className="text-xs text-zinc-500">
            6-Agent Orchestration • Knowledge Graph • Reproducible Reports
          </span>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          {PILLARS.map((pillar) => {
            const Icon = pillar.icon;
            return (
              <div
                key={pillar.title}
                className="rounded-xl border border-zinc-800/90 bg-zinc-900/40 p-5"
              >
                <div className="mb-3 flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-950 text-violet-400">
                  <Icon className="h-4 w-4" />
                </div>
                <h3 className="text-base font-medium text-zinc-100">
                  {pillar.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-zinc-400">
                  {pillar.description}
                </p>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
