# Pentagram & Shared Infra Blueprint (`pentagram-audit-and-upgrades.md`)

> **1-Line Summary:** The authoritative Modules 11–15 plan connecting DeepTutor (`v1.7.4`) to `RAG Manager`, Obsidian Agent Manager, AnkiConnect, CLIProxyAPI, Ollama, cli-hub, and Paradee TTS across the five-app Pentagram. **Status: Phases 1–4 implemented under `deeptutor/extensions/pentagram/` and `apps/desktop/src/pentagram-uri.mjs`.**

### [FLOW: Pentagram Integration Roadmap] | Aliases: rag-manager, pentagram, combined obsidian, anki proxy, cliproxyapi, paradee, ecosystem-registry
> **1-Line Summary:** Keep today's local knowledge and file-export paths as fallbacks while adding loopback `RAG Manager` retrieval (`:27130`), a live-plus-disk Obsidian seam (`:27125`), a FastAPI Anki proxy (`:8765`), and registry-driven infra discovery.
* **Links:** `[WISHLIST: Pentagram & RAG Manager Integration]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`, `[FEATURE: Dual Learning Workspaces]`
* **Plain-English Walkthrough:** DeepTutor keeps its current LightRAG and Obsidian tools working. The roadmap adds a retrievable `rag_manager` KB type, a live Obsidian transport with a disk fallback, a server-side Anki push, and a registry that supplies ports and tokens. Each phase is independently verifiable and leaves the standalone app functional when a peer is closed.
* **Verified Current Baseline:** All four Pentagram phases are live under `deeptutor/extensions/pentagram/` and `apps/desktop/src/pentagram-uri.mjs`: loopback-first `127.0.0.1` binding, `ecosystem-registry.json` / `ecosystem-secrets.json` discovery, `PentagramBearerMiddleware`, portable Paradee discovery, `RagManagerPipeline` + `rag_manager` connected KB, live-first Obsidian `:27125` with disk fallback, loopback MCP injection, `CLIProxyAPI :8317` gateway preset, Ollama `127.0.0.1` runtime normalization, `cli-anything-*` discovery, `emit_cli_result` JSON/exit-code helpers, `deeptutor doctor` peer probes, `deeptutor://` desktop URI handling, FSRS spaced repetition with event replay, and the server-side FastAPI `/api/anki/*` proxy (`:8765`) with Practice Engine bank export.
* **Code Anchors:**
  * `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES`
  * `deeptutor/capabilities/obsidian/tools.py :: OBSIDIAN_TOOL_NAMES`
  * `deeptutor/services/rag/pipelines/lightrag_server/pipeline.py :: LightRagServerPipeline`

```mermaid
flowchart LR
    classDef coreNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef liveNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef planNode fill:#b45309,stroke:#78350f,color:#ffffff
    classDef peerNode fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef guardNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    DT([DeepTutor :8001 / :3782]):::coreNode
    DT -->|"live: LightRAG + Obsidian tools"| LOCAL[Local knowledge]:::liveNode
    DT -->|"live: CSV / TXT export"| FILE([Local study file]):::liveNode
    DT -.->|"planned: RagManagerPipeline"| RAG[RAG Manager :27130]:::planNode
    DT -.->|"planned: live :27125 + disk"| OAM[Obsidian :27125]:::planNode
    DT -.->|"planned: FastAPI proxy"| ANKI[AnkiConnect :8765]:::planNode
    DT -.->|"planned: gateway preset"| PROXY[CLIProxyAPI :8317]:::planNode
    DT -.->|"planned: on-demand TTS"| PAR[Paradee :8855]:::planNode
    REG[ecosystem-registry.json + secrets]:::guardNode -.->|"ports + Bearer tokens"| DT

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = DeepTutor core]):::coreNode
        L2[Teal = Live local behavior]:::liveNode
        L3[Amber = Planned peer bridge]:::planNode
        L4[Purple = Pentagram peer]:::peerNode
        L5[Red = Registry and secret boundary]:::guardNode
    end
```

## Module 11 — Architectural Decisions & Structural Robustness

