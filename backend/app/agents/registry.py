"""Registry of specialized research agents sharing BaseResearchAgent."""

from __future__ import annotations

from typing import Any

from app.agents.base import AgentContext, AgentResult, BaseResearchAgent
from app.schemas.blackboard import BlackboardEntryCreate, BlackboardSourceRef


class ResearchPlannerAgent(BaseResearchAgent):
    agent_type = "planner"
    responsibility = "Decompose the research task into structured sub-objectives and identify missing scope."

    def run(self, context: AgentContext) -> AgentResult:
        objectives = [
            f"Identify primary drivers and risks for: {context.task[:120]}",
            "Extract source-grounded evidence and verify provenance for each claim.",
            "Detect contradictions across sources and surface unresolved research gaps.",
        ]
        if context.execution_mode == "live":
            llm_out = context.llm.complete_json(
                "Decompose this research task into 3 concise sub-objectives as JSON {'objectives': [...]}.",
                context.task,
                timeout_seconds=self.timeout_seconds,
            )
            if isinstance(llm_out.get("objectives"), list) and llm_out["objectives"]:
                objectives = [str(o) for o in llm_out["objectives"][:5]]

        entry_id = self.write_to_blackboard(
            context,
            BlackboardEntryCreate(
                entry_type="task_decomposition",
                label="Research plan & objectives",
                content=f"[{context.execution_mode.upper()}] Objectives: " + " | ".join(objectives),
                agent_id=self.agent_id,
                confidence=0.9,
                opens_questions=[
                    "Are uploaded sources sufficient to answer all sub-objectives?"
                ]
                if not context.evidence_items
                else [],
            ),
        )
        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary=f"Decomposed task into {len(objectives)} objectives.",
            entries_written=[entry_id],
            structured_output={"objectives": objectives},
        )


class ResearchAnalystAgent(BaseResearchAgent):
    agent_type = "analyst"
    responsibility = "Analyze supplied evidence and record structured observations."

    def run(self, context: AgentContext) -> AgentResult:
        written: list[str] = []
        findings: list[dict[str, Any]] = []

        if not context.evidence_items:
            gap_id = self.write_to_blackboard(
                context,
                BlackboardEntryCreate(
                    entry_type="research_gap",
                    label="No source documents",
                    content="No extracted source evidence was available for analysis; findings cannot be grounded in uploaded documents.",
                    agent_id=self.agent_id,
                    confidence=0.95,
                ),
            )
            written.append(gap_id)
            context.gaps.append(
                {
                    "gap_type": "missing_sources",
                    "description": "No source documents were uploaded or extracted prior to execution.",
                    "severity": "high",
                }
            )
            return AgentResult(
                agent_id=self.agent_id,
                agent_type=self.agent_type,
                status="completed",
                summary="No source evidence available; recorded explicit source gap.",
                entries_written=written,
                structured_output={"findings": []},
            )

        for idx, ev in enumerate(context.evidence_items[:8], start=1):
            snippet = ev["text"][:260]
            source_ref = BlackboardSourceRef(
                document=ev.get("filename", "unknown_source"),
                section=ev.get("section_reference") or (f"Page {ev['page_number']}" if ev.get("page_number") else None),
                evidence=snippet[:120],
            )
            eid = self.write_to_blackboard(
                context,
                BlackboardEntryCreate(
                    entry_type="agent_finding",
                    label=f"Source observation {idx}",
                    content=f"Observed from {source_ref.document}: {snippet}",
                    agent_id=self.agent_id,
                    source=source_ref,
                    confidence=float(ev.get("confidence", 0.85)),
                ),
            )
            written.append(eid)
            findings.append(
                {
                    "blackboard_entry_id": eid,
                    "evidence_id": ev["id"],
                    "source": source_ref.document,
                    "text": snippet,
                }
            )

        context.findings.extend(findings)
        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary=f"Recorded {len(findings)} source-grounded findings.",
            entries_written=written,
            structured_output={"findings": findings},
        )


class EvidenceAgent(BaseResearchAgent):
    agent_type = "evidence"
    responsibility = "Audit provenance, separate extracted text from interpretation, and build claims."

    def run(self, context: AgentContext) -> AgentResult:
        written: list[str] = []
        claims: list[dict[str, Any]] = []

        for idx, f in enumerate(context.findings[:6], start=1):
            claim_text = f"Based on {f['source']}: {f['text'][:200]}"
            eid = self.write_to_blackboard(
                context,
                BlackboardEntryCreate(
                    entry_type="claim",
                    label=f"Claim {idx} provenance",
                    content=claim_text,
                    agent_id=self.agent_id,
                    supports_entries=[f["blackboard_entry_id"]],
                    confidence=0.82,
                ),
            )
            written.append(eid)
            claims.append(
                {
                    "claim_text": claim_text,
                    "claim_type": "source_backed",
                    "supporting_evidence_ids": [f["evidence_id"]],
                    "blackboard_entry_id": eid,
                }
            )

        context.claims.extend(claims)
        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary=f"Linked {len(claims)} claims to extracted evidence.",
            entries_written=written,
            structured_output={"claims": claims},
        )


