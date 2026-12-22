# Phase 7M Judge Demonstration Script — ProofStack AI
1. **Landing & Onboarding (0:30):** Open ProofStack AI → click **Enter Demo** → point out the isolated `Guest: guest-...` workspace badge.
2. **Session & Provenance Upload (1:00):** Open **Research Workspace** → create `"Urban LEZ Evidence Audit"` → upload `samples/urban_air_pollution_brief.txt` and `samples/urban_lez_conflict_study.txt` → show SHA-256 checksums and click **Verify**.
3. **6-Agent Execution & Blackboard (1:30):** Click **Start Execution** (`demo` mode) → inspect Planner, Analyst, Evidence, Contradiction, Verification, and Synthesis outputs and the **Blackboard** tab.
4. **Contradictions, Knowledge Graph & Quality (2:30):** Inspect **Evidence** & **Conflicts** tabs → open **Knowledge Graph** (`/knowledge-graph`) and show interactive nodes/edges + accessible table fallback.
5. **Reproducibility & Report Export (3:30):** Open `ResearchRun #1` (`/research-runs/<runId>`) → inspect the manifest → click **Reproduce Run** → generate & download **Full Evidence-Backed Report** (Markdown/PDF/DOCX).
6. **Transparency:** Explicitly note deterministic demo output vs live LLM mode and local/DB Blackboard persistence vs on-chain storage.