### [DECISION: Loopback-First Binding & Pentagram Token Boundary] | Aliases: 0.0.0.0, 127.0.0.1, security_guard, auth.json
> **1-Line Summary:** Default the backend, frontend, and sandbox runner to `127.0.0.1` and add optional Bearer verification from `ecosystem-secrets.json`, instead of binding every interface with auth disabled.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[TRAP: Browser Direct Calls to AnkiConnect or 0.0.0.0 Binds]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(Phase 1 implemented)*
* **Status & Evidence:** `deeptutor/extensions/pentagram/network.py :: resolve_bind_host` defaults `run_server.py`, `deeptutor_cli/main.py` (`serve`, with opt-in `--allow-lan`), and `deeptutor/runtime/launcher.py` to `127.0.0.1`; `deeptutor/services/sandbox/runner/server.py` defaults to `RUNNER_HOST` or `127.0.0.1`. `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth` validates `Authorization: Bearer` against `tokens.deepTutor` in `ecosystem-secrets.json` (scoped to `/api/pentagram/*` and `X-Pentagram-Client` by default, or full-API via `DEEPTUTOR_PENTAGRAM_AUTH=enforce`).
* **Options Considered:**
  * **Rejected:** Keep `0.0.0.0` with auth disabled and rely on the local network being trusted. Any LAN device can reach unauthenticated APIs.
  * **Chosen:** Bind `127.0.0.1` by default, expose an explicit opt-in LAN flag (`--allow-lan` / `DEEPTUTOR_ALLOW_LAN=1`), and validate `Authorization: Bearer <token>` against `ecosystem-secrets.json` (`tokens.deepTutor`, UTF-8 without BOM) for cross-app calls.
* **Protected Code Anchors:**
  * `deeptutor/extensions/pentagram/network.py :: resolve_bind_host`
  * `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`
  * `deeptutor/api/run_server.py :: uvicorn.run`
  * `deeptutor/runtime/launcher.py :: _launch_detached`

### [DECISION: RAG Manager Connected KB & Combined Obsidian Transport] | Aliases: rag_manager kb, LightRagServerPipeline, ObsidianCapability
> **1-Line Summary:** Model `RAG Manager` (`:27130`) after `LightRagServerPipeline` as a retrievable KB provider and give `ObsidianCapability` a live `:27125` plus disk fallback, so vault knowledge is searchable without duplicating files or vectors.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[WISHLIST: Pentagram & RAG Manager Integration]`, `[WISHLIST: FSRS & CLI Automation Parity]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(Phase 2 implemented)*
* **Status & Evidence:** `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES` now registers `RAG_MANAGER_KB_TYPE = "rag_manager"`, and `deeptutor/services/rag/factory.py` routes `rag-manager` to `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`. `ObsidianSearchTool` and `ObsidianReadTool` try `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search` / `try_live_read` (`:27125`) first and fall back to local disk `vault.py`. `deeptutor/services/mcp/config.py :: load_mcp_config` merges registry-declared loopback MCP peers (`rag-manager`, `obsidian-agent-manager`) with in-memory Bearer headers.
* **Options Considered:**
  * **Rejected:** Keep copying Obsidian notes and EPUBs into separate vector stores. Duplicates embeddings and lets each app drift.
  * **Chosen:** Register `RAG_MANAGER_KB_TYPE = "rag_manager"` and a `rag-manager` provider that forwards `POST http://127.0.0.1:27130/retrieve` with `xref_id` and source metadata; upgrade `ObsidianCapability` to try live `:27125` first and fall back to `vault.py`.
* **Protected Code Anchors:**
  * `deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`
  * `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search`
  * `deeptutor/extensions/pentagram/mcp_config.py :: merge_pentagram_mcp_servers`
  * `deeptutor/knowledge/kb_types.py :: CONNECTED_KB_TYPES`
  * `deeptutor/capabilities/obsidian/tools.py :: OBSIDIAN_TOOL_NAMES`

### [DECISION: Single Ollama Embedding Owner & Shared Infra Registry Discovery] | Aliases: embeddinggemma-2, cliproxyapi, paradee-tts, ecosystem-registry
> **1-Line Summary:** Resolve local model, voice, and gateway endpoints from `ecosystem-registry.json`, register `CLIProxyAPI :8317` as a gateway, and keep multimodal `embeddinggemma-2:440m` execution centralized in `RAG Manager`.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[WISHLIST: Pentagram & RAG Manager Integration]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(blueprint approved; implementation pending)*
* **Status & Evidence:** `deeptutor/services/embedding/adapters/ollama.py :: OllamaEmbeddingAdapter` rejects multimodal `request.contents`, and its default endpoint still uses `localhost` rather than `127.0.0.1`. `CLIProxyAPI` runs on `127.0.0.1:8317` but has no built-in preset. `deeptutor/services/voice/adapters/paradee.py :: _resolve_paradee_dir` still carries a personal-path fallback, and the local Paradee server configures permissive CORS.
* **Options Considered:**
  * **Rejected:** Let DeepTutor and RAG Manager both load `embeddinggemma-2` concurrently. The local `OLLAMA_MAX_LOADED_MODELS=1` setting makes them thrash VRAM and model loads.
  * **Chosen:** Resolve paths and ports from `%USERPROFILE%\.local\share\ecosystem-registry.json`, normalize Ollama URLs to `127.0.0.1:11434`, add a `cliproxyapi` gateway spec at `http://127.0.0.1:8317/v1`, and delegate cross-modal retrieval to `RAG Manager`.