class ContradictionAgent(BaseResearchAgent):
    agent_type = "contradiction"
    responsibility = "Identify incompatible findings while preserving temporal and scope context."

    def run(self, context: AgentContext) -> AgentResult:
        written: list[str] = []
        contradictions: list[dict[str, Any]] = []

        # Deterministic conflict check across evidence items looking for explicit opposing indicators
        opposing_pairs: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        items = context.evidence_items
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                t1 = items[i]["text"].lower()
                t2 = items[j]["text"].lower()
                if (
                    ("increase" in t1 or "effective" in t1 or "reduced" in t1)
                    and ("ineffective" in t2 or "no significant" in t2 or "minimal" in t2)
                ) or (
                    ("ineffective" in t1 or "no significant" in t1 or "minimal" in t1)
                    and ("increase" in t2 or "effective" in t2 or "reduced" in t2)
                ):
                    opposing_pairs.append(
                        (
                            items[i],
                            items[j],
                            "Sources report differing effectiveness outcomes; verify measurement scope and timeframe.",
                        )
                    )

        for ev_a, ev_b, reason in opposing_pairs[:3]:
            eid = self.write_to_blackboard(
                context,
                BlackboardEntryCreate(
                    entry_type="contradiction",
                    label="Conflicting effectiveness finding",
                    content=f"Conflict between {ev_a.get('filename')} and {ev_b.get('filename')}: {reason}",
                    agent_id=self.agent_id,
                    confidence=0.75,
                ),
            )
            written.append(eid)
            contradictions.append(
                {
                    "evidence_a_id": ev_a["id"],
                    "evidence_b_id": ev_b["id"],
                    "reason": reason,
                    "temporal_or_scope_note": "Potential difference in intervention scope or observation period.",
                }
            )

        context.contradictions.extend(contradictions)
        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary=f"Detected {len(contradictions)} potential contradiction(s).",
            entries_written=written,
            structured_output={"contradictions": contradictions},
        )


class VerificationAgent(BaseResearchAgent):
    agent_type = "verification"
    responsibility = "Evaluate claims against available evidence and flag unsupported assertions."

    def run(self, context: AgentContext) -> AgentResult:
        contradicted_ev_ids = {
            c["evidence_a_id"] for c in context.contradictions
        } | {c["evidence_b_id"] for c in context.contradictions}

        verified_count = 0
        for claim in context.claims:
            ev_ids = set(claim.get("supporting_evidence_ids", []))
            if not ev_ids:
                claim["verification_status"] = "unsupported"
                claim["confidence"] = 0.2
            elif ev_ids & contradicted_ev_ids:
                claim["verification_status"] = "contradicted"
                claim["confidence"] = 0.45
            else:
                claim["verification_status"] = "supported"
                claim["confidence"] = 0.85
                verified_count += 1

        if not context.claims:
            context.gaps.append(
                {
                    "gap_type": "unverified_objectives",
                    "description": "No claims could be verified because no source evidence was extracted.",
                    "severity": "high",
                }
            )

        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary=f"Verified {verified_count}/{len(context.claims)} claims against evidence.",
            structured_output={"verified_count": verified_count},
        )


class SynthesisAgent(BaseResearchAgent):
    agent_type = "synthesis"
    responsibility = "Combine verified findings, preserve disagreements, and surface unresolved gaps."

    def run(self, context: AgentContext) -> AgentResult:
        mode_label = (
            "[DEMO MODE — Deterministic Synthesis]"
            if context.execution_mode == "demo"
            else "[LIVE MODE]"
        )
        lines = [
            f"{mode_label} Research Task: {context.task}",
            f"- Extracted Evidence Units: {len(context.evidence_items)}",
            f"- Claims Evaluated: {len(context.claims)}",
            f"- Contradictions Flagged: {len(context.contradictions)}",
            f"- Unresolved Research Gaps: {len(context.gaps)}",
        ]
        if context.claims:
            lines.append("\nKey Evidence-Backed Claims:")
            for c in context.claims[:5]:
                lines.append(
                    f"  * [{c.get('verification_status', 'pending')}] {c['claim_text']}"
                )
        if context.contradictions:
            lines.append("\nConflicting Observations:")
            for con in context.contradictions:
                lines.append(f"  * {con['reason']} ({con.get('temporal_or_scope_note', '')})")
        if context.gaps:
            lines.append("\nUnresolved Research Gaps:")
            for g in context.gaps:
                lines.append(f"  * [{g.get('severity', 'medium')}] {g['description']}")

        summary_text = "\n".join(lines)
        eid = self.write_to_blackboard(
            context,
            BlackboardEntryCreate(
                entry_type="execution_summary",
                label="Final synthesis summary",
                content=summary_text,
                agent_id=self.agent_id,
                confidence=0.85 if context.claims and not context.contradictions else 0.55,
            ),
        )
        return AgentResult(
            agent_id=self.agent_id,
            agent_type=self.agent_type,
            status="completed",
            summary="Generated traceable synthesis report.",
            entries_written=[eid],
            structured_output={"summary_text": summary_text},
        )


def get_default_agents() -> list[BaseResearchAgent]:
    return [
        ResearchPlannerAgent(),
        ResearchAnalystAgent(),
        EvidenceAgent(),
        ContradictionAgent(),
        VerificationAgent(),
        SynthesisAgent(),
    ]
