# System Architecture & Visual Flows (`ARCHITECTURE.md`)

> Single living visual map of how DeepTutor works, why each layer exists, canonical implementation anchors, color-coded subsystem flows, and safe extension recipes. *(Build and test commands live in root `AGENTS.md`; deep dives live in `docs/modules/`.)*

## 1. High-Level Visual System Map

* **Plain-English Overview:** Every surface submits a turn to one durable application service. That service persists the turn, routes it through a turn engine and orchestrator to exactly one capability, and streams events back through a per-turn bus. Capabilities mount only authorized tools, and optional feature services (subagents, knowledge, export, CLI apps) hang off that core.

```mermaid
flowchart TB
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef guardNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    C([CLI / WebSocket / SDK]):::startNode -->|"submit turn"| APP[TurnApplicationService]:::processNode
    APP -->|"record admission"| STORE[(Session store)]:::storeNode
    APP -->|"route"| TE[TurnEngine]:::processNode
    TE -->|"orchestrate"| ORCH[ChatOrchestrator]:::processNode
    ORCH -->|"select one"| CAP[Capability]:::processNode
    CAP -->|"mount authorized"| TOOLS[ToolRegistry]:::processNode
    CAP -->|"emit events"| BUS[StreamBus]:::processNode
    BUS -->|"persist"| STORE
    STORE -->|"replay on reconnect"| C
    CAP -->|"delegate"| SUB[Subagent backends]:::processNode
    CAP -->|"retrieve"| RAG[Knowledge / LightRAG]:::processNode
    UI([Web UI]):::startNode -->|"loads export engine"| EXP[Export builders]:::processNode
    EXP -->|"downloads"| FILE([Local file]):::storeNode
    SETTINGS[data/user/settings]:::storeNode -.->|"runtime config"| APP
    DOTENV[Project .env]:::guardNode -.->|"never read at runtime"| APP

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Entry / Trigger]):::startNode
        L2[Teal = Core processing]:::processNode
        L3[(Green = Durable output)]:::storeNode
        L4[Red = Forbidden path]:::guardNode
    end
```

The invariant: entry points never instantiate an orchestrator directly. Persistence, submission identity, cancellation, replay, and recovery belong to the shared application/runtime path.

## 2. Tech Stack & Why We Chose It

| Layer | Tool / Library | Plain-English Reason Why |
| :--- | :--- | :--- |
| Backend runtime | Python 3.11–3.14 | `pyproject.toml` supports 3.11 through 3.14; the local venv is 3.12. |
| API / streaming | FastAPI + uvicorn + WebSocket | One process serves REST and the unified turn socket, so replay and auth share a boundary. |
| CLI | Typer | Thin commands call the same application service as the web app. |
| Frontend | Next.js 16 + React 19 + TypeScript 5 | App Router pages compose feature slices; dependency rules forbid cycles and upward imports. |
| Styling | Tailwind-style tokens + CSS variables | Light/dark themes keep WCAG contrast without inverting text. |
| Desktop | Electron 45 in `apps/desktop/` | Ships the same core without a second UI implementation. |
| Export | `docx`, `pdf-lib` + `@pdf-lib/fontkit`, browser print | Word and PDF use vetted OSS builders; XLSX stays a small OOXML zip; print handles every script. |
| Knowledge | `RAG Manager` (`:27130`) + Local LightRAG + `aiosqlite` + `content-core` | Centralized LightRAG/HippoRAG/ontology concept graph with zero duplicate book indexing, plus local SQLite stores for transformations and source extraction. |
| Tests | pytest, Vitest, Playwright, dependency-cruiser | Each layer has a fast check; the web gate runs without a backend. |

## 3. Core Subsystems & Visual Feature Flows