* **Protected Code Anchors:**
  * `deeptutor/services/embedding/adapters/ollama.py :: OllamaEmbeddingAdapter`
  * `deeptutor/services/voice/adapters/paradee.py :: _resolve_paradee_dir`
  * `deeptutor/services/config/provider_runtime.py :: TTS_PROVIDERS`

### [DECISION: Server-Side AnkiConnect Proxy Over Browser CORS Relaxation] | Aliases: AnkiConnect, 8765, CORS, QuizViewer, anki_export
> **1-Line Summary:** Keep AnkiConnect restricted to `127.0.0.1:8765` and route flashcard pushes through FastAPI instead of widening AnkiConnect's browser-origin list.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[FEATURE: Export Presets & Anki Cards]`, `[TRAP: Browser Direct Calls to AnkiConnect or 0.0.0.0 Binds]`
* **Decision Maker:** `[DECIDED BY: HUMAN]` *(blueprint approved; implementation pending)*
* **Status & Evidence:** AnkiConnect's live CORS list permits `http://localhost` and `app://obsidian.md`, not `http://127.0.0.1:3782`. DeepTutor currently generates only static files through `web/lib/export/anki-csv.ts :: quizQuestionsToAnkiCards` and `deeptutor/notes/anki_export.py :: render_anki_export`.
* **Options Considered:**
  * **Rejected:** Add DeepTutor's web origin to AnkiConnect and call `:8765` directly from the browser. Widens a security-sensitive local API and still breaks when the port changes.
  * **Chosen:** Add `POST /api/anki/push` and `GET /api/anki/status` to FastAPI, call `127.0.0.1:8765` server-side, keep offline `.apkg` / `.txt` fallbacks, and attach deterministic `xref_id` plus `deeptutor://` backlinks.
* **Protected Code Anchors:**
  * `web/lib/export/anki-csv.ts :: quizQuestionsToAnkiCards`
  * `deeptutor/notes/anki_export.py :: render_anki_export`
  * `web/components/quiz/QuizViewer.tsx :: quizQuestionsToAnkiCards`

## Module 12 — Automation & Agent Readiness (CLI, API, URI & MCP)

* **Standardize `--format json` and exit codes in `deeptutor_cli`:**
  * *Current gap:* Only `doctor.py`, `main.py` (`run`), `kb.py` (selected read subcommands), `notebook.py`, and `session_cmd.py` accept `--format json`; `kb add/create/sync`, `provider_cmd.py`, `config_cmd.py`, `memory.py`, `module.py`, `workspace_cmd.py`, `partner.py`, `plugin.py`, and `book.py` lack structured output.
  * *Action:* Add a shared `--json` alias and an `emit_cli_result()` helper in `deeptutor_cli/common.py`, with exit codes `0` success, `1` runtime failure, `2` validation error, and `3` dependency/service unreachable. Add `--dry-run` to `kb sync` and `kb add`.
* **Deployment `mcp.json` wiring (`strict=False` loopback access):**
  * *Current finding:* `deeptutor/services/mcp/network.py` blocks `127.0.0.0/8` for per-user configs but permits loopback for deployment-owned `mcp.json`.
  * *Action:* Register `obsidian-agent-manager` (`http://127.0.0.1:27125/mcp`) and `rag-manager` (`http://127.0.0.1:27130/mcp`) with Bearer header injection from `ecosystem-secrets.json`.
* **Desktop deep-link registration (`deeptutor://`):**
  * *Current finding:* `apps/desktop/src/main.mjs` has a single-instance lock and focus handling, but no protocol registration or route dispatch.
  * *Action:* Register the protocol for cold-start `process.argv` and warm `second-instance`, forwarding `/note/<id>`, `/quiz/<id>`, and `/notebook/<id>` to the Next.js view.

## Module 13 — External Leverage, OSS Reuse & Build vs. Adopt vs. Bridge

| Target Capability | Current DeepTutor Code | Strategy | Decision & Rationale |
| :--- | :--- | :--- | :--- |
| Unified cross-app multimodal search | `OBSIDIAN_KB_TYPE` excluded from `rag`; disk scan only | Bridge (`:27130`) | Connect `RAG Manager` as a `rag_manager` KB provider instead of duplicating `embeddinggemma-2:440m` inside DeepTutor. |
| Spaced-repetition scheduler | `deeptutor/services/practice/scheduler.py :: schedule` (SM-2) | Adopt (`fsrs`, MIT) | Replace SM-2 with FSRS while replaying stored `review_events`, then push cards live through the Anki proxy. |
| System CLI harness reuse | `deeptutor/services/cli_apps/` installs isolated venvs | Bridge (`cli-hub` / `.local/bin`) | Discover pre-installed `cli-anything-*` and `cli-hub` binaries from the registry before cloning duplicate venvs. |
| LLM subscription routing | Per-provider profiles in `model_catalog.json` | Bridge (`:8317`) | Add a `CLIProxyAPI` gateway preset and auto-import the Paradee profile into catalog discovery. |
| Document parsing & rich export | LightRAG, Docling, pymupdf4llm, `docx`, `pdf-lib`, Paradee | Keep existing OSS | The mature stack is already in place; only optional Unicode font bytes for the PDF builder remain deferred. |

