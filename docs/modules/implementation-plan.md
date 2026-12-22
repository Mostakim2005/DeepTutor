# Phased Implementation Plan & Extension Blueprint (`implementation-plan.md`)

> Authoritative roadmap and architecture blueprint for DeepTutor's fork-isolated extensions (`deeptutor/extensions/` and `web/features/`), consolidating the **Pentagram + `RAG Manager` integration**, **LearnHarness Diagnostic DAG & Open Notebook Four-Way Separation**, and remaining **pending/deferred work**. Aligned with `@contract :: pentagram-interop` (`@pc-manager/contracts/pentagram-interop.md`, `@pc-manager/initiatives/pentagram-rag-completion.md`, `@pc-manager/initiatives/concept-cluster-study-pipeline.md`).
> **Active Batch 0–4 Execution Ledger:** [unified-learning-harness-plan.md](unified-learning-harness-plan.md)

```mermaid
flowchart TB
    classDef entryNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef extNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef peerNode fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef outNode fill:#15803d,stroke:#14532d,color:#ffffff

    WCM(["Web Clipper Manager / YouTube Queue"]):::entryNode -->|"loopback URL handoff"| YQ["Zone 4: youtube_queue<br/>content-core + video_learning"]:::extNode
    DOCS(["PDFs, Web Links, Vault Notes"]):::entryNode --> YQ
    YQ -->|"source text + timestamps"| TR["Zone 4: transformations<br/>Zone 3a prompts + SQLite Insight Cards"]:::extNode
    TR -->|"xref_id note"| OBS["Obsidian Zettelkasten (:27125)"]:::outNode
    TR -->|"POST /v1/ingest/event"| RAG["RAG Manager (:27130)<br/>FTS5 + Concept Graph"]:::peerNode
    TR -->|"Off / Summary / Full toggle"| CTX["Zone 4: notebook-sources<br/>Zone 3a ContextToggle UI"]:::extNode
    CTX -->|"grounded context"| DAG["Zone 4: diagnostic_dag<br/>Zone 3b DAG core + Mastery hook"]:::extNode
    CTX -->|"1-4 speaker profiles"| POD["Audio Overview + Paradee TTS (:8855)"]:::outNode

    subgraph Legend["Legend (Color Guide)"]
        L1(["Blue = Incoming Sources & Browser Queue"]):::entryNode
        L2[Teal = Fork-Isolated Extensions & Zone 3/4]:::extNode
        L3[Purple = Central Pentagram RAG Hub]:::peerNode
        L4[Green = Durable Vault & Audio Outputs]:::outNode
    end
```

---

## 1. Completed Milestones (Implemented & Verified)

### Pentagram Integration (Phases 1–4 — *Implemented*)
All four Pentagram integration phases are live under `deeptutor/extensions/pentagram/` and `apps/desktop/src/pentagram-uri.mjs`:
* **Phase 1 — Loopback-First Binding & Secrets Auth:** `deeptutor/extensions/pentagram/network.py :: resolve_bind_host` defaults `deeptutor/api/run_server.py :: uvicorn.run`, `deeptutor_cli/main.py`, `deeptutor/runtime/launcher.py :: _launch_detached`, and `deeptutor/services/sandbox/runner/server.py` to `127.0.0.1`; `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth` validates Bearer tokens against `ecosystem-secrets.json`.
* **Phase 2 — `RAG Manager` KB & Combined Obsidian Transport:** `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES` registers `rag_manager` routed to `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline` (supporting `hybrid`, `graph`, `associative`, `summary` modes plus `cluster` and `domain` forwarding to `POST http://127.0.0.1:27130/retrieve`). `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search` tries Obsidian `:27125` first with disk fallback; `deeptutor/extensions/pentagram/mcp_config.py :: merge_pentagram_mcp_servers` injects loopback MCP peers.
* **Phase 3 — CLI Parity, Infra Presets & URI Handler:** `deeptutor/extensions/pentagram/providers.py :: build_cliproxyapi_provider_spec` adds `CLIProxyAPI :8317`, normalizes Ollama to `127.0.0.1:11434`, `deeptutor/extensions/pentagram/cli_discovery.py` discovers `cli-anything-*`/`cli-hub`, `deeptutor_cli/common.py :: emit_cli_result` standardizes JSON + `0`/`1`/`2`/`3` exit codes, `deeptutor/extensions/pentagram/doctor_peers.py :: build_pentagram_doctor_checks` probes peers non-destructively, and `apps/desktop/src/pentagram-uri.mjs :: resolveDeepTutorRoute` handles `deeptutor://`.
* **Phase 4 — FSRS Alignment & Server-Side AnkiConnect Proxy:** `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs` replaces SM-2 with event-replayable FSRS; `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes` exposes `GET /api/anki/status`, `POST /api/anki/push`, and `POST /api/anki/practice-bank` calling `127.0.0.1:8765` server-side with `xref_id` and `deeptutor://` backlinks.
* **Verified By:** `tests/extensions/test_pentagram_phase1.py :: test_pentagram_auth_scoped_mode`, `tests/extensions/test_pentagram_phase2.py :: test_rag_manager_pipeline_search_and_provenance`, `tests/extensions/test_pentagram_phase3.py :: test_doctor_pentagram_peer_probes_non_destructive`, `tests/extensions/test_pentagram_phase4.py :: test_anki_connect_proxy_http_roundtrip_and_offline_fallback`.

