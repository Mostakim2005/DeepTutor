# Unified Learning Harness & Study Pentagram Roadmap (`unified-learning-harness-plan.md`)

> **Resumable Master Execution Ledger (Batches 0–4)** for unifying DeepTutor's native mastery engine (`deeptutor/learning/`, `deeptutor/capabilities/mastery/`) with Zone 3b LearnHarness (`deeptutor/extensions/_upstream/learnharness/`), Zone 3a Open Notebook (`deeptutor/extensions/_upstream/open_notebook/`), and the Study Pentagram (`Obsidian Zettelkasten`, `RAG Manager`, `AnkiConnect`, `Anki Pentagram Bridge`, `Paradee TTS`, `GaussBoard`, `Mermaid Manager`).
>
> **How to Resume Across Sessions:** Start every session by reading the **Batch Status Dashboard** below, pick the first unchecked batch (`[ ]`), verify its preconditions, execute its checklist in order, run its verification commands, and flip its checkboxes to `[x]` before ending the turn.

---

## 1. Batch Status Dashboard

| Batch | Status | Scope | Primary Touch Surface | Verification Gate |
| :--- | :---: | :--- | :--- | :--- |
| **Batch 0** | `[x]` | Housekeeping, `TEMP_SYNC_rag-manager.md` fold, `v1.7.7` doc drift cleanup, & LearnHarness Zone 3b pure Python ports (`#1234`, `#1428`) | `docs/*`, `AGENTS.md`, `deeptutor/extensions/_upstream/learnharness/*`, `tests/extensions/test_diagnostic_dag_phase_d.py` | `compileall`, `pytest tests/extensions/`, `validate-repo.py`, `check_workspace_hygiene.py` |
| **Batch 1** | `[x]` | Pentagram contract hardening & bidirectional spine (`Zettelkasten`, `personal_kg` staging, atomic writes, auth `Origin`/`Host` + `X-Local-Token`, `:8766` Anki lapse pull-back, Wave 2 snapshot ingest) | `deeptutor/extensions/pentagram/*`, `deeptutor/extensions/transformations/export_bridge.py`, `deeptutor/extensions/youtube_queue/*`, `tests/extensions/` | `pytest tests/extensions/`, `doctor.py --smoke`, `validate-repo.py` |
| **Batch 2** | `[x]` | Unified runtime learning harness: merge LearnHarness tools & compaction into `MasteryLoopPipeline` + canonical `LearningProgress` via thin `# [FORK-HOOK]` seams | `deeptutor/extensions/unified_harness/` (Zone 4), thin hooks in `deeptutor/capabilities/mastery/*` & `deeptutor/agents/loop/agent_loop.py`, `web/features/diagnostic-dag/*` | `pytest tests/extensions/ tests/capabilities/test_mastery_*.py`, `web check:fast` *(CI — `node_modules` not installed locally)* |
| **Batch 3** | `[x]` | Adaptive prerequisite diagnostic (KST-inspired pruning), FSRS + Fractional Implicit Repetition (FIRe-lite), configurable enforcement levels (0–3), interleaved review mixer, & sandbox STEM verification | `deeptutor/extensions/unified_harness/*`, thin hooks in `deeptutor/learning/policy.py` & `scheduler.py`, `data/user/settings/learning_enforcement.json`, `web/features/settings/sections/LearningEnforcementSection.tsx`, `web/features/unified-study/*` | `pytest tests/extensions/ deeptutor/learning/tests/`, `web check:fast` *(CI — `node_modules` not installed locally)* |
| **Batch 4** | `[x]` | Cross-capability learner model & proposition graph, active reading / incremental PDF extraction to Anki, concept-cluster pack sync, GaussBoard/Mermaid hooks, & Today's Study Queue home launcher | `deeptutor/extensions/unified_harness/learner_model.py`, `deeptutor/extensions/active_reading/`, `deeptutor/extensions/pentagram/study_queue.py`, `web/features/study-queue/`, `deeptutor/api/main.py` | Full Python + Web CI checks, `validate-repo.py`, `check_workspace_hygiene.py` |

