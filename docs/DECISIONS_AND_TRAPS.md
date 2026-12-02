# Architectural Decisions, Pivots & Landmines (`DECISIONS_AND_TRAPS.md`)

> **1-Line Summary:** Records why this fork chose its approaches, what failed, who decided, and which code must never be "simplified" back into a bug. *(Merge-by-merge history lives in `docs/modules/upstream-merge-history.md`; the audit ledger lives in `docs/modules/fork-audit-history.md`.)*

## 1. Architectural Decisions, Pivots & Audit Waivers

### [DECISION: Fork-and-Merge Instead of Rebase] | Aliases: upstream sync, v1.7.2, custom commits, history preservation
> **1-Line Summary:** Official releases are merged into the fork on a dedicated branch, never rebased over, so local commits stay intact and auditable.
* **Links:** `[FLOW: Upstream Release Intake]`, `[FEATURE: Upstream Sync Without Regression]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Original User Intention:** Keep every local feature and customization while still receiving official updates.
* **Options Considered:**
  * **Rejected:** Rebase local commits onto each upstream tag. Cleaner linear history, but every conflict is replayed commit by commit and local SHAs disappear.
  * **Chosen:** Merge the upstream tag into `sync/vX.Y.Z`, resolve conflicts once, verify, then fast-forward `main`. The merge commit records exactly which side won each collision.
* **Visual Pivot Map:**

```mermaid
flowchart LR
    classDef failNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff
    classDef workNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef doneNode fill:#15803d,stroke:#14532d,color:#ffffff

    A1[Replay local commits]:::failNode -->|"repeats conflicts"| A2[Local SHAs rewritten]:::failNode
    B1[Merge tag once]:::workNode -->|"resolve collisions"| B2[Verify branch]:::workNode
    B2 -->|"fast-forward"| B3([main keeps local history]):::doneNode

    subgraph Legend["Legend (Color Guide)"]
        L1[Red = Rejected rebase path]:::failNode
        L2[Teal = Active merge path]:::workNode
        L3([Green = Preserved result]):::doneNode
    end
```

* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _python_interpreter`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`

### [DECISION: Browser-Side Export with Vetted OSS Builders] | Aliases: export engine, docx, pdf-lib, offline export, zero-dependency
> **1-Line Summary:** Export stays in the browser, but the hand-rolled DOCX/PDF stacks were replaced by `docx`, `pdf-lib`, and `@pdf-lib/fontkit`; no server-side document service was introduced.
* **Links:** `[FEATURE: Multi-Format Export Engine]`, `[FLOW: Conversation Export]`, `[SUBSYSTEM: Browser Export Pipeline]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Original User Intention:** Export any conversation to Word, Excel, PDF, HTML, Markdown, JSON, or text without losing formatting or depending on a server.
* **Options Considered:**
  * **Rejected:** Server-side `python-docx` / reportlab endpoints. Adds Python dependencies, fights the streaming model, and breaks whenever upstream moves the API.
  * **Chosen:** Browser builders in `web/lib/export/`: `docx` for Word, `pdf-lib` for PDF, a small OOXML zip for Excel, standalone HTML, Markdown, JSON, and text. The original hand-rolled DOCX/PDF stack was superseded after the `L-09` goldens proved the migration safe.

```mermaid
flowchart LR
    classDef failNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff
    classDef workNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef doneNode fill:#15803d,stroke:#14532d,color:#ffffff

    A1[Server document service]:::failNode -->|"adds API coupling"| A2[Breaks on upstream refactor]:::failNode
    B1[Normalized conversation]:::workNode -->|"OSS builders"| B2[Word / PDF / Excel]:::workNode
    B2 -->|"download locally"| B3([No server or API key]):::doneNode

    subgraph Legend["Legend (Color Guide)"]
        L1[Red = Rejected server path]:::failNode
        L2[Teal = Browser builders]:::workNode
        L3([Green = User outcome]):::doneNode
    end
```

* **Code Anchors:**
  * `web/lib/export/exporter.ts :: exportSession`
  * `web/lib/export/docx-builder.ts :: buildDocxBlob`
  * `web/lib/export/pdf-builder.ts :: buildPdfBlob`

