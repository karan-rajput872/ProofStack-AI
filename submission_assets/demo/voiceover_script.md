# ProofStack AI — Voice-Over Script (~330 Words, ~2:50)

**[00:00–00:15] Opening & Problem**
AI can generate answers in seconds, but trusting those answers is a different problem. Research needs evidence, transparency, and reproducibility. Meet ProofStack AI — an evidence-first autonomous research workspace.

**[00:15–00:35] Product Introduction**
Instead of a single opaque chat box, ProofStack AI organizes research into isolated workspaces backed by Neon PostgreSQL and private Supabase S3 storage. With one click on Enter Demo, any user or judge can start a clean guest session and open the Research Workspace.

**[00:35–01:15] Live Research Execution**
Let's submit a research question. Behind the scenes, ProofStack AI coordinates six specialized agents: Planner, Analyst, Evidence, Contradiction, Verification, and Synthesis. The workspace polls execution status in real time and persists every agent output and event to the shared Blackboard.

**[01:15–01:45] Evidence & Contradictions**
Once complete, we can inspect the collected evidence and see exactly how claims link back to sources. Even better, ProofStack AI doesn't hide disagreements—conflicting findings are surfaced explicitly in the Contradictions view alongside open research gaps.

**[01:45–02:10] Knowledge Graph**
Next, opening the Knowledge Graph turns those persisted sessions, claims, evidence items, and contradictions into an interactive graph. Clicking any node reveals its provenance and relationships.

**[02:10–02:35] Verification & Final Report**
In the Research Run view, every execution produces an immutable reproducibility manifest. From here, we can generate and download Markdown, PDF, or Word reports with verified SHA-256 checksums.

**[02:35–02:50] Engineering & Irys**
Finally, the Irys Provenance panel prepares sanitized v2.0 manifests with strict approval-hash and safety locks—building on our verified Irys Devnet qualification while keeping production uploads safely disabled.

**[02:50–03:00] Closing**
ProofStack AI — research you can inspect, trace, and reproduce. Try the live app on Vercel and explore the MIT-licensed repository on GitHub.