---

## 2. Target Unified Architecture

```mermaid
flowchart TB
    classDef entryNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef zone1Node fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef zone4Node fill:#0369a1,stroke:#075985,color:#ffffff
    classDef peerNode fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff

    QUEUE(["Today's Study Queue / Chat / CLI / deeptutor://"]):::entryNode -->|"submit turn"| LOOP["Zone 1: MasteryLoopPipeline & AgentLoop<br/>(thin # [FORK-HOOK: unified_harness] seams)"]:::zone1Node
    LOOP -->|"canonical state"| PROG[("Zone 1: LearningProgress<br/>prerequisite_ids, LearningEvidence, ErrorRecord")]:::storeNode
    LOOP <-->|"tools, compaction, levels 0-3"| UH["Zone 4: unified_harness<br/>KST Diagnostic, FIRe-lite FSRS, Sandbox Verifier, Propositions"]:::zone4Node
    UH -->|"pure DAG, coverage, compaction, doctrine"| LH["Zone 3b: _upstream/learnharness"]:::zone4Node
    UH <-->|"context toggles, transformations"| ON["Zone 3a/4: _upstream/open_notebook & transformations"]:::zone4Node
    UH <-->|"bidirectional FSRS & lapses"| ANKI["AnkiConnect (:8765) & Anki Pentagram Bridge (:8766)"]:::peerNode
    UH <-->|"staging vs verified personal_kg"| OBS["Obsidian Zettelkasten (:27125)"]:::peerNode
    UH <-->|"pointer retrieval & snapshot ingest"| RAG["RAG Manager (:27130)"]:::peerNode
    UH -->|"audio / visuals"| PEERS["Paradee TTS (:8855), GaussBoard, Mermaid Manager"]:::peerNode

    subgraph Legend["Legend (Color Guide)"]
        L1(["Blue = Entry & Daily Queue"]):::entryNode
        L2[Teal = Zone 1 Upstream Core + Thin Hooks]:::zone1Node
        L3[Sky = Zone 3/4 Isolated Fork Harness]:::zone4Node
        L4[Purple = Study Pentagram Peers]:::peerNode
        L5[(Green = Canonical Learner State)]:::storeNode
    end
```

### Core Architectural Invariants (Non-Negotiable Across All Batches)
1. **Single Canonical Learner State:** `LearningProgress` (`deeptutor/learning/models.py :: LearningProgress`) + companion learner-model/proposition sidecar is the single source of truth. Never maintain duplicate mastery or FSRS stores.
2. **Thin Zone 1 `# [FORK-HOOK]` Seams Over Dual Branches:** Keep one `main` branch with minimal 3–5 line `# [FORK-HOOK: <feature>]` call-outs inside Zone 1 delegating all unified logic into Zone 4 (`deeptutor/extensions/`), and take upstream releases on disposable `sync/vX.Y.Z` branches.
3. **Zone 3 `_upstream/` Purity:** Never add DeepTutor-specific glue inside `deeptutor/extensions/_upstream/` or `web/features/_upstream/`.
4. **Dependency & Architecture Boundaries:** Keep `.importlinter` (`deeptutor.api` isolated from `core`/`runtime`/`capabilities`) and `web/.dependency-cruiser.cjs` green; never add `langgraph`, `langchain-*`, `esperanto`, or `surrealdb`.
5. **Loopback & Write-Boundary Safety:** Never default any listener to `0.0.0.0`, never fetch `:8765` or `:8766` directly from browser code, never auto-promote unverified AI summaries into verified `personal_kg`, and never read runtime settings from `.env`.
6. **Prompt-Cache Prefix Stability:** Deliver dynamic enforcement level, active DAG frontier, and learner-model summaries as append-only runtime snapshots (matching `MasteryPromptAssembler :: session_mode_snapshot`), never by mutating early foundation blocks.

---

## 3. Detailed Batch Specifications

