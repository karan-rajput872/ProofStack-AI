"""Adapter boundary for Irys Stateful Swarms / @iqidis/blackboard-mcp.

Maps ProofStack AI application operations to the real @iqidis/blackboard-mcp
14-tool MCP server over stdio (when configured in live/mcp_stdio mode), and
provides an isolated deterministic DemoBlackboardStore for demo mode.

IMPORTANT: @iqidis/blackboard-mcp persists state locally as JSON files under
`.blackboard/<id>/state.json`. It does NOT write to a blockchain or remote DB.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import shutil
from typing import Any, Coroutine, TypeVar
import uuid

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.config import Settings
from app.schemas.blackboard import (
    AppEntryType,
    BlackboardEntryCreate,
    BlackboardEntryView,
    BlackboardSignalView,
    BlackboardStateView,
    NativeBlackboardType,
)

APP_TO_NATIVE_ENTRY_TYPE: dict[AppEntryType, NativeBlackboardType] = {
    "research_objective": "strategy",
    "task_decomposition": "strategy",
    "agent_finding": "observation",
    "evidence_reference": "observation",
    "claim": "analysis",
    "contradiction": "analysis",
    "research_gap": "gap",
    "signal": "gap",
    "decision": "strategy",
    "execution_summary": "analysis",
}

NATIVE_SUPPORTED_TOOLS = (
    "bb_create",
    "bb_add_document",
    "bb_add_entries",
    "bb_add_signal",
    "bb_get_state",
    "bb_mark_read",
    "bb_search",
    "bb_convergence",
    "bb_synthesis",
    "bb_iterate",
    "bb_snapshot",
    "bb_list",
    "bb_diagram",
    "bb_export",
)


@dataclass(frozen=True)
class IrysStatus:
    configured: bool
    reachable: bool
    operational: bool
    mode: str
    detail: str


class IrysIntegrationError(RuntimeError):
    """Raised when a live Irys MCP operation fails or transport is unavailable."""


_T = TypeVar("_T")


def _run_coro(coro: Coroutine[Any, Any, _T], timeout_seconds: float = 20.0) -> _T:
    """Run an async MCP coroutine safely whether or not an event loop is already running."""

    async def _with_timeout() -> _T:
        return await asyncio.wait_for(coro, timeout=timeout_seconds)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(_with_timeout())

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(_with_timeout())).result(
            timeout=timeout_seconds + 2.0
        )


def _parse_mcp_json(result: Any) -> dict[str, Any]:
    """Extract JSON payload from an MCP CallToolResult."""
    if not result.content:
        raise IrysIntegrationError("MCP tool returned empty content.")
    raw_text = getattr(result.content[0], "text", None)
    if not raw_text:
        raise IrysIntegrationError("MCP tool response did not contain text content.")
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise IrysIntegrationError("MCP tool returned non-JSON output.") from exc
    if isinstance(parsed, dict) and "error" in parsed:
        raise IrysIntegrationError(str(parsed["error"]))
    return parsed


def _map_entry_to_native(entry: BlackboardEntryCreate) -> dict[str, Any]:
    native_type = APP_TO_NATIVE_ENTRY_TYPE[entry.entry_type]
    tags = list(dict.fromkeys([f"proofstack:{entry.entry_type}", *entry.tags]))
    payload: dict[str, Any] = {
        "type": native_type,
        "content": entry.content,
        "confidence": entry.confidence,
        "tags": tags,
    }
    if entry.label:
        payload["label"] = entry.label
    if entry.source:
        payload["source"] = {
            "document": entry.source.document,
            **({"section": entry.source.section} if entry.source.section else {}),
            **({"evidence": entry.source.evidence} if entry.source.evidence else {}),
        }
    if entry.opens_questions:
        payload["opens_questions"] = entry.opens_questions
    if entry.supports_entries:
        payload["supports_entries"] = entry.supports_entries
    if entry.contradicts_entries:
        payload["contradicts_entries"] = entry.contradicts_entries
    if entry.addresses_signals:
        payload["addresses_signals"] = entry.addresses_signals
    return payload


def _extract_app_type(tags: list[str] | None) -> str | None:
    if not tags:
        return None
    for tag in tags:
        if tag.startswith("proofstack:"):
            return tag.split(":", 1)[1]
    return None


class McpBlackboardClient:
    """Real stdio MCP client talking to @iqidis/blackboard-mcp."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _server_params(self) -> StdioServerParameters:
        bb_root = str(Path(self._settings.irys_blackboard_dir).resolve())
        Path(bb_root).mkdir(parents=True, exist_ok=True)
        env = {
            "BLACKBOARD_MCP_OUTPUT": "json",
            "CLAUDE_PROJECT_DIR": bb_root,
        }
        if self._settings.irys_mcp_server_path:
            node_bin = shutil.which("node") or "node"
            return StdioServerParameters(
                command=node_bin,
                args=[self._settings.irys_mcp_server_path],
                env=env,
            )
        npx_bin = shutil.which("npx.cmd") or shutil.which("npx") or "npx"
        return StdioServerParameters(
            command=npx_bin,
            args=["-y", "@iqidis/blackboard-mcp"],
            env=env,
        )

    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        params = self._server_params()
        try:
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments)
                    return _parse_mcp_json(result)
        except IrysIntegrationError:
            raise
        except Exception as exc:
            raise IrysIntegrationError(
                f"Blackboard MCP transport failed during '{tool_name}': {type(exc).__name__}"
            ) from exc

    async def list_tools(self) -> list[str]:
        params = self._server_params()
        try:
            async with stdio_client(params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools_resp = await session.list_tools()
                    return [t.name for t in tools_resp.tools]
        except Exception as exc:
            raise IrysIntegrationError(
                f"Unable to list Blackboard MCP tools: {type(exc).__name__}"
            ) from exc


class DemoBlackboardStore:
    """Isolated local JSON store with durable DB backup for ephemeral container recovery."""

    def __init__(self, root_dir: str, settings: Settings | None = None) -> None:
        self._root = Path(root_dir) / "demo"
        self._root.mkdir(parents=True, exist_ok=True)
        self._settings = settings

    def _path(self, bb_id: str) -> Path:
        safe_id = "".join(c for c in bb_id if c.isalnum() or c in ("-", "_"))
        if not safe_id:
            raise ValueError("Invalid blackboard ID.")
        return self._root / safe_id / "state.json"

    def _load(self, bb_id: str) -> dict[str, Any]:
        path = self._path(bb_id)
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        if self._settings is not None:
            try:
                from app.core.database import get_session_factory
                from app.models.platform import BlackboardStateRecord

                factory = get_session_factory(self._settings)
                with factory() as db:
                    rec = db.get(BlackboardStateRecord, bb_id)
                    if rec is not None:
                        restored = {
                            "blackboard_id": rec.id,
                            "task": "",
                            "entries": rec.entries_json or [],
                            "signals": rec.signals_json or [],
                            "documents": [],
                            "created_at": rec.created_at.isoformat(),
                            "updated_at": rec.updated_at.isoformat(),
                        }
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps(restored, indent=2), encoding="utf-8")
                        return restored
            except Exception:
                pass
        raise IrysIntegrationError(f"Demo blackboard not found: {bb_id}")

    def _save(self, data: dict[str, Any]) -> None:
        path = self._path(data["blackboard_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        if self._settings is not None:
            try:
                from app.core.database import get_session_factory
                from app.models.platform import BlackboardStateRecord

                factory = get_session_factory(self._settings)
                with factory() as db:
                    rec = db.get(BlackboardStateRecord, data["blackboard_id"])
                    if rec is None:
                        rec = BlackboardStateRecord(
                            id=data["blackboard_id"],
                            workspace_id="demo",
                            mode="demo",
                            entries_json=data.get("entries", []),
                            signals_json=data.get("signals", []),
                            version=1,
                        )
                        db.add(rec)
                    else:
                        rec.entries_json = data.get("entries", [])
                        rec.signals_json = data.get("signals", [])
                        rec.version = int(rec.version or 1) + 1
                    db.commit()
            except Exception:
                pass

    def create(self, task: str) -> str:
        bb_id = f"demo-{uuid.uuid4().hex[:8]}"
        self._save(
            {
                "blackboard_id": bb_id,
                "task": task,
                "entries": [],
                "signals": [],
                "documents": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        return bb_id

    def add_document(self, bb_id: str, name: str, text: str) -> dict[str, Any]:
        bb = self._load(bb_id)
        doc_id = f"doc_{len(bb['documents']) + 1}"
        bb["documents"].append({"id": doc_id, "name": name, "text_length": len(text)})
        self._save(bb)
        return {"doc_id": doc_id, "name": name}

    def add_entry(self, bb_id: str, entry: BlackboardEntryCreate) -> dict[str, Any]:
        bb = self._load(bb_id)
        entry_id = f"e{len(bb['entries']) + 1}"
        native = _map_entry_to_native(entry)
        record = {
            "id": entry_id,
            "type": native["type"],
            "label": entry.label,
            "content": entry.content,
            "confidence": entry.confidence,
            "status": "active",
            "source": native.get("source"),
            "tags": native.get("tags", []),
            "created_by": {"worker_id": entry.agent_id},
        }
        if entry.contradicts_entries:
            for existing in bb["entries"]:
                if existing["id"] in entry.contradicts_entries:
                    existing["status"] = "disputed"
                    existing["confidence"] = round(max(0.1, existing["confidence"] * 0.7), 2)
        bb["entries"].append(record)
        for q in entry.opens_questions:
            sig_id = f"s{len(bb['signals']) + 1}"
            bb["signals"].append(
                {
                    "id": sig_id,
                    "type": "question",
                    "content": q,
                    "priority": "medium",
                    "status": "open",
                    "origin_entry": entry_id,
                }
            )
        self._save(bb)
        return record

    def add_signal(self, bb_id: str, signal_type: str, content: str, priority: str) -> dict[str, Any]:
        bb = self._load(bb_id)
        sig_id = f"s{len(bb['signals']) + 1}"
        sig = {
            "id": sig_id,
            "type": signal_type,
            "content": content,
            "priority": priority,
            "status": "open",
            "origin_entry": "",
        }
        bb["signals"].append(sig)
        self._save(bb)
        return sig

    def get_state(self, bb_id: str) -> dict[str, Any]:
        return self._load(bb_id)

    def search(self, bb_id: str, query: str) -> list[dict[str, Any]]:
        bb = self._load(bb_id)
        q = query.lower()
        return [e for e in bb["entries"] if q in e["content"].lower()]


class IrysAdapter:
    """Unified application boundary to Irys Blackboard (real MCP stdio or isolated demo)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._mcp = McpBlackboardClient(settings)
        self._demo = DemoBlackboardStore(settings.irys_blackboard_dir, settings=settings)

    def _use_live_mcp(self) -> bool:
        return self._settings.irys_integration_mode == "mcp_stdio"

    def get_status(self) -> IrysStatus:
        mode = self._settings.irys_integration_mode

        if mode == "unconfigured":
            return IrysStatus(
                configured=False,
                reachable=False,
                operational=False,
                mode=mode,
                detail="Irys MCP not configured; isolated demo blackboard store available in demo mode.",
            )

        if mode == "python_pkg":
            has_swarm = importlib.util.find_spec("src.swarm") is not None
            return IrysStatus(
                configured=True,
                reachable=has_swarm,
                operational=has_swarm and self._settings.active_llm_key_configured(),
                mode=mode,
                detail=(
                    "irys-stateful-swarms Python modules detected."
                    if has_swarm
                    else "IRYS_INTEGRATION_MODE=python_pkg, but irys-stateful-swarms is not installed."
                ),
            )

        if mode == "cli":
            has_cli = shutil.which("irys") is not None
            return IrysStatus(
                configured=True,
                reachable=has_cli,
                operational=has_cli and self._settings.active_llm_key_configured(),
                mode=mode,
                detail=(
                    "irys CLI executable detected."
                    if has_cli
                    else "IRYS_INTEGRATION_MODE=cli, but 'irys' executable was not found."
                ),
            )

        if mode == "mcp_stdio":
            has_node = shutil.which("node") is not None
            if self._settings.irys_mcp_server_path:
                server_exists = Path(self._settings.irys_mcp_server_path).is_file()
                return IrysStatus(
                    configured=True,
                    reachable=has_node and server_exists,
                    operational=has_node and server_exists,
                    mode=mode,
                    detail=(
                        "@iqidis/blackboard-mcp stdio server ready."
                        if (has_node and server_exists)
                        else "Configured MCP server path or Node runtime unavailable."
                    ),
                )
            has_npx = shutil.which("npx.cmd") is not None or shutil.which("npx") is not None
            return IrysStatus(
                configured=True,
                reachable=has_node and has_npx,
                operational=has_node and has_npx,
                mode=mode,
                detail=(
                    "Node/npx available for @iqidis/blackboard-mcp stdio transport."
                    if (has_node and has_npx)
                    else "IRYS_INTEGRATION_MODE=mcp_stdio, but Node/npx was not found."
                ),
            )

        return IrysStatus(
            configured=False,
            reachable=False,
            operational=False,
            mode=mode,
            detail="Unknown Irys integration mode.",
        )

    def inspect_capabilities(self) -> dict[str, Any]:
        status = self.get_status()
        return {
            "mode": status.mode,
            "configured": status.configured,
            "reachable": status.reachable,
            "operational": status.operational,
            "supported_tools": list(NATIVE_SUPPORTED_TOOLS),
            "persistence_guarantee": "Local JSON filesystem state (.blackboard/<id>/state.json); not blockchain storage.",
        }

    def list_tools(self) -> list[str]:
        if self._use_live_mcp():
            return _run_coro(self._mcp.list_tools())
        return list(NATIVE_SUPPORTED_TOOLS)

    def initialize_blackboard(self, task: str, *, mode: str = "demo") -> str:
        if mode == "live" or self._use_live_mcp():
            res = _run_coro(self._mcp.call_tool("bb_create", {"task": task}))
            return str(res["blackboard_id"])
        return self._demo.create(task)

    def register_document(
        self, blackboard_id: str, name: str, text: str, *, mode: str = "demo"
    ) -> dict[str, Any]:
        if mode == "live" or self._use_live_mcp():
            return _run_coro(
                self._mcp.call_tool(
                    "bb_add_document",
                    {"blackboard_id": blackboard_id, "name": name, "text": text},
                )
            )
        return self._demo.add_document(blackboard_id, name, text)

    def write_entry(
        self, blackboard_id: str, entry: BlackboardEntryCreate, *, mode: str = "demo"
    ) -> BlackboardEntryView:
        if mode == "live" or self._use_live_mcp():
            res = _run_coro(
                self._mcp.call_tool(
                    "bb_add_entries",
                    {
                        "blackboard_id": blackboard_id,
                        "entries": [_map_entry_to_native(entry)],
                        "worker_id": entry.agent_id,
                    },
                )
            )
            raw = res["created_entries"][0]
        else:
            raw = self._demo.add_entry(blackboard_id, entry)

        return BlackboardEntryView(
            id=raw["id"],
            type=raw["type"],
            app_type=_extract_app_type(raw.get("tags")) or entry.entry_type,
            label=raw.get("label"),
            content=raw["content"],
            confidence=float(raw.get("confidence", 0.7)),
            status=raw.get("status", "active"),
            source=raw.get("source"),
            tags=raw.get("tags", []),
            created_by=raw.get("created_by"),
        )

    def track_signal(
        self,
        blackboard_id: str,
        signal_type: str,
        content: str,
        priority: str = "medium",
        *,
        mode: str = "demo",
    ) -> BlackboardSignalView:
        if mode == "live" or self._use_live_mcp():
            res = _run_coro(
                self._mcp.call_tool(
                    "bb_add_signal",
                    {
                        "blackboard_id": blackboard_id,
                        "signal_type": signal_type,
                        "content": content,
                        "priority": priority,
                    },
                )
            )
            raw = res.get("signal") or {
                "id": "deduped",
                "type": signal_type,
                "content": content,
                "priority": priority,
                "status": "open",
            }
        else:
            raw = self._demo.add_signal(blackboard_id, signal_type, content, priority)

        return BlackboardSignalView(
            id=raw.get("id", ""),
            type=raw.get("type", signal_type),
            content=raw.get("content", content),
            priority=raw.get("priority", priority),
            status=raw.get("status", "open"),
            origin_entry=raw.get("origin_entry", ""),
        )

    def retrieve_state(self, blackboard_id: str, *, mode: str = "demo") -> BlackboardStateView:
        if mode == "live" or self._use_live_mcp():
            raw = _run_coro(
                self._mcp.call_tool("bb_get_state", {"blackboard_id": blackboard_id})
            )
            resolved_mode = "mcp_stdio"
        else:
            raw = self._demo.get_state(blackboard_id)
            resolved_mode = "demo"

        entries = [
            BlackboardEntryView(
                id=e["id"],
                type=e["type"],
                app_type=_extract_app_type(e.get("tags")),
                label=e.get("label"),
                content=e["content"],
                confidence=float(e.get("confidence", 0.7)),
                status=e.get("status", "active"),
                source=e.get("source"),
                tags=e.get("tags", []),
                created_by=e.get("created_by"),
            )
            for e in raw.get("entries", [])
        ]
        signals = [
            BlackboardSignalView(
                id=s["id"],
                type=s["type"],
                content=s["content"],
                priority=s.get("priority", "medium"),
                status=s.get("status", "open"),
                origin_entry=s.get("origin_entry", ""),
            )
            for s in raw.get("signals", [])
        ]
        disputed_count = sum(1 for e in entries if e.status == "disputed")
        open_signal_count = sum(1 for s in signals if s.status == "open")

        return BlackboardStateView(
            blackboard_id=raw["blackboard_id"],
            task=raw.get("task", ""),
            mode=resolved_mode,  # type: ignore[arg-type]
            entry_count=len(entries),
            open_signal_count=open_signal_count,
            disputed_count=disputed_count,
            entries=entries,
            signals=signals,
            documents=raw.get("documents", []),
            summary=raw.get("summary", {}),
        )

    def search_entries(
        self, blackboard_id: str, query: str, *, mode: str = "demo"
    ) -> list[dict[str, Any]]:
        if mode == "live" or self._use_live_mcp():
            res = _run_coro(
                self._mcp.call_tool(
                    "bb_search", {"blackboard_id": blackboard_id, "query": query}
                )
            )
            return list(res.get("entry_results", []))
        return self._demo.search(blackboard_id, query)

    def get_convergence(self, blackboard_id: str, *, mode: str = "demo") -> dict[str, Any]:
        if mode == "live" or self._use_live_mcp():
            return _run_coro(
                self._mcp.call_tool("bb_convergence", {"blackboard_id": blackboard_id})
            )
        state = self.retrieve_state(blackboard_id, mode="demo")
        blockers: list[str] = []
        if state.disputed_count > 0:
            blockers.append(f"{state.disputed_count} disputed entry/entries")
        return {"converged": len(blockers) == 0, "blockers": blockers}
