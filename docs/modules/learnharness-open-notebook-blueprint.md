# LearnHarness & Open Notebook Integration Blueprint (`learnharness-open-notebook-blueprint.md`)

> **1-Line Summary:** Audited, execution-ready blueprint and Four-Way Separation architecture for reusing `amosblomqvist/learnharness` and `lfnovo/open-notebook` inside `DeepTutor` without breaking upstream merges or bloating core dependencies. *(Status: Zone 3 cores, Zone 1 `# [FORK-HOOK]` seams, and Zone 4 Phases A–D bridges/UI implemented & verified; see [non-frontier-implementation-playbook.md](non-frontier-implementation-playbook.md).)*

### [FLOW: LearnHarness-OpenNotebook-Integration-Blueprint] | Aliases: learnharness, open notebook, four-way separation, content-core, podcast-creator, transformations, measure plan teach practice, prerequisite dag, context toggle, youtube queue
> **1-Line Summary:** Combines LearnHarness's diagnostic Measure → Plan DAG → Single-Step Teach → Practice loop with Open Notebook's `content-core`, Transformations, 3-state source context toggles, multi-speaker podcasts, and `Web Clipper Manager` YouTube queue ingestion under a strict Four-Way Separation.
* **Links:** `[WISHLIST: LearnHarness-Diagnostic-DAG-And-Open-Notebook-Workflow]`, `[WISHLIST: YouTube-Queue-Transcript-Triage-And-Obsidian-RAG-Bridge]`, `[DECISION: Direct-Reuse-From-Open-Notebook-And-LearnHarness]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
* **Plain-English Walkthrough:** External YouTube queues (from `Web Clipper Manager`), web links, PDFs, and notes enter a unified source list via `content-core` (with `RAG Manager` Groq Whisper fallback for uncaptioned videos). Reusable **Transformations** (including *Watch-or-Skip YouTube Triage*) run on DeepTutor's existing LLM + `aiosqlite` stack to attach persistent **Insight Cards** and write canonical `xref_id` notes into Obsidian `Nihon` (`:27125`) + `RAG Manager` (`:27130`). Inside chat/notebooks, each source has a 3-state context toggle (`Off` / `Summary` / `Full`), multi-speaker podcasts extend DeepTutor's existing `audio_overview` + `Paradee TTS` (`:8855`) pipeline (avoiding heavy LangGraph/Esperanto core dependencies), and `mastery` gains LearnHarness's **Measure → Plan DAG → Single-Step Teach → Practice** diagnostic mode.

```mermaid
flowchart TB
    classDef entryNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef extNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef peerNode fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef outNode fill:#15803d,stroke:#14532d,color:#ffffff

    WCM(["Web Clipper Manager<br/>Multi-Account YouTube Queue"]):::entryNode -->|"loopback URL handoff"| YQ["Zone 4: youtube_queue<br/>content-core + video_learning"]:::extNode
    DOCS(["PDFs, Web Links, Vault Notes"]):::entryNode --> YQ
    YQ -->|"source text + timestamps"| TR["Zone 4: transformations<br/>Zone 3a prompts + SQLite Insight Cards"]:::extNode
    TR -->|"xref_id note"| OBS["Obsidian Nihon (:27125)"]:::outNode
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

## 1. Architectural Soundness Audit (Code-Grounded)

**Overall Verdict: Sound — with three targeted scope refinements.**
Merging LearnHarness's diagnostic DAG loop and Open Notebook's source-centric workflow into `DeepTutor` is architecturally sound because `DeepTutor` already owns the durable turn pipeline (`TurnApplicationService`), multi-provider LLM/subagent stack, Pentagram bridge (`Obsidian :27125`, `RAG Manager :27130`, `AnkiConnect :8765`, `Paradee TTS :8855`), and the exact same frontend stack as both upstream repos (**Next.js 16 + React 19 + TypeScript 5**).

### Real Overlaps & Risks Found in Code