### Batch 0 — Housekeeping, Doc Drift Cleanup & LearnHarness Zone 3b Port
* **Goal:** Eliminate all documented drift (`v1.7.4` -> `v1.7.7`, `ARCHITECTURE.md` duplication, `close_fds` contradiction), fold & delete `TEMP_SYNC_rag-manager.md`, create this resumable master blueprint, and port the 2 pure Python commits from `amosblomqvist/learnharness` (`#1234`, `#1428`).
* **Checklist:**
  - [x] Write `docs/modules/unified-learning-harness-plan.md` (this file).
  - [x] Fold `TEMP_SYNC_rag-manager.md` into `docs/modules/implementation-plan.md` and `docs/DECISIONS_AND_TRAPS.md`, then delete `TEMP_SYNC_rag-manager.md`.
  - [x] Bump `v1.7.4` -> `v1.7.7` in `AGENTS.md`, `docs/PRODUCT.md`, and `docs/RUNBOOK.md`; add Phase A–D endpoints to `docs/RUNBOOK.md`.
  - [x] Deduplicate Section 3 and add Phases A–D in `docs/ARCHITECTURE.md`; update stale `[TYPE: Slug]` note and record new architectural decisions in `docs/DECISIONS_AND_TRAPS.md`; reconcile `close_fds=True` in `docs/modules/fork-audit-history.md`; cross-reference `anki_proxy.py` in `docs/modules/export-engine.md`.
  - [x] Port `5c61c749` (`#1234` `is_failed_assistant` guard in `deeptutor/extensions/_upstream/learnharness/compaction.py :: select_compaction_cut`) and `532e7d2a` (`#1428` tool-agnostic doctrine in `prompts/prober/10-probe-doctrine.md`, `prompts/teacher/10-planning.md`, `prompts/practice/10-doctrine.md`).
  - [x] Update `deeptutor/extensions/_upstream/learnharness/UPSTREAM_PROVENANCE.json` and `docs/modules/upstream-merge-history.md`.
  - [x] Add unit test `test_compaction_skips_failed_and_aborted_assistant_turns` in `tests/extensions/test_diagnostic_dag_phase_d.py`.
* **Verification:**
  - `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli`
  - `.venv/Scripts/python.exe -m pytest -q tests/extensions/`
  - `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`

---

### Batch 1 — Pentagram Contract Hardening & Bidirectional Spine
* **Goal:** Bring DeepTutor into 100% compliance with `@contract :: pentagram-interop` (`discovery-and-security.md`, `pentagram-interop.md`, `rag-and-decisions.md`, `concept-cluster-study-pipeline.md`), close the one-way Anki blind spot, and enable Wave 2 Gemini Notebook snapshot ingestion.
* **Exact Touch Surface (Zone 2 & Zone 4 only — zero Zone 1 edits):**
  - `deeptutor/extensions/transformations/export_bridge.py :: DEFAULT_OBSIDIAN_VAULT_NAME`, `resolve_vault_dir`, `_render_insight_markdown`, `_try_live_obsidian_put`, `export_insight_to_obsidian_and_rag`
  - `deeptutor/extensions/pentagram/auth.py :: PentagramBearerMiddleware`, `verify_pentagram_bearer`
  - `deeptutor/extensions/pentagram/anki_proxy.py :: AnkiConnectClient`, `mount_pentagram_anki_routes`
  - `deeptutor/extensions/pentagram/doctor_peers.py :: build_pentagram_doctor_checks`
  - `deeptutor/extensions/pentagram/snapshots.py` *(new)* — Wave 2 one-shot study snapshot ingestion
  - `tests/extensions/test_pentagram_phase1.py`, `test_pentagram_phase4.py`, `test_transformations_phase_a.py`
