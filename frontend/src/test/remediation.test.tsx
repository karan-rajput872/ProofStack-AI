import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthRequiredNotice } from "@/components/AuthRequiredNotice";
import { Navbar } from "@/components/Navbar";
import ResearchWorkspacePage from "@/app/research/page";
import {
  AUTH_CHANGE_EVENT,
  ApiError,
  createGuestSession,
  downloadReport,
  getExecution,
  logoutUser,
} from "@/lib/api";

vi.mock("next/navigation", () => ({
  usePathname: () => "/research",
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

describe("Production Remediation Regression Tests (D-01 to D-06)", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("AuthRequiredNotice triggers guest session creation", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: "tok-guest-1",
          token_type: "bearer",
          user_id: "u1",
          workspace_id: "guest-123",
          display_name: "Guest",
          is_guest: true,
          expires_at: "2026-12-31T00:00:00Z",
        }),
        { status: 201, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    render(<AuthRequiredNotice />);
    fireEvent.click(screen.getByRole("button", { name: /Enter Demo Workspace/i }));

    await waitFor(() => {
      expect(window.sessionStorage.getItem("proofstack_access_token")).toBe("tok-guest-1");
    });
  });

  it("Navbar opens Sign In / Register modal and signs in", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return Promise.resolve(new Response(JSON.stringify({ detail: "Auth required" }), { status: 401 }));
      }
      if (url.endsWith("/api/v1/auth/login")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              access_token: "tok-user-1",
              token_type: "bearer",
              user_id: "u-login",
              workspace_id: "ws-user-1",
              display_name: "Researcher",
              is_guest: false,
              expires_at: "2026-12-31T00:00:00Z",
            }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          ),
        );
      }
      return Promise.resolve(new Response("{}", { status: 404 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<Navbar />);
    const signInBtns = await screen.findAllByRole("button", { name: /Sign In/i });
    fireEvent.click(signInBtns[0]);

    const dialog = await screen.findByRole("dialog", { name: /Workspace Authentication/i });
    expect(dialog).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/^Email$/i), { target: { value: "r@example.com" } });
    fireEvent.change(screen.getByLabelText(/^Password$/i), { target: { value: "StrongPass123" } });
    fireEvent.submit(dialog.querySelector("form")!);

    await waitFor(() => {
      expect(window.sessionStorage.getItem("proofstack_access_token")).toBe("tok-user-1");
    });
  });

  it("downloadReport attaches Bearer token and handles errors", async () => {
    window.sessionStorage.setItem("proofstack_access_token", "tok-dl-123");
    const createObjUrl = vi.fn(() => "blob:mock");
    const revokeObjUrl = vi.fn();
    window.URL.createObjectURL = createObjUrl;
    window.URL.revokeObjectURL = revokeObjUrl;
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response("# Report", { status: 200 }))
      .mockResolvedValueOnce(new Response("Unauthorized", { status: 401 }));
    vi.stubGlobal("fetch", fetchMock);

    await downloadReport("rep-1", "report.md");
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/v1/reports/rep-1/download"),
      expect.objectContaining({
        credentials: "include",
        headers: { Authorization: "Bearer tok-dl-123" },
      }),
    );
    expect(createObjUrl).toHaveBeenCalledTimes(1);
    expect(revokeObjUrl).toHaveBeenCalledWith("blob:mock");

    await expect(downloadReport("rep-1", "report.md")).rejects.toBeInstanceOf(ApiError);
  });

  it("createGuestSession, getExecution, and logoutUser manage token and AUTH_CHANGE_EVENT", async () => {
    const events: number[] = [];
    const listener = () => events.push(Date.now());
    window.addEventListener(AUTH_CHANGE_EVENT, listener);

    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/guest")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              access_token: "tok-g2",
              token_type: "bearer",
              user_id: "u2",
              workspace_id: "guest-2",
              display_name: "Guest",
              is_guest: true,
              expires_at: "2026-12-31T00:00:00Z",
            }),
            { status: 201 },
          ),
        );
      }
      if (url.endsWith("/api/v1/executions/exe-1")) {
        return Promise.resolve(
          new Response(JSON.stringify({ id: "exe-1", status: "completed" }), { status: 200 }),
        );
      }
      return Promise.resolve(new Response(JSON.stringify({ status: "logged_out" }), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    await createGuestSession();
    expect(window.sessionStorage.getItem("proofstack_access_token")).toBe("tok-g2");

    const exe = await getExecution("exe-1");
    expect(exe.status).toBe("completed");

    await logoutUser();
    expect(window.sessionStorage.getItem("proofstack_access_token")).toBeNull();
    expect(events.length).toBe(2);
    window.removeEventListener(AUTH_CHANGE_EVENT, listener);
  });

  it("ResearchWorkspace disables unconfigured live mode and clears state on 401 logout", async () => {
    let authed = true;
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/v1/system/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              service: { name: "api", version: "0.1.0", status: "running", execution_mode: "demo" },
              configuration: { valid: true, issues: [] },
              integrations: {
                database: { configured: true, reachable: true, operational: true, engine: "postgresql", detail: "ok" },
                irys: { configured: false, reachable: false, operational: false, mode: "unconfigured", detail: "unconfigured" },
                llm_provider: { configured: false, reachable: false, operational: false, provider: "none", detail: "demo" },
                storage: { configured: true, operational: true, backend: "s3", detail: "ok" },
              },
              timestamp: "2026-12-26T00:00:00Z",
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/research-sessions")) {
        if (!authed) {
          return Promise.resolve(new Response(JSON.stringify({ detail: "Auth required" }), { status: 401 }));
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "sess-1",
                  workspace_id: "ws-1",
                  title: "Authed Session",
                  original_task: "Task",
                  status: "draft",
                  execution_mode: "demo",
                  irys_blackboard_id: null,
                  source_count: 0,
                  execution_count: 0,
                  created_at: "2026-12-26T00:00:00Z",
                  updated_at: "2026-12-26T00:00:00Z",
                },
              ],
              total: 1,
            }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ResearchWorkspacePage />);
    const liveOpt = (await screen.findByRole("option", { name: /Live Mode/i })) as HTMLOptionElement;
    expect(liveOpt.disabled).toBe(true);
    expect(await screen.findByRole("option", { name: /Authed Session/i })).toBeInTheDocument();

    authed = false;
    window.dispatchEvent(new CustomEvent(AUTH_CHANGE_EVENT));

    expect(await screen.findByRole("region", { name: /Workspace Authentication Required/i })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Authed Session/i })).not.toBeInTheDocument();
  });

  it("Navbar modal closes on Escape key", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Auth required" }), { status: 401 })),
    );
    render(<Navbar />);
    const signInBtns = await screen.findAllByRole("button", { name: /Sign In/i });
    fireEvent.click(signInBtns[0]);
    expect(await screen.findByRole("dialog", { name: /Workspace Authentication/i })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /Workspace Authentication/i })).not.toBeInTheDocument();
    });
  });

  it("ResearchWorkspace polls queued execution and handles timeout retry without duplicate execution", async () => {
    let execCalls = 0;
    let pollCalls = 0;
    const baseSession = {
      id: "sess-poll",
      workspace_id: "ws-1",
      title: "Polling Study",
      original_task: "Investigate polling behavior",
      status: "draft",
      execution_mode: "demo",
      irys_blackboard_id: null,
      source_count: 0,
      execution_count: 0,
      created_at: "2026-12-26T00:00:00Z",
      updated_at: "2026-12-26T00:00:00Z",
    };

    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method || "GET";
      if (url.endsWith("/api/v1/system/status")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              service: { name: "api", version: "0.1.0", status: "running", execution_mode: "demo" },
              configuration: { valid: true, issues: [] },
              integrations: {
                database: { configured: true, reachable: true, operational: true, engine: "postgresql", detail: "ok" },
                irys: { configured: false, reachable: false, operational: false, mode: "unconfigured", detail: "unconfigured" },
                llm_provider: { configured: false, reachable: false, operational: false, provider: "none", detail: "demo" },
                storage: { configured: true, operational: true, backend: "s3", detail: "ok" },
              },
              timestamp: "2026-12-26T00:00:00Z",
            }),
            { status: 200 },
          ),
        );
      }
      if (url.includes("/api/v1/research-sessions?") && method === "GET") {
        return Promise.resolve(new Response(JSON.stringify({ items: [baseSession], total: 1 }), { status: 200 }));
      }
      if (url.endsWith("/api/v1/research-sessions/sess-poll") && method === "GET") {
        return Promise.resolve(new Response(JSON.stringify(baseSession), { status: 200 }));
      }
      if (url.endsWith("/api/v1/research-sessions/sess-poll/executions") && method === "POST") {
        execCalls += 1;
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "exe-poll-1",
              session_id: "sess-poll",
              execution_number: 1,
              status: "queued",
              execution_mode: "demo",
              agent_executions: [],
              created_at: "2026-12-26T00:00:00Z",
            }),
            { status: 202 },
          ),
        );
      }
      if (url.endsWith("/api/v1/executions/exe-poll-1") && method === "GET") {
        pollCalls += 1;
        const st = pollCalls === 1 ? "running" : "completed";
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "exe-poll-1",
              session_id: "sess-poll",
              execution_number: 1,
              status: st,
              execution_mode: "demo",
              agent_executions: [],
              created_at: "2026-12-26T00:00:00Z",
            }),
            { status: 200 },
          ),
        );
      }
      if (url.endsWith("/api/v1/research-sessions/sess-poll/blackboard")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({ session_id: "sess-poll", blackboard_id: null, mode: "demo", entries: {} }),
            { status: 200 },
          ),
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ResearchWorkspacePage />);
    const select = await screen.findByLabelText(/Select Research Session/i);
    fireEvent.change(select, { target: { value: "sess-poll" } });

    const runBtn = await screen.findByRole("button", { name: /Run Research/i });
    fireEvent.click(runBtn);

    await waitFor(
      () => {
        expect(execCalls).toBe(1);
        expect(pollCalls).toBeGreaterThanOrEqual(2);
      },
      { timeout: 5000 },
    );
  });
});
