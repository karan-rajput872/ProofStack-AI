"""Phase 2B tests: Real @iqidis/blackboard-mcp stdio persistence (Tests A-H) and demo mode."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.integrations.irys_adapter import IrysAdapter, IrysIntegrationError
from app.schemas.blackboard import BlackboardEntryCreate, BlackboardSourceRef

SCRATCH_MCP_DIST = Path(
    r"C:\Users\KIIT\.gemini\antigravity\brain\8dccfdbf-e698-48f8-a3dc-ed7a5d5fd0ea\scratch\irys-stateful-swarms\packages\blackboard-mcp\dist\index.js"
)


@pytest.mark.skipif(
    not SCRATCH_MCP_DIST.is_file(),
    reason="Built @iqidis/blackboard-mcp dist/index.js not present in scratch.",
)
def test_real_mcp_blackboard_persistence_a_through_g(tmp_path: Path) -> None:
    """Tests A-G against the real Node @iqidis/blackboard-mcp stdio server."""
    cfg = Settings(
        irys_integration_mode="mcp_stdio",
        irys_blackboard_dir=str(tmp_path / "bb_store"),
        irys_mcp_server_path=str(SCRATCH_MCP_DIST),
    )
    adapter = IrysAdapter(cfg)

    status = adapter.get_status()
    assert status.configured is True
    assert status.reachable is True
    assert status.operational is True

    # Test A: Initialization
    bb_id_1 = adapter.initialize_blackboard("Urban air pollution mitigation", mode="live")
    assert bb_id_1

    # Test B: Write
    created = adapter.write_entry(
        bb_id_1,
        BlackboardEntryCreate(
            entry_type="agent_finding",
            label="PM2.5 urban risk",
            content="Fine particulate matter (PM2.5) increases cardiopulmonary mortality in dense urban corridors.",
            agent_id="analyst_1",
            source=BlackboardSourceRef(
                document="who_air_quality.txt",
                section="Executive Summary",
                evidence="PM2.5 exposure correlates with respiratory and cardiovascular risk.",
            ),
            confidence=0.9,
        ),
        mode="live",
    )
    assert created.id == "e1"
    assert created.app_type == "agent_finding"

    # Test C: Read
    state_1 = adapter.retrieve_state(bb_id_1, mode="live")
    assert state_1.mode == "mcp_stdio"
    assert state_1.entry_count == 1
    assert "PM2.5" in state_1.entries[0].content

    # Test D: Update / Contradiction + Signal
    adapter.write_entry(
        bb_id_1,
        BlackboardEntryCreate(
            entry_type="contradiction",
            label="LEZ efficacy debate",
            content="One study reports minimal PM2.5 reduction in outer suburbs after Low Emission Zone rollout.",
            agent_id="contradiction_1",
            contradicts_entries=[created.id],
            opens_questions=["Does LEZ impact depend on transit availability?"],
            confidence=0.75,
        ),
        mode="live",
    )
    adapter.track_signal(
        bb_id_1,
        "source_gap",
        "Need multi-year post-intervention monitoring data.",
        priority="high",
        mode="live",
    )

    # Test E & F: Separate connection & process restart (new adapter spawns new Node MCP process)
    fresh_adapter = IrysAdapter(cfg)
    reloaded = fresh_adapter.retrieve_state(bb_id_1, mode="live")
    assert reloaded.entry_count == 2
    assert reloaded.disputed_count == 1
    assert reloaded.open_signal_count >= 2
    assert len(fresh_adapter.search_entries(bb_id_1, "PM2.5", mode="live")) >= 1

    # Test G: Session isolation
    bb_id_2 = fresh_adapter.initialize_blackboard("Unrelated session B", mode="live")
    assert bb_id_2 != bb_id_1
    state_2 = fresh_adapter.retrieve_state(bb_id_2, mode="live")
    assert state_2.entry_count == 0


def test_mcp_failure_handling_test_h(tmp_path: Path) -> None:
    """Test H: Unavailable MCP transport reports failure cleanly."""
    cfg = Settings(
        irys_integration_mode="mcp_stdio",
        irys_blackboard_dir=str(tmp_path / "bb_fail"),
        irys_mcp_server_path=str(tmp_path / "nonexistent_mcp_server.js"),
    )
    adapter = IrysAdapter(cfg)
    assert adapter.get_status().operational is False

    with pytest.raises(IrysIntegrationError):
        adapter.initialize_blackboard("Should fail cleanly", mode="live")


def test_demo_blackboard_store_isolation(tmp_path: Path) -> None:
    """Demo mode uses isolated DemoBlackboardStore without pretending to be live MCP."""
    cfg = Settings(
        irys_integration_mode="unconfigured",
        irys_blackboard_dir=str(tmp_path / "bb_demo"),
    )
    adapter = IrysAdapter(cfg)
    bb_id = adapter.initialize_blackboard("Demo task", mode="demo")
    assert bb_id.startswith("demo-")

    adapter.write_entry(
        bb_id,
        BlackboardEntryCreate(
            entry_type="research_objective",
            content="Decompose urban air pollution task.",
        ),
        mode="demo",
    )
    state = adapter.retrieve_state(bb_id, mode="demo")
    assert state.mode == "demo"
    assert state.entry_count == 1
