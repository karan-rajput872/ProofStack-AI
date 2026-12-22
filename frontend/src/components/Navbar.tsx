"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Layers, LogOut, Menu, UserCheck, X } from "lucide-react";
import { useEffect, useState } from "react";

import {
  createGuestSession,
  getCurrentIdentity,
  logoutUser,
  type AuthPrincipalInfo,
} from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/research", label: "Research Workspace" },
  { href: "/knowledge-graph", label: "Knowledge Graph" },
];

export function Navbar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [identity, setIdentity] = useState<AuthPrincipalInfo | null>(null);
  const [authBusy, setAuthBusy] = useState(false);

  useEffect(() => {
    getCurrentIdentity()
      .then((info) => setIdentity(info))
      .catch(() => setIdentity(null));
  }, []);

  async function handleEnterDemo() {
    setAuthBusy(true);
    try {
      const res = await createGuestSession();
      setIdentity({
        workspace_id: res.workspace_id,
        auth_method: "jwt_guest",
        user_id: res.user_id,
        is_guest: true,
      });
    } catch {
      // ignore if backend unavailable
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogout() {
    setAuthBusy(true);
    try {
      await logoutUser();
      setIdentity(null);
    } catch {
      // ignore
    } finally {
      setAuthBusy(false);
    }
  }

  return (
    <header className="sticky top-0 z-40 border-b border-zinc-800/80 bg-zinc-950/90 backdrop-blur-sm">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
        <Link
          href="/"
          className="flex items-center gap-2.5 text-sm font-semibold tracking-tight text-zinc-100"
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-md border border-violet-500/30 bg-violet-500/10 text-violet-400">
            <Layers className="h-4 w-4" />
          </span>
          <span>ProofStack AI</span>
          <span className="rounded border border-zinc-800 bg-zinc-900 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-zinc-400">
            Phase 1
          </span>
        </Link>

        <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded-md px-3 py-1.5 text-sm transition-colors ${
                  active
                    ? "bg-zinc-800/90 font-medium text-zinc-100"
                    : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                }`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          {identity && identity.auth_method !== "dev_default" ? (
            <div className="hidden items-center gap-2 sm:flex">
              <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[11px] font-medium text-emerald-300">
                <UserCheck className="h-3 w-3" />
                {identity.is_guest ? "Guest" : "User"}: {identity.workspace_id}
              </span>
              <button
                type="button"
                disabled={authBusy}
                onClick={() => void handleLogout()}
                aria-label="Log out"
                className="inline-flex items-center gap-1 rounded-md border border-zinc-800 px-2 py-1 text-[11px] text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
              >
                <LogOut className="h-3 w-3" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              disabled={authBusy}
              onClick={() => void handleEnterDemo()}
              className="hidden rounded-md border border-violet-500/40 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-300 hover:bg-violet-500/20 sm:inline-flex"
            >
              Enter Demo
            </button>
          )}

          <button
            type="button"
            aria-label="Toggle navigation menu"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen((prev) => !prev)}
            className="inline-flex items-center justify-center rounded-md border border-zinc-800 p-1.5 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100 md:hidden"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <nav
          aria-label="Mobile"
          className="border-t border-zinc-800/80 bg-zinc-950 px-4 py-3 md:hidden"
        >
          <div className="flex flex-col gap-1">
            {NAV_ITEMS.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMobileOpen(false)}
                  className={`rounded-md px-3 py-2 text-sm transition-colors ${
                    active
                      ? "bg-zinc-800/90 font-medium text-zinc-100"
                      : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>
        </nav>
      )}
    </header>
  );
}