| Area | Finding from Codebase Inspection | Refinement Applied to This Plan |
| :--- | :--- | :--- |
| **`podcast-creator` vs. `audio_overview`** | `deeptutor/capabilities/audio_overview/pipeline.py :: AudioOverviewScript` already implements a deterministic, grounded two-voice pipeline with `ParadeeTTSAdapter` and zero LangChain dependencies. By contrast, `open-notebook`'s `podcast-creator` pulls in `langgraph`, `langchain-core`, `esperanto`, and `surreal-commands`. | **Do not pull LangGraph/Esperanto into core `.venv`.** In Phase C, generalize DeepTutor's native `audio_overview` pipeline to 1–4 configurable speaker profiles reusing Open Notebook's speaker/episode schemas & prompts (Zone 3a). Keep `podcast-creator` strictly optional (`deeptutor[podcasts]`) if ever needed. |
| **`open-notebook` backend coupling** | `downloads/open-notebook/api/routers/transformations.py` and `api/podcast_service.py` are tightly coupled to SurrealDB (`Transformation.get_all()`, `surreal_commands`) and LangGraph (`open_notebook.graphs.transformation`). | **Do not copy Open Notebook's SurrealDB/LangGraph backend.** Reuse **Zone 3a** verbatim for: (1) prompt templates (`prompts/transformation/`, `prompts/podcast/`), (2) React/TS 3-state context toggle & playground components (`ContextToggle.tsx`, `source-context.ts`, `TransformationPlayground.tsx`), and (3) PyPI `content-core`. Build the thin `aiosqlite` runner in Zone 4. |
| **`mastery` vs. LearnHarness DAG** | `deeptutor/capabilities/mastery/loop.py :: MasteryLoopCapability` already owns a mature turn-scoped loop (`read_source`, `mastery_mode`, `mastery_quiz`, `mastery_build`). LearnHarness's unique value is its prerequisite DAG (`src/core/graph.ts`, `coverage.ts`), deterministic compaction (`src/core/compaction.ts`), 4-stage prompts, and `@xyflow/react` visualizer. | **Extend `mastery` via `# [FORK-HOOK: diagnostic_dag]`** instead of replacing it. Port the small, pure-logic DAG/coverage/compaction algorithms into Python (Zone 3b) and reuse the React DAG UI directly in `web/` (Zone 3b). |
| **Licensing & Upstream Hygiene** | `DeepTutor` is `Apache-2.0`, `open-notebook` is `MIT`, and `learnharness` is `AGPL-3.0-only`. | Keep all LearnHarness code strictly isolated in **Zone 3b** (`_upstream/learnharness/`) with `UPSTREAM_PROVENANCE.json`. Never upstream Zone 3b to `HKUDS/DeepTutor`, and note AGPL-3.0 obligations if this personal fork is ever published publicly. |
| **CI Guardrails** | `.importlinter` forbids `deeptutor.core`/`runtime`/`capabilities` from importing `deeptutor.api`. `web/.dependency-cruiser.cjs` forbids circular imports and forbids `features/<name>/(model\|store\|transport)/` from importing `components/`. | All Zone 3 / Zone 4 paths under `deeptutor/extensions/` and `web/features/` pass both `.importlinter` and `dependency-cruiser` as long as imports flow strictly **Zone 4 → Zone 3** (never Zone 3 → Zone 4) and domain slices never import UI components. |

---

## 2. Four-Way Separation Architecture

To keep `upstream` (`HKUDS/DeepTutor`), `lfnovo/open-notebook`, and `amosblomqvist/learnharness` independently pullable and diffable, all code in this repository is partitioned into **four strict zones**:

| Zone | Purpose | Backend (`deeptutor/`) | Frontend (`web/`) | Mutation & Pull Policy |
| :--- | :--- | :--- | :--- | :--- |
| **Zone 1: Upstream DeepTutor Core** | Original `HKUDS/DeepTutor` codebase | `deeptutor/` (excluding `extensions/`), `apps/`, `docs-for-dev/` | `web/` (excluding fork features) | Pull via `upstream` release tags (`sync/vX.Y.Z`). Touch ONLY via minimal `# [FORK-HOOK: <feature>]` / `// [FORK-HOOK: <feature>]` seams. |
| **Zone 2: DeepTutor Fork Customizations** | Personal fork features native to DeepTutor | `deeptutor/extensions/pentagram/`, custom subagents, model preferences, Paradee TTS | `web/lib/export/`, `web/features/export/`, model picker badges | Owned by this fork; never overwritten wholesale on upstream merges. |
| **Zone 3a: Open Notebook Core Reuse** | Verbatim/minimal-port assets from `lfnovo/open-notebook` | `deeptutor/extensions/_upstream/open_notebook/` (+ PyPI `content-core`) | `web/features/_upstream/open-notebook/` | **No custom glue here.** Tracked by `UPSTREAM_PROVENANCE.json` (repo, commit SHA, source paths, MIT license). Refresh by pulling `downloads/open-notebook` and diffing. |
| **Zone 3b: LearnHarness Core Reuse** | Verbatim/minimal-port assets from `amosblomqvist/learnharness` | `deeptutor/extensions/_upstream/learnharness/` | `web/features/_upstream/learnharness/` | **No custom glue here.** Tracked by `UPSTREAM_PROVENANCE.json` (repo, commit SHA, source paths, AGPL-3.0-only notice). Refresh by pulling `downloads/learnharness` and diffing. |
| **Zone 4: Custom Glue & Adaptations** | Bridges, SQLite stores, Pentagram wiring, DeepTutor UI wrappers built *on top of* Zone 3 | `deeptutor/extensions/transformations/`, `youtube_queue/`, `diagnostic_dag/` | `web/features/notebook-sources/`, `web/features/diagnostic-dag/` | Imports from Zone 3 (one-way: **Zone 4 → Zone 3**). Owns all DeepTutor-specific hooks, SQLite persistence, Obsidian/RAG/FSRS/Anki/Paradee adapters. |

