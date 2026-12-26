"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Layers, LogIn, LogOut, Menu, UserCheck, X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import {
  AUTH_CHANGE_EVENT,
  createGuestSession,
  getCurrentIdentity,
  loginUser,
  logoutUser,
  registerUser,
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
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authTab, setAuthTab] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  function syncIdentity() {
    getCurrentIdentity()
      .then((info) => setIdentity(info))
      .catch(() => setIdentity(null));
  }

  useEffect(() => {
    syncIdentity();
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<AuthPrincipalInfo | null | undefined>).detail;
      if (detail !== undefined) {
        setIdentity(detail);
      } else {
        syncIdentity();
      }
    };
    window.addEventListener(AUTH_CHANGE_EVENT, handler);
    return () => window.removeEventListener(AUTH_CHANGE_EVENT, handler);
  }, []);

  useEffect(() => {
    if (!authModalOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAuthModalOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [authModalOpen]);

  async function handleEnterDemo() {
    setAuthBusy(true);
    setAuthError(null);
    try {
      const res = await createGuestSession();
      setIdentity({
        workspace_id: res.workspace_id,
        auth_method: "jwt_guest",
        user_id: res.user_id,
        is_guest: true,
      });
      setMobileOpen(false);
    } catch (err: unknown) {
      setAuthError(err instanceof Error ? err.message : "Unable to start demo session.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleAuthSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!email.trim() || !password) return;
    setAuthBusy(true);
    setAuthError(null);
    try {
      const res =
        authTab === "login"
          ? await loginUser(email.trim(), password)
          : await registerUser(email.trim(), password, displayName.trim() || undefined);
      setIdentity({
        workspace_id: res.workspace_id,
        auth_method: "jwt_user",
        user_id: res.user_id,
        is_guest: false,
      });
      setAuthModalOpen(false);
      setPassword("");
      setMobileOpen(false);
    } catch (err: unknown) {
      setAuthError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function handleLogout() {
    setAuthBusy(true);
    try {
      await logoutUser();
      setIdentity(null);
      setMobileOpen(false);
    } catch {
      // ignore
    } finally {
      setAuthBusy(false);
    }
  }

  const isSignedIn = Boolean(identity && identity.auth_method !== "dev_default");

  return (
    <>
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
              Research OS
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
            {isSignedIn && identity ? (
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
              <div className="hidden items-center gap-1.5 sm:flex">
                <button
                  type="button"
                  disabled={authBusy}
                  onClick={() => void handleEnterDemo()}
                  className="inline-flex rounded-md border border-violet-500/40 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-300 hover:bg-violet-500/20 disabled:opacity-50"
                >
                  Enter Demo
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthError(null);
                    setAuthModalOpen(true);
                  }}
                  className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                >
                  <LogIn className="h-3 w-3" />
                  Sign In
                </button>
              </div>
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
              <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-zinc-800/80 pt-3">
                {isSignedIn && identity ? (
                  <>
                    <span className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-xs text-emerald-300">
                      <UserCheck className="h-3.5 w-3.5" />
                      {identity.is_guest ? "Guest" : "User"}: {identity.workspace_id}
                    </span>
                    <button
                      type="button"
                      disabled={authBusy}
                      onClick={() => void handleLogout()}
                      className="inline-flex items-center gap-1 rounded-md border border-zinc-700 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-900"
                    >
                      <LogOut className="h-3.5 w-3.5" />
                      Log out
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      type="button"
                      disabled={authBusy}
                      onClick={() => void handleEnterDemo()}
                      className="inline-flex rounded-md border border-violet-500/40 bg-violet-500/10 px-3 py-1.5 text-xs font-medium text-violet-300 hover:bg-violet-500/20"
                    >
                      Enter Demo
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setAuthError(null);
                        setAuthModalOpen(true);
                      }}
                      className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                    >
                      <LogIn className="h-3.5 w-3.5" />
                      Sign In
                    </button>
                  </>
                )}
              </div>
            </div>
          </nav>
        )}
      </header>

      {authModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Workspace Authentication"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
        >
          <div className="w-full max-w-md rounded-xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl">
            <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setAuthTab("login");
                    setAuthError(null);
                  }}
                  className={`rounded-md px-3 py-1 text-xs font-medium ${
                    authTab === "login"
                      ? "bg-violet-600 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthTab("register");
                    setAuthError(null);
                  }}
                  className={`rounded-md px-3 py-1 text-xs font-medium ${
                    authTab === "register"
                      ? "bg-violet-600 text-white"
                      : "text-zinc-400 hover:text-zinc-200"
                  }`}
                >
                  Register
                </button>
              </div>
              <button
                type="button"
                aria-label="Close authentication dialog"
                onClick={() => setAuthModalOpen(false)}
                className="rounded p-1 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleAuthSubmit} className="mt-4 space-y-3">
              {authError && (
                <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-2.5 text-xs text-rose-300">
                  {authError}
                </p>
              )}
              {authTab === "register" && (
                <div>
                  <label htmlFor="auth-display-name" className="block text-xs text-zinc-400">
                    Display Name (optional)
                  </label>
                  <input
                    id="auth-display-name"
                    type="text"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
                  />
                </div>
              )}
              <div>
                <label htmlFor="auth-email" className="block text-xs text-zinc-400">
                  Email
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="auth-password" className="block text-xs text-zinc-400">
                  Password
                </label>
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={8}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm text-zinc-100 focus:border-violet-500 focus:outline-none"
                />
              </div>
              <button
                type="submit"
                disabled={authBusy}
                className="w-full rounded-lg bg-violet-600 py-2 text-sm font-medium text-white hover:bg-violet-500 disabled:opacity-50"
              >
                {authBusy ? "Authenticating..." : authTab === "login" ? "Sign In" : "Create Account"}
              </button>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