## Module 14 — Lateral Features, QoL Upgrades & Ecosystem Ripple

* **Live + offline Obsidian sync:** Read active/unsaved context and outgoing links through `:27125` when Obsidian is open; otherwise read vault Markdown or invoke `cli-anything-obsidian`. Refactor `Obsidian Agent Manager/scripts/deeptutor_sync.py` to link workspace pins into `rag_manager` collections instead of copying notes.
* **Bidirectional flashcard flow:** Keep `.csv` and `render_anki_export` `.txt` downloads as offline fallbacks; add Send-to-Anki through the FastAPI proxy, attaching `xref_id`, `deeptutor://quiz/<id>` or `deeptutor://note/<id>`, and MathJax `\\(...\\)` formatting; add a Practice Engine bank export.
* **GaussBoard and Mermaid Manager grounding:** Consume `Nihon/Whiteboards/` companion notes (`gaussboard://`) and `.drawio.svg` diagrams (`mermaid-manager://`) returned by `RAG Manager`, inserting clickable `xref_id` links rather than writing whiteboard internals.
* **Extended Pentagram health check:** Extend `deeptutor/services/doctor.py` and the UI status checks to probe registry-declared peers (`:27130`, `:27125`, `:8317`, `:11434`, `:8765`, `:8855`) non-destructively, reporting `WARN` for closed optional apps.

## Module 15 — Phased Execution Roadmap & Verification Checklist

* **Phase 1 — Security, loopback, and infra safety *(implemented)*:** bound `127.0.0.1` by default across `run_server.py`, `deeptutor_cli/main.py`, `runtime/launcher.py`, and `sandbox/runner/server.py` via `deeptutor/extensions/pentagram/network.py`; added `PentagramBearerMiddleware` reading `ecosystem-secrets.json`; moved Paradee directory discovery to `ecosystem-registry.json` and removed the hardcoded personal path. *(Note: external Paradee server CORS config lives in the separate Paradee service repo.)*
* **Phase 2 — `RAG Manager` KB provider and Obsidian seam *(implemented)*:** implemented `RagManagerPipeline` (`rag_manager` KB type + `rag-manager` provider) with `xref_id` provenance, live-first Obsidian `:27125` search/read with disk fallback, and dynamic loopback MCP injection for `rag-manager` and `obsidian-agent-manager`.
* **Phase 3 — CLI parity, infra presets, and URI handler *(implemented)*:** added the `cliproxyapi` (`:8317`) gateway preset in `provider_registry.py`, normalized Ollama's default embed endpoint to `127.0.0.1:11434`, added `cli-anything-*` / `cli-hub` discovery, `emit_cli_result()` JSON + exit-code helpers, non-destructive `deeptutor doctor` peer probes, and `deeptutor://` desktop URI dispatch via `apps/desktop/src/pentagram-uri.mjs`.
* **Phase 4 — FSRS alignment and flashcard ripple *(implemented)*:** replaced SM-2 with `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs` (with `replay_review_events`); added `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes` (`GET /api/anki/status`, `POST /api/anki/push`, `POST /api/anki/practice-bank`) calling `127.0.0.1:8765` server-side with MathJax `\(...\)`, `xref_id`, `deeptutor://` backlinks, and offline TSV fallback. *(Note: `Obsidian Agent Manager/scripts/deeptutor_sync.py` pointer migration lives in the separate Obsidian Agent Manager repo.)*

### [FLOW: Pentagram Phase Verification] | Aliases: phase gate, loopback check, doctor peers, export snapshots
> **1-Line Summary:** Every phase must pass the local build, type, unit, i18n, export-snapshot, doctor, and loopback checks before the next phase starts.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[FEATURE: Upstream Sync Without Regression]`
* **Plain-English Walkthrough:** The same gates used for upstream intake apply to each integration phase, plus a non-destructive peer check that never hard-fails when an optional desktop app is closed.
* **Verification Commands:**
  1. `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli`
  2. `cd web && npm run typecheck && npm run check:fast`
  3. `python scripts/check_repo_hygiene.py`
  4. `deeptutor doctor --format json`
  5. `netstat -ano` to confirm no unintended `0.0.0.0` listeners
* **Code Anchors:**
  * `web/tests/lib/export-snapshots.spec.ts :: exportSession`