* **Checklist:**
  - [x] Replace hardcoded `Nihon` with dynamic `Zettelkasten` lookup from `ecosystem-registry.json` (`resolve_vault_dir`, keeping `resolve_nihon_vault_dir` as a deprecated alias if imported by tests).
  - [x] Enforce 3-graph `personal_kg` write boundary: write AI-generated insight/YouTube notes to `DeepTutor/Staging/` (or tag `status: unverified-ai-intake`, `graph_tier: staging`) with contract-complete YAML frontmatter (`xref_id`, `source_app`, `source_uri`, `date`, `updated_at`, `aliases`, `tags`), use atomic temp-then-rename on disk fallback, and support safe `:27125` patch/edit without blind overwrites.
  - [x] Harden `deeptutor/extensions/pentagram/auth.py :: PentagramBearerMiddleware`: accept `X-Local-Token` alias alongside `Authorization: Bearer`, and enforce loopback `Host` (`127.0.0.1:<port>` / `localhost:<port>`) + `Origin` (`403` on non-loopback cross-origin) checks against DNS rebinding / CSRF.
  - [x] Wire `ankiPentagramBridge` (`:8766`) into `anki_proxy.py` and `doctor_peers.py`: add `POST /api/anki/sync-lapses` (and session-boot hook) to pull recently lapsed / leech cards carrying `xref_id` or `DeepTutor::` tags and emit `LearningEvidence` / mark matching concepts as `gap` for remediation.
  - [x] Implement Wave 2 one-shot study snapshot ingestion (`POST /api/pentagram/snapshots/ingest` + CLI command) accepting Markdown/JSON bundles from Gemini Notebook / Antigravity linked by `xref_id` and `cluster_slug`, storing per-topic mastery depth, staleness/last-studied timestamps, weak spots, and preferred analogies.
  - [x] Update `%USERPROFILE%\.local\share\ecosystem-registry.json` (`apps.deepTutor`) with `port`, `healthUrl`, `startScript`, and `stopScript` via `ecosystem_tool.py` / registry update.
* **Verification:**
  - `.venv/Scripts/python.exe -m pytest -q tests/extensions/`
  - `.\doctor.bat --smoke`
  - `python scripts/validate-repo.py`

---

### Batch 2 — Unified Runtime Learning Harness (LearnHarness + Native Mastery Merged)
* **Goal:** Make LearnHarness an active, runtime-enforced part of DeepTutor's `MasteryLoopPipeline` and `AgentLoop` over ONE canonical `LearningProgress` store — eliminating phantom prompt-only tools and split-brain state.
* **Exact Touch Surface:**
  - **Zone 4 (new package `deeptutor/extensions/unified_harness/`):**
    - `tools.py` — real `BaseTool` implementations: `dag_probe_step`, `dag_probe_done`, `dag_plan_init` (syncs Mermaid `graph TD` <-> `LearningProgress` `KnowledgePoint.prerequisite_ids`), `dag_coverage_check`.
    - `projection.py` — projects `LearningProgress` directly into the `PlanDagCanvas` JSON contract (replacing duplicate mastery state in `DiagnosticDagStore`).
    - `compaction_hook.py` — adapts Zone 3b `compaction.py` (`estimate_context_tokens`, `effective_compaction_threshold`, `select_compaction_cut`, `user_content_to_summary_text`) for `AgentLoop`'s context-window guard while preserving active probe/plan state and prompt-cache prefixes.
  - **Zone 1 (minimal `# [FORK-HOOK: unified_harness]` seams, 3–5 lines each):**
    - `deeptutor/capabilities/mastery/loop.py :: MasteryLoopCapability` — mount unified harness tools alongside `MASTERY_TOOL_NAMES` and route `diagnostic_dag` mode through `MasteryLoopPipeline` instead of a static prompt-only block.
    - `deeptutor/capabilities/mastery/mode.py :: MODES`, `TOOL_MODES` — add `PROBE = "probe"` mode so `dag_probe_step` / `dag_probe_done` / `dag_plan_init` are call-time enforced just like `OUTLINE`/`STUDY`/`REVIEW`.
    - `deeptutor/agents/loop/agent_loop.py` — call `compaction_hook.py` before provider context-window overflow.
  - **Frontend (`web/features/diagnostic-dag/`):**
    - Repoint `DiagnosticDagPanel.tsx` and `PlanDagCanvas.tsx` to read the unified `LearningProgress` DAG projection endpoint.
