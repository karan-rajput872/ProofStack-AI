# Phase 6L Judge-Ready Demonstration Scenario — ProofStack AI

## Scenario: Urban Low Emission Zone (LEZ) Air-Quality Evidence Audit
1. **Enter Demo:** Click **Enter Demo** in the top navigation bar to receive a server-issued isolated Guest workspace (`guest-*`).
2. **Create Research Session:** Open **Research Workspace**, enter title `"Urban LEZ Evidence Audit"`, and task `"Evaluate whether Low Emission Zones reduce urban PM2.5 and NO2."`
3. **Upload Sample Sources:** Upload `samples/urban_air_pollution_brief.txt` and `samples/urban_lez_conflict_study.txt`. Verify SHA-256 checksums and click **Verify** on each source.
4. **Execute 6-Agent Workflow:** Click **Start Execution** (`demo` mode). Observe Planner, Analyst, Evidence, Contradiction, Verification, and Synthesis agents coordinating via the Irys Blackboard.
5. **Inspect Evidence, Contradictions & Knowledge Graph:** Review claims, 10-dimension evidence quality scores, conflicting evidence scope notes, and explore `/knowledge-graph` (including the accessible table fallback).
6. **Reproduce & Export Report:** Open the generated `ResearchRun #1` (`/research-runs/<runId>`), inspect its reproducibility manifest, click **Reproduce Run**, and export a **Full Evidence-Backed Report** in Markdown, PDF, or DOCX.
7. **Transparency:** The UI and exported reports explicitly label deterministic demo execution vs live LLM mode and distinguish source-backed evidence from inferred findings and open research gaps.