### LearnHarness Diagnostic DAG & Open Notebook Workflow (Phases A–D — *Implemented*)
Isolated under the **Four-Way Separation** architecture (`Zone 1` Upstream DeepTutor Core via `# [FORK-HOOK]` seams, `Zone 2` Fork Native, `Zone 3a/3b` `_upstream/` verbatim cores with `UPSTREAM_PROVENANCE.json`, `Zone 4` custom adapters importing Zone 4 -> Zone 3 only):
* **Phase A — Transformations & 3-State Context:** `deeptutor/extensions/transformations/store.py :: TransformationStore` (`aiosqlite`), `deeptutor/extensions/transformations/runner.py :: run_transformation`, `deeptutor/extensions/transformations/context_bridge.py :: inject_notebook_sources_into_context`, `deeptutor/extensions/transformations/export_bridge.py :: export_insight_to_obsidian_and_rag`, `deeptutor/extensions/transformations/router.py :: mount_transformations_routes`, `deeptutor/extensions/_upstream/open_notebook/source_context.py :: assemble_source_context`, `web/features/_upstream/open-notebook/ContextToggle.tsx :: ContextToggle`, and `web/features/notebook-sources/components/NotebookSourcesPanel.tsx :: NotebookSourcesPanel`.
* **Phase B — YouTube Queue Receiver:** `deeptutor/extensions/youtube_queue/extractor.py :: extract_youtube_transcript` (`content-core` / `video_learning` + `RAG Manager` Groq Whisper fallback) and `deeptutor/extensions/youtube_queue/router.py :: mount_youtube_queue_routes`.
* **Phase C — Multi-Speaker Podcasts:** `deeptutor/extensions/transformations/podcast_profiles.py :: synthesize_multi_speaker_podcast` extending `deeptutor/capabilities/audio_overview/pipeline.py :: AudioOverviewScript` for 1–4 speakers on `ParadeeTTSAdapter` (`127.0.0.1:8855`).
* **Phase D — Diagnostic DAG Mastery Mode (`Measure -> Plan -> Teach -> Practice`):** `deeptutor/extensions/_upstream/learnharness/plan.py :: parse_mermaid_plan`, `deeptutor/extensions/_upstream/learnharness/coverage.py :: coverage_of`, `deeptutor/extensions/_upstream/learnharness/compaction.py :: estimate_context_tokens`, `deeptutor/extensions/diagnostic_dag/store.py :: DiagnosticDagStore`, `deeptutor/extensions/diagnostic_dag/mode.py :: DiagnosticDagEngine`, `deeptutor/extensions/diagnostic_dag/router.py :: mount_diagnostic_dag_routes`, `web/features/_upstream/learnharness/PlanDagCanvas.tsx :: PlanDagCanvas`, and `web/features/diagnostic-dag/components/DiagnosticDagPanel.tsx :: DiagnosticDagPanel`.
* **Verified By:** `tests/extensions/test_transformations_phase_a.py :: test_store_seeds_defaults_and_crud_roundtrip`, `tests/extensions/test_youtube_queue_phase_b.py :: test_extractor_captioned_and_whisper_fallback`, `tests/extensions/test_multi_speaker_podcast_phase_c.py :: test_multi_speaker_paradee_synthesis_and_offline_fallback`, `tests/extensions/test_diagnostic_dag_phase_d.py :: test_stage_transitions_quiz_statuses_coverage_and_compaction`.