### Durable Turn Execution
A turn is admitted once, executed once, persisted as events, and replayed to any adapter that attaches later.
* **Plain-English Walkthrough:** A surface submits a request; the service records it before execution, the engine routes it to one capability, and every event is stored as it streams. A reconnecting client asks for the same turn and gets stored events instead of a second model call.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    C([CLI / WS / SDK]):::startNode -->|"submit"| A[TurnApplicationService]:::processNode
    A -->|"record admission"| S[(Session store)]:::storeNode
    A -->|"execute"| E[TurnEngine]:::processNode
    E -->|"route context"| P[Capability]:::processNode
    P -->|"emit"| B[StreamBus]:::processNode
    B -->|"persist"| S
    S -->|"replay on reconnect"| C
    P -.->|"crash before persist"| G[Recovery path]:::trapNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Entry / Trigger]):::startNode
        L2[Teal = Processing]:::processNode
        L3[(Green = Durable storage)]:::storeNode
        L4[Red = Failure guard]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/app/service.py :: TurnApplicationService`
  * `deeptutor/runtime/turn_engine.py :: TurnEngine`
  * `deeptutor/runtime/orchestrator.py :: ChatOrchestrator`
  * `deeptutor/runtime/stream_bus.py :: StreamBus`
  * `deeptutor/core/context.py :: UnifiedContext`

### Capability and Tool Composition
A tool is one function the model may call; one capability owns the whole turn, runs its stages, and emits through the shared result envelope with cost data. The composition layer intersects user toggles with context gates and capability requirements so ungranted tools never reach the model.
* **Code Anchors:**
  * `deeptutor/runtime/orchestrator.py :: ChatOrchestrator`
  * `deeptutor/runtime/registry/capability_registry.py :: get_capability_registry`
  * `deeptutor/agents/_shared/tool_composition.py :: ToolMountFlags`
  * `deeptutor/tools/builtin/__init__.py :: USER_TOGGLEABLE_TOOL_NAMES`
  * `deeptutor/agents/_shared/capability_result.py :: emit_capability_result`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### Subagent Connectors
External coding agents are adapted behind one backend interface, with per-connection model and reasoning-effort settings normalized before process launch and transcripts streamed back into chat.
* **Code Anchors:**
  * `deeptutor/services/subagent/registry.py :: _BACKENDS`
  * `deeptutor/services/subagent/registry.py :: get_backend`
  * `deeptutor/services/subagent/command_code.py :: CommandCodeBackend`
  * `deeptutor/capabilities/subagent/binding.py :: connection_for_turn`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### Browser Export Pipeline
The export modal gathers scope and element choices; the adapter normalizes messages and tables once; pure browser builders assemble downloadable files without a server.
* **Plain-English Walkthrough:** `ExportChatModal` collects message range, role filters, and element toggles. `normalizeMessages` extracts tables once and hands builders table-free prose plus a structured `tables` array, so no builder re-parses the message body. DOCX uses `docx`, PDF uses `pdf-lib` with a print fallback, and XLSX remains a small OOXML zip.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    M([ExportChatModal]):::startNode -->|"range + roles + elements"| A[adapter.normalizeMessages]:::processNode
    A -->|"cleaned text"| B[Format builders]:::processNode
    A -->|"tables[]"| B
    B -->|"seven formats"| D([Local download]):::storeNode
    B -.->|"non-Latin without font bytes"| P[Vector print path]:::trapNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = User trigger]):::startNode
        L2[Teal = Normalize and build]:::processNode
        L3([Green = Downloaded file]):::storeNode
        L4[Red = Script fallback]:::trapNode
    end
```

* **Code Anchors:**
  * `web/features/export/ExportChatModal.tsx :: ExportChatModal`
  * `web/lib/export/adapter.ts :: normalizeMessages`
  * `web/lib/export/exporter.ts :: exportSession`
  * `web/lib/export/docx-builder.ts :: buildDocxBlob`
  * `web/lib/export/pdf-builder.ts :: buildPdfBlob`
* **Full Detail:** [export-engine.md](modules/export-engine.md)

