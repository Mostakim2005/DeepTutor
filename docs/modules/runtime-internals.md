# Runtime Internals (`runtime-internals.md`)

> **1-Line Summary:** Deep-dive diagrams and anchor lists for capability/tool composition, subagent connectors, and the Windows launcher/CLI-app runtime; the canonical subsystem headers stay in `docs/ARCHITECTURE.md`.

## Capability and Tool Composition

* **Linked Subsystem:** `[SUBSYSTEM: Capability and Tool Composition]`
* **Plain-English Walkthrough:** `CapabilityRegistry` maps a normalized context to one turn-owning capability. `ToolRegistry` exposes single operations, while the shared composition module turns context, user toggles, and capability requirements into a `ToolMountFlags` set, so a sensitive tool cannot appear merely because the model asked for it.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    CTX([UnifiedContext]):::startNode -->|"select"| CR[CapabilityRegistry]:::processNode
    TOG[User toggles]:::processNode -->|"constrain"| TC[ToolMountFlags]:::processNode
    CR -->|"requires"| TC
    TC -->|"authorize"| TR[ToolRegistry]:::processNode
    TR -->|"run loop"| OUT([emit_capability_result]):::storeNode
    UNSAFE[Model requests ungranted tool]:::trapNode -.->|"blocked"| TC

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Context / Trigger]):::startNode
        L2[Teal = Registries and gates]:::processNode
        L3([Green = Result envelope]):::storeNode
        L4[Red = Blocked request]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/runtime/registry/capability_registry.py :: get_capability_registry`
  * `deeptutor/runtime/registry/tool_registry.py :: get_tool_registry`
  * `deeptutor/tools/builtin/__init__.py :: USER_TOGGLEABLE_TOOL_NAMES`
  * `deeptutor/tools/builtin/__init__.py :: CONFIGURABLE_BUILTIN_TOOL_NAMES`
  * `deeptutor/agents/_shared/tool_composition.py :: ToolMountFlags`
  * `deeptutor/agents/_shared/capability_result.py :: emit_capability_result`

## Subagent Connectors

* **Linked Subsystem:** `[SUBSYSTEM: Subagent Connectors]`
* **Plain-English Walkthrough:** Each backend owns its process or HTTP transport, session creation, transcript parsing, and error mapping. `binding.py` reads the composer's chosen connection, model, and effort for the turn; the registry resolves the backend; a non-zero exit is surfaced as a failure rather than a success with streamed text.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    U([Composer]):::startNode -->|"connection + model + effort"| B[binding.connection_for_turn]:::processNode
    B -->|"resolve"| R[Subagent registry]:::processNode
    R -->|"dispatch"| P[Backend process / HTTP]:::processNode
    P -->|"stream"| T([Transcript in chat]):::storeNode
    P -.->|"non-zero exit"| F[success = False + error]:::trapNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = User trigger]):::startNode
        L2[Teal = Routing and transport]:::processNode
        L3([Green = Streamed result]):::storeNode
        L4[Red = Failure path]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/services/subagent/registry.py :: _BACKENDS`
  * `deeptutor/services/subagent/registry.py :: list_backend_kinds`
  * `deeptutor/services/subagent/registry.py :: get_backend`
  * `deeptutor/services/subagent/command_code.py :: CommandCodeBackend`
  * `deeptutor/services/subagent/opencode_family.py :: OpencodeFamilyBackend`
  * `deeptutor/services/subagent/acp.py :: AcpBackend`
  * `deeptutor/capabilities/subagent/binding.py :: connection_for_turn`

## Model Preference Concurrency

* **Linked Decisions:** `[DECISION: Human-Editable JSON for Model Preferences]`
* **Plain-English Walkthrough:** The preferences file is user-editable by design, so reads are defensive: `_coerce()` drops anything that is not the expected shape instead of letting a stray string turn membership tests into substring matching. Mutations take `_WRITE_LOCK`, re-read inside the lock, and replace the file atomically through a unique temp file. Predicate helpers serve from a cache keyed on the file's `(path, mtime_ns, size)` stamp rather than re-parsing JSON for every model in a list response.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    UI([Custom UI]):::startNode -->|"toggle pin / hide"| API[Settings router]:::processNode
    API -->|"take _WRITE_LOCK"| PREFS[(model_preferences.json)]:::storeNode
    PREFS -->|"file stamp"| CACHE[Stamp-keyed cache]:::processNode
    CACHE -->|"predicates"| UI
    RACE[Two tabs write at once]:::trapNode -.->|"serialized"| API

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = User action]):::startNode
        L2[Teal = Locked service]:::processNode
        L3[(Green = User-owned file)]:::storeNode
        L4[Red = Race guard]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/services/subagent/model_preferences.py :: _coerce`
  * `deeptutor/services/subagent/model_preferences.py :: _WRITE_LOCK`
  * `deeptutor/services/subagent/model_preferences.py :: _stamp`
  * `deeptutor/services/subagent/model_preferences.py :: load_model_preferences`
  * `deeptutor/api/routers/settings.py :: update_model_preferences`

## Windows Runtime and CLI Apps

* **Linked Subsystem:** `[SUBSYSTEM: Windows Runtime and CLI Apps]`
* **Plain-English Walkthrough:** `_launch_detached` spawns a worker with `CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`, using a `getattr` fallback for stripped Python builds. CLI apps install into one environment per app. `interpreter_path` and `bin_dir` share `_env_bin_dir`, and Windows Node packages probe the npm prefix root for `.cmd` and `.bat` shims.

```mermaid
flowchart TB
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    S([Start command]):::startNode -->|"creation flags"| W[Detached worker]:::processNode
    C[App catalog]:::processNode -->|"per-app env"| E[Environment]:::processNode
    E -->|"uv or venv"| I[interpreter_path]:::processNode
    I -->|"shared helper"| B[bin_dir]:::processNode
    B -->|"prefix-root shims"| X([executable_path]):::storeNode
    D[Inline path math]:::trapNode -.->|"must not diverge"| I

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Trigger]):::startNode
        L2[Teal = Shared path logic]:::processNode
        L3([Green = Resolved executable]):::storeNode
        L4[Red = Divergence trap]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`
  * `deeptutor/runtime/launcher.py :: _spawn`
  * `deeptutor/runtime/launcher.py :: DETACHED_WORKER_ENV`
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`
  * `deeptutor/services/cli_apps/paths.py :: executable_path`