* **Checklist:**
  - [x] Create `deeptutor/extensions/unified_harness/{__init__,tools,projection,compaction_hook}.py`.
  - [x] Wire `# [FORK-HOOK: unified_harness]` seams in `mastery/mode.py`, `mastery/loop.py`, and `agents/loop/agent_loop.py`.
  - [x] Migrate `/api/pentagram/diagnostic-dag/*` routes to read/write canonical `LearningProgress` via `projection.py` (with one-time read fallback for legacy `diagnostic_dag.json`).
  - [x] Update `DiagnosticDagPanel.tsx` to consume the unified projection and show live `probe`/`outline`/`study`/`review` stage transitions.
  - [x] Add end-to-end tests proving a turn in `probe` mode calls `dag_probe_step` -> `dag_probe_done` -> `dag_plan_init` and updates `LearningProgress` directly.
* **Verification:**
  - `.venv/Scripts/python.exe -m pytest -q tests/extensions/ tests/capabilities/mastery/`
  - `cd web && npm run check:fast`

---

### Batch 3 — Adaptive Prerequisite Diagnostic, FIRe-Lite & Configurable Enforcement Levels
* **Goal:** Turn the unified harness into a cognitive-science-grade mastery engine with configurable active-learning enforcement levels, KST-inspired prerequisite diagnostics, FSRS + Fractional Implicit Repetition (FIRe-lite), interleaved review mixing, and deterministic STEM sandbox verification.
* **Exact Touch Surface:**
  - **Settings Schema (`data/user/settings/learning_enforcement.json`):**
    - Presets: `level_0_reference` (free exploration), `level_1_assisted_socratic` (guided questioning, hints open), `level_2_mastery_gated` *(default for study: frontier lock, attempt-first collapsed solutions, worked->faded->cold ladder, sandbox STEM check)*, `level_3_strict_exam` (zero-hint lockout until independent attempt, mandatory fresh-surface retest of misses).
    - Granular overrides: `frontier_prerequisite_lock`, `attempt_first_ui_lock`, `worked_faded_cold_ladder`, `sandbox_stem_verification`, `personal_kg_3q_promotion_gate`.
  - **Zone 4 (`deeptutor/extensions/unified_harness/`):**
    - `enforcement.py` — loads/saves `learning_enforcement.json` with lock & shape guard; exposes `/api/settings/learning-enforcement`.
    - `diagnostic.py` — KST-inspired binary-search diagnostic over `KnowledgePoint.prerequisite_ids` (passing a descendant infers/credits mastered prerequisites; failing narrows downward to bracket exact floor & ceiling in 5–12 questions).
    - `fire_scheduler.py` — FSRS + FIRe-lite `RetentionScheduler` implementation (solving a child node propagates decaying fractional stability/review credit to mastered ancestors; failing flags weak ancestors for diagnostic re-check).
    - `interleaver.py` — interleaved multi-topic practice mixer (1 frontier concept + 2 decaying/confusable concepts; blocks same-target repetition) + error-type remediation micro-drills (`structural`, `deviation`, `application`, `metacognitive` -> targeted drills + auto-queued Anki cards).
    - `stem_verifier.py` — routes numeric/symbolic/code answers in `Practice` mode through DeepTutor's Python sandbox (`sympy` / `pytest`) before granting `verified` quantitative mastery.
  - **Zone 1 (minimal `# [FORK-HOOK: unified_harness]` seams):**
    - `deeptutor/learning/policy.py :: next_objective` — respect `kp.prerequisite_ids` frontier unlocking (only expose nodes whose prerequisites are mastered unless explicitly overridden and logged).
    - `deeptutor/learning/scheduler.py` — allow plugging in `fire_scheduler.py` as the active `RetentionScheduler`.
  - **Frontend (`web/features/mastery/` & settings):**
    - Enforcement Level selector (Levels 0–3 + granular toggles) in Settings and Study header.
    - Attempt-First UI Lock component in `Teach`/`Practice` mode (collapses worked solutions and hints behind a mandatory learner-attempt input when enabled).
