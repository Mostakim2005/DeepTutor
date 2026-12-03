# System Architecture & Visual Flows (`ARCHITECTURE.md`)

> **1-Line Summary:** Single living visual map of how DeepTutor works, why each layer exists, canonical implementation anchors, color-coded subsystem flows, and safe extension recipes. *(Build and test commands live in root `AGENTS.md`; deep dives live in `docs/modules/`.)*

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
| Knowledge | Local LightRAG | Keeps embeddings and graph data on the learner's machine. |
| Tests | pytest, Vitest, Playwright, dependency-cruiser | Each layer has a fast check; the web gate runs without a backend. |

## 3. Core Subsystems & Visual Feature Flows

### [SUBSYSTEM: Durable Turn Execution] | Aliases: turn service, replay, reconnect, session recovery, stream bus
> **1-Line Summary:** A turn is admitted once, executed once, persisted as events, and replayed to any adapter that attaches later.
* **Links:** `[FLOW: Turn Submission and Replay]`, `[FEATURE: Agent-Native Turn Pipeline]`, `[TRAP: Treating .env as Application Configuration]`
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

### [SUBSYSTEM: Capability and Tool Composition] | Aliases: tools vs capabilities, plugin model, mount flags, registry
> **1-Line Summary:** A tool is one function the model may call; a capability owns the whole turn and decides which tools are mounted.
* **Links:** `[FLOW: Capability Turn Execution]`, `[FLOW: Tool Authorization and Mounting]`, `[FEATURE: Tool Registry & Context Gating]`
* **Code Anchors:**
  * `deeptutor/runtime/registry/capability_registry.py :: get_capability_registry`
  * `deeptutor/agents/_shared/tool_composition.py :: ToolMountFlags`
  * `deeptutor/agents/_shared/capability_result.py :: emit_capability_result`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### [SUBSYSTEM: Subagent Connectors] | Aliases: Command Code, OpenCode, Antigravity, DeepSeek Harness, ACP, handoff
> **1-Line Summary:** External coding agents are adapted behind one backend interface, with per-connection model and reasoning-effort settings.
* **Links:** `[FLOW: Subagent Consultation]`, `[FEATURE: Subagent Backends]`, `[TRAP: Passing Unsupported Reasoning Effort to a Subagent]`
* **Code Anchors:**
  * `deeptutor/services/subagent/registry.py :: _BACKENDS`
  * `deeptutor/services/subagent/command_code.py :: CommandCodeBackend`
  * `deeptutor/capabilities/subagent/binding.py :: connection_for_turn`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### [SUBSYSTEM: Browser Export Pipeline] | Aliases: docx, xlsx, pdf, html, markdown, export modal, anki csv
> **1-Line Summary:** The export modal gathers scope and element choices; the adapter normalizes messages and tables once; pure browser builders assemble downloadable files without a server.
* **Links:** `[FLOW: Conversation Export]`, `[FLOW: Export Presets and Anki Cards]`, `[FEATURE: Multi-Format Export Engine]`, `[TRAP: Duplicate Table Rendering in Export Builders]`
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

### [SUBSYSTEM: Windows Runtime and CLI Apps] | Aliases: detached launcher, CREATE_NO_WINDOW, venv, uv, npm shims
> **1-Line Summary:** Windows needs explicit creation flags and platform-specific executable directories; both are centralized so install and launch cannot disagree.
* **Links:** `[FLOW: Windows Launch and CLI App Install]`, `[FEATURE: Windows Detached Launcher]`, `[FEATURE: CLI Apps Runtime]`, `[TRAP: Assuming CREATE_NO_WINDOW Exists]`
* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`
* **Full Detail:** [runtime-internals.md](modules/runtime-internals.md)

### [SUBSYSTEM: Pentagram and RAG Manager Bridge] | Aliases: pentagram, rag_manager, combined obsidian, anki proxy, cliproxyapi, paradee, fork-hook, extensions, fsrs
> **1-Line Summary:** Fork-owned Pentagram code lives in `deeptutor/extensions/pentagram/` and `apps/desktop/src/pentagram-uri.mjs` behind minimal `# [FORK-HOOK: pentagram]` seams; all four Pentagram phases (loopback/auth/registry, RAG Manager KB + live Obsidian + loopback MCP, CLIProxyAPI/CLI/doctor/URI, and FSRS + AnkiConnect proxy) are live.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[WISHLIST: Pentagram & RAG Manager Integration]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`, `[TRAP: Browser Direct Calls to AnkiConnect or 0.0.0.0 Binds]`
* **Code Anchors:**
  * `deeptutor/extensions/pentagram/network.py :: resolve_bind_host`
  * `deeptutor/extensions/pentagram/registry.py :: load_ecosystem_registry`
  * `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`
  * `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`
  * `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search`
  * `deeptutor/extensions/pentagram/mcp_config.py :: merge_pentagram_mcp_servers`
  * `deeptutor/extensions/pentagram/providers.py :: build_cliproxyapi_provider_spec`
  * `deeptutor/extensions/pentagram/doctor_peers.py :: build_pentagram_doctor_checks`
  * `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs`
  * `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes`
  * `apps/desktop/src/pentagram-uri.mjs :: resolveDeepTutorRoute`
  * `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES`
  * `deeptutor/capabilities/obsidian/tools.py :: OBSIDIAN_TOOL_NAMES`
  * `deeptutor/api/run_server.py :: uvicorn.run`
* **Full Detail:** [pentagram-audit-and-upgrades.md](modules/pentagram-audit-and-upgrades.md)