### Three-Upstream Pull & Refresh Workflow
1. **DeepTutor (`upstream`):** `git fetch upstream --tags` → merge tag on `sync/vX.Y.Z` → keep `# [FORK-HOOK]` seams and Zones 2–4 intact.
2. **Open Notebook (`downloads/open-notebook`):** `git -C downloads/open-notebook pull --ff-only` → diff tracked files listed in Zone 3a `UPSTREAM_PROVENANCE.json` → update Zone 3a cleanly without touching Zone 4 glue.
3. **LearnHarness (`downloads/learnharness`):** `git -C downloads/learnharness pull --ff-only` → diff tracked files listed in Zone 3b `UPSTREAM_PROVENANCE.json` → update Zone 3b cleanly without touching Zone 4 glue.

---

## 3. Hardened Phased Rollout (Execution-Ready)

### Phase A — Open Notebook Core (`content-core`, Transformations & 3-State Context)
* **Zone 3a Reuse:** Copy Open Notebook's prompt templates from `downloads/open-notebook/prompts/transformation/` into `deeptutor/extensions/_upstream/open_notebook/prompts/`, and adapt `ContextToggle.tsx` + `source-context.ts` into `web/features/_upstream/open-notebook/`. Optional PyPI `content-core>=2.3.0,<3` (falls back cleanly to DeepTutor `video_learning` + `RAG Manager` Whisper).
* **Zone 4 Glue:**
  1. Create `deeptutor/extensions/transformations/` with an `aiosqlite` store (`data/user/transformations.db`) for **Transformations** and per-source **Insight Cards** (including a built-in *Watch-or-Skip YouTube Triage* pattern emitting clickable `?t=<seconds>` links).
  2. Add a minimal `# [FORK-HOOK: notebook_sources]` seam in DeepTutor's turn context builder (`deeptutor/core/context.py :: UnifiedContext` / `deeptutor/runtime/orchestrator.py :: ChatOrchestrator`) to honor per-source `Off` / `Summary Only` / `Full Content` toggles from `web/features/notebook-sources/`.
  3. Wire `export_insight_to_obsidian_and_rag()` using `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search` (live-first `:27125` + disk fallback) and `POST http://127.0.0.1:27130/v1/ingest/event`.
* **Verification Gate:** Unit tests under `tests/extensions/test_transformations_phase_a.py` (SQLite CRUD, mock LLM execution, 3-state token budget builder, Obsidian/RAG payload) + `cd web && npm run check:fast`.

### Phase B — Browser Queue Receiver (`Web Clipper Manager` → `DeepTutor`)
* **Zone 4 Glue:**
  1. Create `deeptutor/extensions/youtube_queue/` exposing loopback-only Bearer-authenticated routes (`POST /api/pentagram/youtube/ingest`, `POST /api/pentagram/youtube/queue`) protected by `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`.
  2. Extract captions + chapters via `content-core` / `video_learning` (with `RAG Manager` Groq Whisper fallback when captions are absent), run the default *Watch-or-Skip* transformation, save a canonical `xref_id` note to Obsidian `Nihon`, trigger `RAG Manager` ingest, and return status + `obsidian://open?vault=Nihon&file=...`.
* **Verification Gate:** Unit/HTTP roundtrip tests under `tests/extensions/test_youtube_queue_phase_b.py` (loopback auth enforcement, captioned vs. Whisper-fallback path, batch queue idempotency).

### Phase C — Multi-Speaker Podcasts (Native `audio_overview` + `Paradee TTS`)
* **Zone 3a Reuse:** Reuse Open Notebook's speaker-profile & episode-profile schemas/prompts (`downloads/open-notebook/prompts/podcast/`) in `deeptutor/extensions/_upstream/open_notebook/prompts/podcast/`.
* **Zone 4 Glue:**
  1. Extend `deeptutor/capabilities/audio_overview/pipeline.py :: AudioOverviewScript` via a minimal `# [FORK-HOOK: multi_speaker_podcast]` seam to support 1–4 configurable speaker profiles mapped directly to `deeptutor/services/voice/adapters/paradee.py :: ParadeeTTSAdapter` (`127.0.0.1:8855/v1`: `af_heart`, `am_puck`, `bf_isabella`, `bm_fable`) — **zero LangGraph/Esperanto core dependency**.
  2. Surface speaker-profile presets in `web/features/notebook-sources/` alongside `audio_overview`.