### [DECISION: Human-Editable JSON for Model Preferences] | Aliases: pin model, hide model, model_preferences.json
> **1-Line Summary:** Model display names, pins, hides, and availability flags live in plain JSON and a small REST surface, not in a database or generated catalog.
* **Links:** `[FEATURE: Model Preferences, Pinning & Hiding]`, `[FLOW: Model Catalog and Preferences]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Original User Intention:** Rearrange and declutter the model picker without editing source, and keep those choices across updates.
* **Options Considered:**
  * **Rejected:** Store preferences in the session database. Survives restarts but not a clean reinstall, and is hard for the learner to inspect.
  * **Chosen:** `data/user/settings/model_preferences.json`, read by the backend and toggled through `/api/settings/model-preferences/*`, with locked writes and a shape guard.
* **Code Anchors:**
  * `deeptutor/services/subagent/model_preferences.py :: load_model_preferences`
  * `deeptutor/api/routers/settings.py :: update_model_preferences`
  * `web/components/chat/home/AnswerModeMenu.tsx :: ModelPreferenceActions`

### [DECISION: One Interpreter Path for CLI App Installs] | Aliases: uv, venv, pip, Windows Scripts, interpreter_path
> **1-Line Summary:** Installation always resolves the environment's interpreter through one shared helper, whether the environment came from `uv` or the stdlib `venv`.
* **Links:** `[FEATURE: CLI Apps Runtime]`, `[FLOW: Windows Launch and CLI App Install]`
* **Decision Maker:** `[DECIDED BY: AGENT - Approved by Human]`
* **Original User Intention:** Local CLI apps must install and run on Windows, including when `uv` is present.
* **Options Considered:**
  * **Rejected:** Compute the interpreter inline in the installer. It drifted from `bin_dir`, so pip could install into one directory while the app looked in another.
  * **Chosen:** `interpreter_path()` and `bin_dir()` share `_env_bin_dir()`, and the `uv` fast path uses the same resolved interpreter.

```mermaid
flowchart LR
    classDef failNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff
    classDef workNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef doneNode fill:#15803d,stroke:#14532d,color:#ffffff

    A1[Inline path guess]:::failNode -->|"drifts from runtime"| A2[App not found]:::failNode
    B1[interpreter_path]:::workNode -->|"shares helper"| B2[bin_dir]:::workNode
    B2 -->|"install and run agree"| B3([Executable resolves]):::doneNode

    subgraph Legend["Legend (Color Guide)"]
        L1[Red = Divergent path math]:::failNode
        L2[Teal = Shared helper]:::workNode
        L3([Green = Verified resolution]):::doneNode
    end
```

* **Code Anchors:**
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`
  * `deeptutor/services/cli_apps/paths.py :: interpreter_path`
  * `deeptutor/services/cli_apps/installer.py :: _steps`

### [DECISION: Apache-2.0 License Stays] | Aliases: licensing, PolyForm, fork license, attribution
> **1-Line Summary:** The fork keeps the upstream Apache-2.0 license because a fork cannot relicense Apache-2.0 code; this is a deliberate exception to the agent protocol's default PolyForm rule.
* **Links:** `[TRAP: Taking Upstream Wholesale in Custom Subsystems]`
* **Decision Maker:** `[DECIDED BY: AGENT - Approved by Human]`
* **Options Considered:**
  * **Rejected:** Replace `LICENSE` with PolyForm Noncommercial. Not legally available for a derivative of Apache-2.0 code, and it would strip rights upstream granted.
  * **Chosen:** Keep Apache-2.0, preserve upstream notices, and record third-party credits in `THIRD_PARTY_NOTICES.md`.
* **Code Anchors:**
  * `THIRD_PARTY_NOTICES.md`
  * `CITATION.cff`

### [DECISION: Search-First Documentation, No Index File] | Aliases: aliases, one-line summary, grep docs, doc blueprint, four-file suite
> **1-Line Summary:** Documentation uses typed slug headers, everyday aliases, and one-line summaries instead of a central index; the fork's visual log is folded into `ARCHITECTURE.md` rather than kept as a separate file.
* **Links:** `[FEATURE: Upstream Sync Without Regression]`, `[TRAP: Line Numbers as Documentation Anchors]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Original User Intention:** Stop agents from bulk-reading the docs folder and burning context on irrelevant pages, while keeping one searchable place for each kind of knowledge.
* **Options Considered:**
  * **Rejected:** A hand-maintained `INDEX.md` plus a separate `VISUAL_LOG.md`. Both go stale and duplicate content that belongs beside the feature or subsystem.
  * **Chosen:** `### [TYPE: Slug] | Aliases: ...` plus `> **1-Line Summary:**` on the next line, symbol anchors instead of line numbers, deep dives under `docs/modules/`, and Mermaid flows inside `ARCHITECTURE.md`.
* **Code Anchors:**
  * `docs/PRODUCT.md`
  * `docs/ARCHITECTURE.md`

### [DECISION: Deterministic Export Snapshots Guard Format Migrations] | Aliases: L-09, export snapshots, golden files, VISUAL_GUIDE.html, AGENTS trim
> **1-Line Summary:** All seven export formats are locked behind deterministic golden snapshots before any library migration; the old HTML visual guide and standalone visual log were retired in favour of Markdown flows.
* **Links:** `[FEATURE: Multi-Format Export Engine]`, `[FLOW: Conversation Export]`, `[TRAP: Duplicate Table Rendering in Export Builders]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Original User Intention:** Ensure export library migrations cannot silently regress formatting or CJK/math fidelity, and keep visual documentation readable in GitHub and Obsidian without duplicating global protocol text.
* **Options Considered:**
  * **Rejected:** Migrate DOCX and PDF libraries directly while keeping the monolithic `VISUAL_GUIDE.html` and the full universal protocol copy inside root `AGENTS.md`. High risk of silent export regressions and documentation drift.
  * **Chosen:** Land `L-09` first (UTC ZIP headers, frozen metadata timestamps, normalized PDF hashes, fixed multi-element fixture), then migrate under the golden guard. The visual log was later folded into `docs/ARCHITECTURE.md`; `docs/VISUAL_GUIDE.html` and `docs/VISUAL_LOG.md` no longer exist.
* **Code Anchors:**
  * `web/tests/lib/export-snapshots.spec.ts :: exportSession`
  * `web/lib/export/zip.ts :: getDosDateTime`
  * `web/lib/export/types.ts :: EXPORT_LIMITS`

### [DECISION: Fork-Isolated Extensions With Minimal Hook Seams] | Aliases: fork isolation, extensions, FORK-HOOK, upstream merge safety, pentagram module
> **1-Line Summary:** All new fork features live under `deeptutor/extensions/<feature>/` (and `web/features/<feature>/`), touching upstream files only via minimal `# [FORK-HOOK: <feature>]` registration calls.
* **Links:** `[FEATURE: Upstream Sync Without Regression]`, `[FLOW: Upstream Release Intake]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Options Considered:** Rejected scattering fork logic into upstream files (recurring merge conflicts); chose isolated stdlib-first packages under `deeptutor/extensions/` + `tests/extensions/` with `# [FORK-HOOK]` seams.
* **Code Anchors:** `deeptutor/extensions/pentagram/network.py :: resolve_bind_host`, `deeptutor/extensions/pentagram/registry.py :: load_ecosystem_registry`, `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`

### [DECISION: Direct-Reuse-From-Open-Notebook-And-LearnHarness] | Aliases: open notebook, learnharness, content-core, podcast-creator, transformations, diagnostic dag, license non-issue
> **1-Line Summary:** Reuse packages, prompts, algorithms, and UI components directly from `lfnovo/open-notebook` and `amosblomqvist/learnharness` inside `deeptutor/extensions/` and `web/features/` instead of rebuilding from scratch, while skipping SurrealDB in favor of `RAG Manager` (`:27130`).
* **Links:** `[WISHLIST: LearnHarness-Diagnostic-DAG-And-Open-Notebook-Workflow]`, `[WISHLIST: YouTube-Queue-Transcript-Triage-And-Obsidian-RAG-Bridge]`, `[FLOW: LearnHarness-OpenNotebook-Integration-Blueprint]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(planning recorded; implementation deferred)*
* **Options Considered:**
  * **Rejected:** Building a separate standalone repo (`YouTube Digest Manager`) or adopting Open Notebook's SurrealDB / LearnHarness's Electron shell. Fragments the learning ecosystem and duplicates `RAG Manager` (`:27130`) and `DeepTutor`'s runtime.
  * **Chosen:** Treat upstream licensing as a non-issue for this personal fork; directly reuse `content-core`, `podcast-creator` (routed to `Paradee TTS :8855`), Open Notebook's Transformations + 3-state context toggles, and LearnHarness's Measure → Plan DAG → Teach → Practice prompts, graph/coverage/compaction logic, and React DAG views behind `# [FORK-HOOK]` seams.
* **Full Blueprint:** [learnharness-open-notebook-blueprint.md](modules/learnharness-open-notebook-blueprint.md)

### [DECISION: Consume-Centralized-Concept-Graph-From-RAG-Manager] | Aliases: lightrag, hipporag, raptor, learning ontology, concept graph, rag_manager, zero duplication, antigravity on demand
> **1-Line Summary:** Host the primary LightRAG + Learning-Ontology + HippoRAG (Personalized PageRank) + optional RAPTOR concept graph and tiered RAM/SSD vector store inside `RAG Manager` (`:27130`) and have DeepTutor query it through `RagManagerPipeline` rather than building duplicate per-book LightRAG/GraphRAG indexes inside DeepTutor.
* **Links:** `[WISHLIST: RAG-Manager-Concept-Graph-Retrieval]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(planning recorded; implementation deferred)*
* **Options Considered:**
  * **Rejected:** Indexing hundreds of 1,000-page books separately inside DeepTutor's local LightRAG/GraphRAG KBs (duplicates storage, costs extra LLM tokens, and isolates the graph from Obsidian, Anki, and Antigravity).
  * **Chosen:** Keep DeepTutor's existing `rag_manager` connected KB (`deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`) as the retrieval bridge to `RAG Manager`'s centralized **Summary-First KG** (RAPTOR chapter summaries with ~30–35 IQ model → Learning-Ontology + LightRAG entity graph with ~55–65+ IQ model → zero-LLM HippoRAG PPR), **Cross-Encoder Reranker** (top-40 hybrid hits), and `xref_edges`, while reserving DeepTutor's built-in LightRAG only for optional ad-hoc experiments and using Antigravity on demand for live concept synthesis.
* **Code Anchors:** `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`, `deeptutor/extensions/pentagram/rag_manager.py :: SUPPORTED_MODES`

---

## 2. Do-Not-Touch Engineering Landmines (Traps)

### [TRAP: Taking Upstream Wholesale in Custom Subsystems] | Aliases: merge conflict, export deleted, subagent lost, model picker reverted
> **1-Line Summary:** NEVER resolve a merge in `web/lib/export/`, `web/features/export/`, `deeptutor/services/subagent/`, or the model-preference routes by accepting upstream without comparing local behavior.
* **Links:** `[FEATURE: Upstream Sync Without Regression]`, `[FLOW: Upstream Release Intake]`
* **Strict Rule:** **NEVER** run `git checkout --theirs` across those paths. Resolve file by file, and keep the local implementation unless the human explicitly chooses upstream.
* **Why This Trap Exists (Plain English):** Upstream has no knowledge of this fork's export engine, extra backends, or pin/hide preferences. Git can merge them cleanly and still leave a caller pointing at the old shape.
* **Protected Code Anchors:**
  * `web/lib/export/exporter.ts :: exportSession`
  * `deeptutor/services/subagent/model_preferences.py :: load_model_preferences`
  * `deeptutor/services/subagent/registry.py :: _BACKENDS`

### [TRAP: Windows npm Shims Live at the Prefix Root] | Aliases: npm, .cmd, bin_dir, CLI app not found
> **1-Line Summary:** NEVER collapse Windows Node resolution back to `<prefix>/bin`; npm writes `.cmd` shims at the prefix root there.
* **Links:** `[FEATURE: CLI Apps Runtime]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`
* **Strict Rule:** **NEVER** remove the `AppRuntime.NODE` + `os.name == "nt"` branch in `bin_dir`, or the `.cmd` / `.bat` probing in `executable_path`.
* **Why This Trap Exists (Plain English):** POSIX npm uses `bin/`, Windows npm uses the prefix root plus `.cmd` and `.bat` shims. A single "clean" helper that assumes `bin/` makes every Windows CLI app look missing.
* **Protected Code Anchors:**
  * `deeptutor/services/cli_apps/paths.py :: bin_dir`
  * `deeptutor/services/cli_apps/paths.py :: executable_path`

### [TRAP: Duplicate Interpreter Path Math] | Aliases: pip installed nowhere, venv Scripts, uv, CLI app install
> **1-Line Summary:** NEVER compute the venv interpreter inline again; `interpreter_path()` and `bin_dir()` must share one calculation.
* **Links:** `[DECISION: One Interpreter Path for CLI App Installs]`, `[FEATURE: CLI Apps Runtime]`
* **Strict Rule:** **NEVER** reintroduce a local `python_in_venv`-style path expression in `installer.py`. Call `interpreter_path(env_dir)`.
* **Why This Trap Exists (Plain English):** The installer and the runtime resolve entry points independently. If their path math differs by one directory, installation reports success and execution fails later.
* **Protected Code Anchors:**
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: interpreter_path`

### [TRAP: Treating .env as Application Configuration] | Aliases: dotenv, settings, runtime config, missing key
> **1-Line Summary:** NEVER add `.env` loading as a configuration source; runtime settings belong in `data/user/settings/`.
* **Links:** `[FEATURE: Agent-Native Turn Pipeline]`, `[SUBSYSTEM: Durable Turn Execution]`
* **Strict Rule:** **NEVER** make a feature depend on a project-root `.env` value. Use the runtime settings service, and keep `.env` out of version control.
* **Why This Trap Exists (Plain English):** The project deliberately ignores `.env` at runtime. A feature that reads it works on the developer's machine and silently fails for every packaged install, where no such file exists.
* **Protected Code Anchors:**
  * `deeptutor/services/config/runtime_settings.py :: RuntimeSettingsService`

### [TRAP: Re-Wrapping Already-Normalized LaTeX] | Aliases: KaTeX parse error, matrix, aligned, cascading formula failure
> **1-Line Summary:** NEVER wrap a LaTeX environment that is already wrapped; the normalizer must be idempotent or one bad delimiter breaks every later formula.
* **Links:** `[FEATURE: Publication Vector PDF & LaTeX Hardening]`, `[FLOW: Conversation Export]`
* **Strict Rule:** **NEVER** change `wrapBareEnvironments` to wrap unconditionally, and never remove the delimiter scan that finds the true closing `\end`.
* **Why This Trap Exists (Plain English):** KaTeX fails the whole render when delimiters nest incorrectly. A matrix inside `$$...$$` that gets wrapped a second time produces a parse error that cascades through the message.
* **Protected Code Anchors:**
  * `web/lib/latex-normalize.ts :: wrapBareEnvironments`
  * `web/lib/latex.ts :: findDisplayClose`
  * `web/lib/markdown-display.ts :: PROTECTED_SPAN_REGEX`

### [TRAP: Assuming CREATE_NO_WINDOW Exists] | Aliases: Windows launcher, console flash, subprocess constant, detached worker
> **1-Line Summary:** NEVER replace the `getattr(subprocess, "CREATE_NO_WINDOW", ...)` fallback with a direct attribute access.
* **Links:** `[FEATURE: Windows Detached Launcher]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`
* **Strict Rule:** **NEVER** remove the fallback, even though it looks redundant on a normal Windows install.
* **Why This Trap Exists (Plain English):** The constant is Windows-only and is absent on some embedded or stripped Python builds. A direct access raises `AttributeError` at launch.
* **Protected Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`

### [TRAP: Line Numbers as Documentation Anchors] | Aliases: stale docs, grep target, doc drift
> **1-Line Summary:** NEVER cite a line number in documentation; every merge shifts it and the reference silently points at unrelated code.
* **Links:** `[DECISION: Search-First Documentation, No Index File]`
* **Strict Rule:** **NEVER** write a file path followed by a line number. Write the path and the function, class, or variable name instead.
* **Why This Trap Exists (Plain English):** The v1.7.2 merge moved hundreds of lines. A line-number anchor that was correct yesterday now points into a different function.
* **Protected Code Anchors:**
  * `docs/PRODUCT.md`
  * `docs/ARCHITECTURE.md`

### [TRAP: Browser Direct Calls to AnkiConnect or 0.0.0.0 Binds] | Aliases: AnkiConnect CORS, 8765, 0.0.0.0, hardcoded user path
> **1-Line Summary:** NEVER fetch `AnkiConnect` (`:8765`) directly from the web UI, bind default local servers to `0.0.0.0`, or hardcode personal `C:\Users\...` paths instead of reading `ecosystem-registry.json`.
* **Links:** `[WISHLIST: Pentagram & RAG Manager Integration]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
* **Strict Rule:** **NEVER** issue browser-side requests from Next.js directly to `http://127.0.0.1:8765`, **NEVER** treat `0.0.0.0` as the default bind in single-user Pentagram mode, and **NEVER** add new `C:\Users\<name>\...` fallback literals.
* **Why This Trap Exists (Plain English):** Live AnkiConnect only permits `http://localhost` and `app://obsidian.md` in its CORS list, so direct browser calls from `http://127.0.0.1:3782` fail. Binding `0.0.0.0` with auth disabled exposes unauthenticated APIs to the local network.
* **Protected Code Anchors:**
  * `deeptutor/api/run_server.py :: uvicorn.run`
  * `deeptutor/services/voice/adapters/paradee.py :: _resolve_paradee_dir`
  * `web/components/quiz/QuizViewer.tsx :: quizQuestionsToAnkiCards`

### [TRAP: Duplicate Table Rendering in Export Builders] | Aliases: table twice, table markdown, DOCX table, PDF table
> **1-Line Summary:** NEVER let an export builder re-parse table markdown; the adapter extracts tables once and returns table-free prose plus a structured `tables` array.
* **Links:** `[SUBSYSTEM: Browser Export Pipeline]`, `[FLOW: Conversation Export]`
* **Strict Rule:** **NEVER** render the raw message body and the extracted table in the same builder. Consume `cleanedText` and `tables[]` from `normalizeMessages`, and keep the adapter's fence-aware tokenizer canonical.
* **Why This Trap Exists (Plain English):** When the body still contained table markdown, DOCX and PDF printed every table twice. The bug survived because each builder looked correct in isolation.
* **Protected Code Anchors:**
  * `web/lib/export/adapter.ts :: extractMarkdownTables`
  * `web/lib/export/exporter.ts :: exportSession`

### [TRAP: Passing Unsupported Reasoning Effort to a Subagent] | Aliases: cmdc unknown effort, HTTP 400, variant unavailable, effort fallback
> **1-Line Summary:** NEVER pass a raw UI effort value to a CLI or API harness; resolve it through the shared fallback ladder first.
* **Links:** `[FEATURE: Cross-Provider Reasoning Effort Normalisation]`, `[FEATURE: Subagent Backends]`, `[FLOW: Subagent Consultation]`
* **Strict Rule:** **NEVER** invoke a subagent with an unvalidated `--effort` or `variant`. Normalize through `resolve_effort_with_fallback` and keep the rejection-retry fallback in each backend.
* **Why This Trap Exists (Plain English):** Command Code rejects `medium` for some models with a non-zero exit, and OpenCode returns HTTP 400 for an unavailable variant. A raw pass-through turns a harmless setting into a failed consultation.
* **Protected Code Anchors:**
  * `deeptutor/services/subagent/custom_catalog.py :: resolve_effort_with_fallback`
  * `deeptutor/services/subagent/command_code.py :: _EFFORT_ALIASES`