* **Checklist:**
  - [x] Implement `enforcement.py` + REST route + UI selector (Levels 0–3 + granular toggles).
  - [x] Implement `diagnostic.py` (KST-inspired binary-search pruning over `prerequisite_ids`) and wire frontier gating into `deeptutor/learning/policy.py :: next_objective` via `# [FORK-HOOK]`.
  - [x] Implement `fire_scheduler.py` (FSRS + FIRe-lite ancestor credit) and plug into `scheduler.py`.
  - [x] Implement `interleaver.py` (interleaved review mixer + error-type micro-drills) and `stem_verifier.py` (Python sandbox verification gate).
  - [x] Add Attempt-First UI lock + Worked -> Faded -> Unassisted progress indicator in the web study surface.
* **Verification:**
  - `.venv/Scripts/python.exe -m pytest -q tests/extensions/ tests/learning/`
  - `cd web && npm run check:fast`

---

### Batch 4 — Cross-Capability Learner Model, Active Reading & Today's Study Queue
* **Goal:** Make every DeepTutor capability learner-aware, close the active-reading-to-SRS loop, and eliminate multi-app decision fatigue with a single daily launch strip.
* **Exact Touch Surface:**
  - **Cross-Capability Learner Model & Proposition Graph (`deeptutor/extensions/unified_harness/learner_model.py`):**
    - Canonical store for atomic propositions, recurring misconceptions, per-topic staleness/last-studied timestamps, and preferred explanations/analogies (fulfilling `@contract :: pentagram-interop`).
    - Inject a compact append-only learner-state snapshot into Chat, Solve, Research, and YouTube capabilities; write back behavioral evidence when the learner demonstrates or misses a concept outside Mastery mode.
  - **Active Reading & Incremental Extraction (`deeptutor/extensions/active_reading/`):**
    - Cloze and image-occlusion card extraction directly from `mastery_topic_source_index` PDF/textbook pages into `AnkiConnect` (`:8765`) with `xref_id` + `deeptutor://` backlinks.
    - Incremental highlight queue, grounded paragraph-level citations, 1-click concept-cluster pack export/re-import, and explicit `gaussboard://` / `mermaid-manager://` deep-link hooks.
    - Optional 3-question Active Gate when promoting a research/YouTube note from `DeepTutor/Staging/` into verified Obsidian `Zettelkasten` (`personal_kg`).
  - **Today's Study Queue Home Launcher (`web/features/study-queue/` + `GET /api/pentagram/study-queue`):**
    - Single compact launcher strip at the top of DeepTutor's home screen aggregating: (1) Active prerequisite frontier node, (2) Overdue FSRS reviews & Anki mobile leeches (`:8766`), (3) Untriaged YouTube queue items, (4) Stale concept clusters, and a **1-click "Start 20-Min Active Session"** button.
* **Checklist:**
  - [x] Implement `learner_model.py` (propositions, misconceptions, staleness, preferred analogies) and wire read/write hooks into non-mastery capabilities.
  - [x] Implement `deeptutor/extensions/active_reading/` (PDF cloze/occlusion -> AnkiConnect, incremental highlight queue, 3-question `personal_kg` promotion gate, GaussBoard/Mermaid deep-link helpers).
  - [x] Implement `GET /api/pentagram/study-queue` and `web/features/study-queue/TodayStudyQueue.tsx` with 1-click 20-minute active session launch.
  - [x] Run full repository verification and update `docs/PRODUCT.md`, `docs/ARCHITECTURE.md`, and `docs/RUNBOOK.md`.
* **Verification:**
  - `.venv/Scripts/python.exe -m pytest -q`
  - `cd web && npm run check`
  - `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`
