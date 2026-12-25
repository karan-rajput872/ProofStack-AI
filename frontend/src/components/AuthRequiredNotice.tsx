"use client";

import { Lock } from "lucide-react";
import { useState } from "react";

import { createGuestSession } from "@/lib/api";

interface AuthRequiredNoticeProps {
  message?: string;
}

export function AuthRequiredNotice({
  message = "Sign in or start a Demo Workspace session to access workspace data.",
}: AuthRequiredNoticeProps) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  async function handleStartDemo() {
    setBusy(true);
    setErr(null);
    try {
      await createGuestSession();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to start demo session.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      role="region"
      aria-label="Workspace Authentication Required"
      className="flex flex-col justify-between gap-3 rounded-xl border border-violet-500/30 bg-violet-500/10 p-4 sm:flex-row sm:items-center"
    >
      <div className="flex items-start gap-2.5 text-xs text-zinc-200">
        <Lock className="mt-0.5 h-4 w-4 shrink-0 text-violet-400" />
        <div>
          <p className="font-medium text-zinc-100">{message}</p>
          {err && <p className="mt-1 text-rose-300">{err}</p>}
        </div>
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={() => void handleStartDemo()}
        className="shrink-0 rounded-lg bg-violet-600 px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-violet-500 disabled:opacity-50"
      >
        {busy ? "Starting..." : "Enter Demo Workspace"}
      </button>
    </div>
  );
}