---

## 2. Hard Guardrails for Future Extension Work
1. **Zone 3 `_upstream/` Purity:** Never edit `deeptutor/extensions/_upstream/` for glue code; keep all bridges in Zone 4 (`transformations/`, `youtube_queue/`, `diagnostic_dag/`).
2. **Dependency Boundaries:** Do not add `langgraph`, `langchain-*`, `esperanto`, or `surrealdb` to `pyproject.toml`; keep `.importlinter` (`deeptutor.api` isolated from `core`/`runtime`/`capabilities`) and `web/.dependency-cruiser.cjs` green.
3. **Loopback & AnkiConnect Safety:** Never fetch `:8765` directly from browser code or default any listener to `0.0.0.0`.

---

## 3. Pending & Deferred Work (Next Implementation Queue)

*(Detailed, resumable Batch 0–4 execution specs for the Unified Learning Harness, Pentagram hardening, cognitive-science engine, and active-reading subsystems live in [unified-learning-harness-plan.md](unified-learning-harness-plan.md).)*

1. **Wave 2 Concept-Cluster Cloud-to-Local Study Pipeline (Canonical Mastery Owner + Snapshot Ingestion):** DeepTutor (Unified Mastery / LearnHarness / Open Notebook) is the canonical owner of per-topic mastery depth, staleness/last-studied revision scheduling, weak-spot diagnostics, quiz telemetry, and preferred explanations/analogies (`@pc-manager/initiatives/concept-cluster-study-pipeline.md`). Queue item: implement **one-shot study snapshot ingestion** (`POST /api/pentagram/snapshots/ingest` + CLI) for Markdown/JSON bundles from Gemini Notebook / Antigravity linked via `xref_id` and `cluster_slug` (Batch 1).
2. **Guided Upstream Intake:** Repeatable tag-diff script/checklist classifying `HKUDS/DeepTutor` commits by subsystem and flagging Zone 1 `# [FORK-HOOK]` / Zone 2 collisions before `sync/vX.Y.Z` merges.
2. **CI Desktop Release Automation:** Tag-triggered GitHub Actions workflow building portable Windows (`apps/desktop/`) and macOS artifacts attached to GitHub Releases without committing binaries.
3. **CLI `--format json` & `--dry-run` Tail Parity:** Verify remaining `deeptutor_cli` subcommands (`kb add/sync`, `workspace_cmd.py`, `partner.py`, `book.py`, `memory.py`) emit `emit_cli_result()` JSON + `0`/`1`/`2`/`3` exit codes cleanly.
4. **Unicode Font Bytes for `pdf-lib` Download Path:** Optionally supply `metadata.unicodeFontBytes` from `%LOCALAPPDATA%\SharedLibraries` so non-Latin PDF downloads work without relying solely on browser print (`BUG-03`).
5. **Deferred Audit Backlog (`fork-audit-history.md`):** Re-evaluate when user need arises: workspace document import (`L-02`), bulk workspace ZIP export (`L-04`), in-app transcript print parity (`L-05`), subagent trace sidecar (`L-07`), accessible export metadata (`L-08`), and "explain this export" trust surface (`L-10`).
6. **External Peer Alignments (Tracked in Sibling Repos):**
   * `Obsidian Agent Manager`: refactor `scripts/deeptutor_sync.py` to push pointer events to `RAG Manager` (`:27130`) instead of copying into `deeptutor kb` (`@pc-manager/initiatives/pentagram-rag-completion.md`).
   * `Paradee TTS`: verify loopback-only CORS alignment in the Paradee service repo.

## 4. Verification Checklist
1. `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli`
2. `.venv/Scripts/python.exe -m pytest -q tests/extensions/`
3. `cd web && npm run typecheck && npm run check:fast`
4. `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`