### Windows Runtime and CLI Apps
Windows needs explicit creation flags (`CREATE_NO_WINDOW` fallback + `close_fds=True`) and platform-specific executable directories; launch and install share `_env_bin_dir()` and `interpreter_path()` so installation and runtime always resolve the same executable.
* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`
  * `deeptutor/services/cli_apps/paths.py :: interpreter_path`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### Pentagram and RAG Manager Bridge
Fork-owned Pentagram code lives in `deeptutor/extensions/pentagram/` and `apps/desktop/src/pentagram-uri.mjs` behind minimal `# [FORK-HOOK: pentagram]` seams; all four Pentagram phases (loopback/auth/registry, RAG Manager KB + live Obsidian + loopback MCP, CLIProxyAPI/CLI/doctor/URI, and FSRS + AnkiConnect proxy) are live.
* **Code Anchors:**
  * `deeptutor/extensions/pentagram/network.py :: resolve_bind_host`
  * `deeptutor/extensions/pentagram/registry.py :: load_ecosystem_registry`
  * `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`
  * `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`
  * `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerClient._post_retrieve_sync`
  * `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search`
  * `deeptutor/extensions/pentagram/mcp_config.py :: merge_pentagram_mcp_servers`
  * `deeptutor/extensions/pentagram/providers.py :: build_cliproxyapi_provider_spec`
  * `deeptutor/extensions/pentagram/doctor_peers.py :: build_pentagram_doctor_checks`
  * `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs`
  * `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes`
  * `deeptutor/extensions/pentagram/anki_proxy.py :: sync_anki_lapses`
  * `deeptutor/extensions/pentagram/snapshots.py :: StudySnapshotStore`
  * `deeptutor/extensions/pentagram/snapshots.py :: mount_pentagram_snapshot_routes`
  * `deeptutor_cli/pentagram_cmd.py :: register`
  * `apps/desktop/src/pentagram-uri.mjs :: resolveDeepTutorRoute`
  * `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES`
  * `deeptutor/capabilities/obsidian/tools.py :: OBSIDIAN_TOOL_NAMES`
  * `deeptutor/api/run_server.py :: uvicorn.run`
* **Full Detail:** [implementation-plan.md](modules/implementation-plan.md) (`@contract :: pentagram-interop`, `@pc-manager/contracts/pentagram-interop.md`, `@pc-manager/initiatives/pentagram-rag-completion.md`)

### Open Notebook, YouTube Queue, Podcasts & Diagnostic DAG (Phases A–D)
Isolated under the Four-Way Separation (`Zone 3a` `_upstream/open_notebook/`, `Zone 3b` `_upstream/learnharness/`, `Zone 4` adapters):
* **Transformations & 3-State Context (Phase A):** `aiosqlite`-backed insight cards, `Off`/`Summary`/`Full` per-source context toggles (`assemble_source_context`), and Obsidian + RAG Manager export (`deeptutor/extensions/transformations/store.py :: TransformationStore`, `deeptutor/extensions/transformations/export_bridge.py :: export_insight_to_obsidian_and_rag`).
* **YouTube Queue (Phase B):** Loopback receiver from `Web Clipper Manager` extracting transcripts via `content-core`/`video_learning` + `RAG Manager` Groq Whisper fallback (`deeptutor/extensions/youtube_queue/extractor.py :: extract_youtube_transcript`).
* **Multi-Speaker Podcasts (Phase C):** 1–4 speaker `AudioOverviewScript` synthesis on `ParadeeTTSAdapter` (`deeptutor/extensions/transformations/podcast_profiles.py :: synthesize_multi_speaker_podcast`).
* **Diagnostic DAG & Unified Learning Harness (Batches 1–3 Implemented; Batch 4 Planned):** Zone 4 `deeptutor/extensions/unified_harness/` unifies LearnHarness (Zone 3b) directly onto canonical `LearningProgress` behind thin `# [FORK-HOOK: unified_harness]` seams:
  * **Tools & Runtime Hooks:** `deeptutor/extensions/unified_harness/tools.py :: DagProbeStepTool`, `DagProbeDoneTool`, `DagPlanInitTool`, `DagCoverageCheckTool`; `deeptutor/extensions/unified_harness/projection.py :: progress_to_dag_view` (single-truth DAG projection with legacy `diagnostic_dag.json` read fallback); `deeptutor/extensions/unified_harness/compaction_hook.py :: maybe_compact_messages` hooked in `deeptutor/agents/loop/agent_loop.py`.
  * **Adaptive Mastery & Enforcement (Batch 3):** `deeptutor/extensions/unified_harness/enforcement.py :: get_effective_enforcement_policy` (Levels 0–3 in `data/user/settings/learning_enforcement.json`), `deeptutor/extensions/unified_harness/diagnostic.py :: KstDiagnosticSession` (KST-inspired pruning + frontier lock in `deeptutor/learning/policy.py :: next_objective`), `deeptutor/extensions/unified_harness/fire_scheduler.py :: FireRetentionScheduler` (pluggable via `deeptutor/learning/scheduler.py :: create_retention_scheduler`), `deeptutor/extensions/unified_harness/interleaver.py :: build_interleaved_batch`, and `deeptutor/extensions/unified_harness/stem_verifier.py :: verify_math_answer` / `verify_code_answer`.
  * **Cross-Capability Learner Model, Active Reading & Study Queue (Batch 4):** `deeptutor/extensions/unified_harness/learner_model.py :: LearnerModelStore` + `build_learner_model_snapshot` (append-only `# [FORK-HOOK: unified_harness]` in `deeptutor/agents/loop/pipeline.py :: AgenticLoopPipeline._build_system_prompt`), `deeptutor/extensions/active_reading/extraction.py :: HighlightQueueStore` / `extract_cloze_cards` / `build_image_occlusion_card` / `export_cluster_pack`, `deeptutor/extensions/active_reading/promotion_gate.py :: promote_staging_note`, and `deeptutor/extensions/pentagram/study_queue.py :: build_study_queue`.
  * **Roadmap Ledger:** [unified-learning-harness-plan.md](modules/unified-learning-harness-plan.md) (Batches 0–4 complete).