* **Verification Gate:** Unit tests under `tests/extensions/test_multi_speaker_podcast_phase_c.py` (1–4 speaker script validation, Paradee voice mapping, offline fallback).

### Phase D — LearnHarness Diagnostic DAG Mode (`Measure → Plan → Teach → Practice`)
* **Zone 3b Reuse:** Port LearnHarness's pure-logic domain core (`downloads/learnharness/src/core/graph.ts`, `coverage.ts`, `compaction.ts`, and `src/agent/prompts/`) into `deeptutor/extensions/_upstream/learnharness/`, and adapt its interactive SVG DAG visualizer (`plan-core.ts`, `PlanDagCanvas.tsx`) into `web/features/_upstream/learnharness/` with zero extra npm dependencies.
* **Zone 4 Glue:**
  1. Create `deeptutor/extensions/diagnostic_dag/` persisting per-workspace concept DAG JSON (`unmeasured` / `gap` / `in_progress` / `verified`) under `data/user/workspaces/<ws>/diagnostic_dag.json`.
  2. Add a `# [FORK-HOOK: diagnostic_dag]` mode into `deeptutor/capabilities/mastery/loop.py :: MasteryLoopCapability` enforcing: **Measure** (probe prerequisites before lecturing) → **Plan** (editable DAG curriculum) → **Single-Step Teach** (active prediction/explain-back gate) → **Practice** (wired to `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs` and `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes`).
  3. Wrap the Zone 3b DAG canvas in `web/features/diagnostic-dag/` with optional `.mmd` (`Mermaid Manager`) and Obsidian `Nihon` export.
* **Verification Gate:** Unit tests under `tests/extensions/test_diagnostic_dag_phase_d.py` (DAG cycle rejection, coverage transitions, deterministic compaction, FSRS/Anki handoff) + `cd web && npm run check:fast`.

## 4. Implemented Code Anchors (Phases A–D)

* **Zone 3a (`_upstream/open_notebook`):**
  * `deeptutor/extensions/_upstream/open_notebook/source_context.py :: assemble_source_context`
  * `web/features/_upstream/open-notebook/ContextToggle.tsx :: ContextToggle`
  * `web/features/_upstream/open-notebook/source-context.ts :: computeSourceSelections`
* **Zone 3b (`_upstream/learnharness`):**
  * `deeptutor/extensions/_upstream/learnharness/plan.py :: parse_mermaid_plan`
  * `deeptutor/extensions/_upstream/learnharness/coverage.py :: coverage_of`
  * `deeptutor/extensions/_upstream/learnharness/compaction.py :: estimate_context_tokens`
  * `web/features/_upstream/learnharness/PlanDagCanvas.tsx :: PlanDagCanvas`
  * `web/features/_upstream/learnharness/plan-core.ts :: computePlanLayout`
* **Zone 4 (`transformations`, `youtube_queue`, `diagnostic_dag`, UI wrappers):**
  * `deeptutor/extensions/transformations/store.py :: TransformationStore`
  * `deeptutor/extensions/transformations/runner.py :: run_transformation`
  * `deeptutor/extensions/transformations/context_bridge.py :: inject_notebook_sources_into_context`
  * `deeptutor/extensions/transformations/export_bridge.py :: export_insight_to_obsidian_and_rag`
  * `deeptutor/extensions/transformations/podcast_profiles.py :: synthesize_multi_speaker_podcast`
  * `deeptutor/extensions/transformations/router.py :: mount_transformations_routes`
  * `deeptutor/extensions/youtube_queue/extractor.py :: extract_youtube_transcript`
  * `deeptutor/extensions/youtube_queue/router.py :: mount_youtube_queue_routes`
  * `deeptutor/extensions/diagnostic_dag/store.py :: DiagnosticDagStore`
  * `deeptutor/extensions/diagnostic_dag/mode.py :: DiagnosticDagEngine`
  * `deeptutor/extensions/diagnostic_dag/router.py :: mount_diagnostic_dag_routes`
  * `web/features/notebook-sources/components/NotebookSourcesPanel.tsx :: NotebookSourcesPanel`
  * `web/features/diagnostic-dag/components/DiagnosticDagPanel.tsx :: DiagnosticDagPanel`