### [FLOW: Turn Submission and Replay] | Aliases: submit turn, reconnect, replay, session recovery
> **1-Line Summary:** A submitted turn is admitted once, persisted as events, and replayed to a reconnecting client without a second model call.
* **Links:** `[FEATURE: Agent-Native Turn Pipeline]`, `[SUBSYSTEM: Durable Turn Execution]`
* **Plain-English Walkthrough:** The surface submits, the application service records, the engine executes, and the stream bus persists every event for replay.
* **Code Anchors:**
  * `deeptutor/app/service.py :: TurnApplicationService`
  * `deeptutor/runtime/stream_bus.py :: StreamBus`

### [FLOW: Capability Turn Execution] | Aliases: capability pipeline, stage progress, result envelope
> **1-Line Summary:** One capability owns the turn, runs its stages, and closes through the shared result envelope with cost data.
* **Links:** `[FEATURE: Capability Suite]`, `[SUBSYSTEM: Capability and Tool Composition]`
* **Plain-English Walkthrough:** The orchestrator selects a capability from the normalized context; the capability emits stage events and returns one envelope.
* **Code Anchors:**
  * `deeptutor/runtime/orchestrator.py :: ChatOrchestrator`
  * `deeptutor/runtime/registry/capability_registry.py :: get_capability_registry`

### [FLOW: Tool Authorization and Mounting] | Aliases: tool toggle, context gate, mount flags, sensitive tool
> **1-Line Summary:** User toggles plus capability requirements produce the authorized tool set; an ungranted tool never reaches the model.
* **Links:** `[FEATURE: Tool Registry & Context Gating]`, `[SUBSYSTEM: Capability and Tool Composition]`
* **Plain-English Walkthrough:** The composition layer intersects the user's toggles with context gates and capability requirements, then mounts only the resulting tools.
* **Code Anchors:**
  * `deeptutor/agents/_shared/tool_composition.py :: ToolMountFlags`
  * `deeptutor/tools/builtin/__init__.py :: USER_TOGGLEABLE_TOOL_NAMES`

### [FLOW: Model Catalog and Preferences] | Aliases: model picker, pin, hide, custom catalog, effort fallback, configure-ai
> **1-Line Summary:** The composer reads a merged, user-overridable model catalog and writes pin/hide/effort preferences through locked, human-editable JSON.
* **Links:** `[FEATURE: Model Preferences, Pinning & Hiding]`, `[FEATURE: Subagent Model Catalog & Composer Badges]`, `[DECISION: Human-Editable JSON for Model Preferences]`
* **Plain-English Walkthrough:** Catalog discovery merges built-in models with user overrides; preferences are cached by file stamp and mutated under a lock.
* **Code Anchors:**
  * `deeptutor/services/subagent/custom_catalog.py :: load_custom_catalogs`
  * `deeptutor/services/subagent/model_preferences.py :: load_model_preferences`
  * `web/components/chat/home/ModelSelector.tsx :: ModelOptionRow`

### [FLOW: Subagent Consultation] | Aliases: handoff, external coding agent, transcript stream, effort override
> **1-Line Summary:** A composer choice resolves to one backend and one model/effort pair, then streams a transcript back into the chat.
* **Links:** `[FEATURE: Subagent Backends]`, `[SUBSYSTEM: Subagent Connectors]`
* **Plain-English Walkthrough:** Binding resolves the backend and normalizes effort before any process starts; failures are surfaced, not hidden.
* **Code Anchors:**
  * `deeptutor/capabilities/subagent/binding.py :: connection_for_turn`
  * `deeptutor/services/subagent/registry.py :: get_backend`

### [FLOW: Windows Launch and CLI App Install] | Aliases: start server, detached worker, uv install, venv install, npm prefix
> **1-Line Summary:** Launch and install share platform path helpers so the interpreter used for installation is the one used at runtime.
* **Links:** `[FEATURE: Windows Detached Launcher]`, `[FEATURE: CLI Apps Runtime]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`
* **Plain-English Walkthrough:** The launcher uses explicit creation flags; the installer resolves one environment and one executable path per app.
* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: interpreter_path`

### [FLOW: Workspace and Skill Loading] | Aliases: workspace switcher, scoped skills, personas, Zettelkasten
> **1-Line Summary:** A workspace scopes resources, skills, and knowledge while sharing settings and subagents with the other workspace.
* **Links:** `[FEATURE: Dual Learning Workspaces]`, `[FEATURE: Learning Skills & Personas]`
* **Plain-English Walkthrough:** The workspace catalog resolves the active workspace; resource validation narrows skills and knowledge to that workspace for the turn.
* **Code Anchors:**
  * `deeptutor/services/workspace/catalog.py :: WorkspaceCatalogMixin`
  * `deeptutor/services/workspace/resources.py :: WorkspaceResources`

### [FLOW: Local TTS Playback] | Aliases: Paradee TTS, voice picker, silent auto-start, port 8855
> **1-Line Summary:** Choosing a Paradee voice lazily starts the local speech service and falls back cleanly when it is unavailable.
* **Links:** `[FEATURE: Local Paradee TTS Integration]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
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
* **To reuse Open Notebook or LearnHarness code:** place verbatim/minimal-port upstream files in Zone 3 (`deeptutor/extensions/_upstream/<repo>/` or `web/features/_upstream/<repo>/` with `UPSTREAM_PROVENANCE.json`) and all DeepTutor bridges/adapters in Zone 4 (`deeptutor/extensions/<bridge>/` or `web/features/<bridge>/`); see [learnharness-open-notebook-blueprint.md](modules/learnharness-open-notebook-blueprint.md).