### Model Catalog and Preferences
The composer reads a merged, user-overridable model catalog and writes pin/hide/effort preferences through locked, human-editable JSON.
* **Plain-English Walkthrough:** Catalog discovery merges built-in models with user overrides; preferences are cached by file stamp and mutated under a lock.
* **Code Anchors:**
  * `deeptutor/services/subagent/custom_catalog.py :: load_custom_catalogs`
  * `deeptutor/services/subagent/model_preferences.py :: load_model_preferences`
  * `web/components/chat/home/ModelSelector.tsx :: ModelOptionRow`

### Workspace and Skill Loading
A workspace scopes resources, skills, and knowledge while sharing settings and subagents with the other workspace.
* **Plain-English Walkthrough:** The workspace catalog resolves the active workspace; resource validation narrows skills and knowledge to that workspace for the turn.
* **Code Anchors:**
  * `deeptutor/services/workspace/catalog.py :: WorkspaceCatalogMixin`
  * `deeptutor/services/workspace/resources.py :: WorkspaceResources`

### Local TTS Playback
Choosing a Paradee voice lazily starts the local speech service and falls back cleanly when it is unavailable.
* **Plain-English Walkthrough:** The adapter checks the port, starts the service only when needed, and speaks through the OpenAI-compatible `/v1/audio/speech` endpoint.
* **Code Anchors:**
  * `deeptutor/services/voice/adapters/paradee.py :: ParadeeTTSAdapter`
  * `deeptutor/services/config/provider_runtime.py :: TTS_PROVIDERS`

## 4. Recipes: How to Add New Things Safely

* **To add a capability:** create `deeptutor/capabilities/<name>/capability.py`, declare it in the owning module manifest, register prompts, emit through `emit_capability_result`, and add a focused test.
* **To add a tool:** implement `BaseTool` and `ToolDefinition`, register it in `deeptutor/tools/builtin/__init__.py`, then choose `USER_TOGGLEABLE_TOOL_NAMES` or `CONFIGURABLE_BUILTIN_TOOL_NAMES` plus a `ToolMountFlags` gate.
* **To add an export format:** add a builder under `web/lib/export/`, export it from `index.ts`, extend `ExportFormat` in `types.ts`, wire `ExportChatModal`, and run `cd web && npm run typecheck`.
* **To add a subagent backend:** implement `SubagentBackend` in `deeptutor/services/subagent/`, register it in `registry.py`, add model options in `models.py`, normalize effort, and verify a real session.
* **To sync a new upstream release:** fetch tags, create `sync/vX.Y.Z`, merge with `--no-commit`, keep local behavior on collisions, run the check suite, commit, and fast-forward `main` only after approval.
* **To reuse Open Notebook or LearnHarness code:** place verbatim/minimal-port upstream files in Zone 3 (`deeptutor/extensions/_upstream/<repo>/` or `web/features/_upstream/<repo>/` with `UPSTREAM_PROVENANCE.json`) and all DeepTutor bridges/adapters in Zone 4 (`deeptutor/extensions/<bridge>/` or `web/features/<bridge>/`); see [implementation-plan.md](modules/implementation-plan.md).
