# Product Intent & Feature Map (`PRODUCT.md`)

> Permanent source of truth for what this DeepTutor fork must do and feel like, linking every active feature to its architecture flow, trap guards, and verification. *(Implementation code anchors live in `docs/ARCHITECTURE.md`.)*

## 1. Core Vision & User Experience Intent

* **What This App Does (Plain English):** DeepTutor is a lifelong, personalized tutoring companion. It answers questions, solves problems, researches topics, reads documents and media with the learner, builds mastery paths, and produces lessons, visualizations, and study artifacts inside durable workspaces that remember the learner.
* **How It Must Feel to Use:** Fast and calm on a local Windows machine. Every turn survives a restart. Light and dark themes stay readable with no contrast inversions. Nothing the learner installed or configured may disappear because upstream shipped an update.
* **Non-Negotiable Constraint:** This is a long-lived personal fork of `HKUDS/DeepTutor`. Upstream features are welcome; local customizations are never sacrificed to obtain them.

## 2. Active Features (Do Not Break)

### Agent Native Turn Pipeline
CLI, WebSocket, and SDK requests all pass through one durable service that persists, replays, and recovers every turn.
* **User Intention (Non-Negotiable):** A reply must not vanish because a browser tab closed or a process restarted. Reconnecting resumes the same turn instead of starting a new one.
* **Visual / UI Behavior:** Streaming text, tool activity, and status events appear incrementally; reconnecting replays the same events without duplication.
* **Verified By:** `tests/app/test_turn_application_service.py :: TurnApplicationService`

### Capability Suite
Eleven turn-owning capabilities cover conversation, questioning, solving, research, visuals, mastery learning, immersive reading, narrated video lessons, and audio overviews.
* **User Intention (Non-Negotiable):** Each capability keeps its own multi-stage behavior and emits the common result envelope, including cost data.
* **Visual / UI Behavior:** The composer selects a capability; stage progress appears in the chat timeline, and results render in the matching workspace.
* **Verified By:** `deeptutor plugin list` CLI smoke command

### Tool Registry & Context Gating
The model may call eight user-toggleable tools, while sensitive or workspace tools mount only when the context authorizes them.
* **User Intention (Non-Negotiable):** Turning a tool off in settings must actually remove it. A capability must not gain a tool it was not granted.
* **Visual / UI Behavior:** Settings lists the toggleable tools; unavailable tools stay out of the composer and out of model prompts.
* **Verified By:** `deeptutor plugin list` CLI smoke command

### Multi Format Export Engine
Any conversation can be exported to seven formats with per-element and per-message selection, entirely in the browser.
* **User Intention (Non-Negotiable):** Export must survive upstream updates, include native equations and real tables, and never require a server round trip or an API key.
* **Visual / UI Behavior:** The Export action opens a modal with message range, role filters, element toggles, and a live preview; the same action is available from the chat header and the session list.
* **Verified By:** `web/tests/lib/export-snapshots.spec.ts :: exportSession`

### Publication Vector PDF & LaTeX Hardening
A browser print engine produces paginated, searchable vector PDFs, a pdf-lib builder can embed a supplied Unicode font, and targeted normaliser patches stop cascading KaTeX failures.
* **User Intention (Non-Negotiable):** Exported math must look correct. A malformed delimiter must not swallow every following formula in the message.
* **Visual / UI Behavior:** PDF export offers true pagination, page numbers, and selectable Unicode text instead of a screenshot. The modal routes scripts the built-in PDF fonts cannot encode to the vector print path, so a conversation containing CJK, Cyrillic, Hebrew, Arabic, Devanagari, Thai, or Hangul never becomes tofu boxes.
* **Known Limit (Do Not Overclaim):** The pdf-lib path embeds a subsetted Unicode font only when `metadata.unicodeFontBytes` is supplied; no Unicode font asset is bundled, so non-Latin downloads still use the print path.
* **Verified By:** `web/tests/lib/chat-export-suite.spec.ts :: exportSession`

### Model Preferences, Pinning & Hiding
The model picker shows human-friendly names and lets the learner star favorites, hide unused models, flag plan-unavailable models, export/import preferences, and prune stale entries.
* **User Intention (Non-Negotiable):** Preferences are human-editable, portable across machines, persist across restarts and upstream updates, and never require editing source code.
* **Visual / UI Behavior:** A glowing star pins a model; an eye toggle hides it; hidden models remain reachable under a hidden drawer; stale or plan-unavailable models can be flagged and pruned cleanly.
* **Verified By:** `tests/unit/test_model_preferences_portability.py :: export_preferences_bundle`

### Cross Provider Reasoning Effort Normalisation
One effort scale in the UI is translated to each provider's accepted values so a model never rejects a request with an HTTP 400.
* **User Intention (Non-Negotiable):** Choosing one tier must not error out because a provider speaks a different set, and a promoted value must be visible rather than silent.
* **Visual / UI Behavior:** Effort pills in the composer reflect the supported tiers for the selected model.
* **Verified By:** `tests/services/llm/test_reasoning_params.py :: test_gemini_thinking_models_default`

### Windows Desktop Scripts & Model Catalog Setup
Single-click PowerShell/Batch launchers start, stop, and configure the app, while the `configure_ai.py` wizard manages custom API providers, live `/models` discovery, multi-model profiles, CLI harnesses, and preference pruning.
* **User Intention (Non-Negotiable):** A Windows user can run and configure the app without editing source code, and all provider credentials, custom harnesses, and model lists stay under `data/user/settings/`.
* **Visual / UI Behavior:** Interactive terminal wizard for API providers, OAuth subscriptions, CLI harnesses (`agy`, `cmdc`, `opencode`, `dsh`, `freebuff`), and preference portability.
* **Verified By:** `deeptutor config providers` CLI smoke command

### Subagent Model Catalog & Composer Badges
Each subagent backend publishes its live model catalog with user-owned JSON add/retire overrides and safe effort fallback, while the composer renders friendly labels and reasoning badges.
* **User Intention (Non-Negotiable):** Learners can add newly released models or retire unavailable ones in `data/user/settings/custom_model_catalogs.json` without editing Python code, and unsupported effort tiers degrade safely.
* **Visual / UI Behavior:** The model selector shows `ModelOptionRow` entries with a reasoning pill (`high`/`medium`/`low`), reflecting discovered models and user-owned overrides.
* **Verified By:** `tests/unit/test_custom_catalog.py :: test_add_remove_restore_and_merge`

### Subagent Backends
External coding agents run as first-class subagents behind one backend interface, with per-connection model and reasoning-effort settings.
* **User Intention (Non-Negotiable):** Each backend keeps its own transport and session rules; model and effort choices made in the composer reach the backend with safe fallback, and new CLI/ACP harnesses can be configured in `data/user/settings/custom_harnesses.json` without editing Python code.
* **Visual / UI Behavior:** The composer lists available auto-detected subagents and their model tiers; a run streams its transcript into the chat.
* **Verified By:** `tests/unit/test_custom_harnesses.py :: load_custom_harnesses`

### Windows Detached Launcher
The Windows launcher starts backend and frontend as detached processes without leaking or flashing console windows.
* **User Intention (Non-Negotiable):** Starting the app must not leave a visible console, and the detached worker must be stoppable through its recorded state.
* **Visual / UI Behavior:** The start command returns immediately; logs are written to the runtime home and the app opens in the browser or Electron shell.
* **Verified By:** `tests/runtime/test_launcher.py :: _launch_detached`

### CLI Apps Runtime
Catalogued command-line apps install into isolated per-app environments and execute with the correct Windows paths.
* **User Intention (Non-Negotiable):** An app installed with `uv` or the stdlib `venv` must resolve to the same interpreter and entry point. Windows `.cmd` shims must be found.
* **Visual / UI Behavior:** Settings shows install progress and logs; installed apps appear as callable tools.
* **Verified By:** `tests/services/cli_apps/test_state_and_paths.py :: bin_dir`

### Dual Learning Workspaces
Two purpose-built workspaces share settings, subagents, skills, and an Obsidian vault, with local LightRAG graph retrieval available to both.
* **User Intention (Non-Negotiable):** Workspace-specific skills and knowledge stay scoped to their workspace; the shared vault remains readable through wikilinks.
* **Visual / UI Behavior:** The workspace switcher lists both environments; each shows its own skills, knowledge bases, and recent sessions.
* **Verified By:** `deeptutor workspace show` CLI smoke command

### Learning Skills & Personas
Imported STEM and active-learning skills plus a Feynman-style layman persona shape how the tutor explains and tests understanding.
* **User Intention (Non-Negotiable):** Skills are plain files the learner can inspect, edit, and move between workspaces.
* **Visual / UI Behavior:** Skills appear in the workspace skill list; the layman persona is selectable wherever personas are offered.
* **Verified By:** `deeptutor skill list` CLI smoke command

### Upstream Sync Without Regression
The fork keeps a clean `upstream` remote and merges official releases on a dedicated branch so local commits remain intact and reviewable.
* **User Intention (Non-Negotiable):** A future upstream release must be installable with a merge, not a re-implementation. Local behavior wins every collision until the human decides otherwise.
* **Merge Record (v1.7.2):** 3 Windows collisions and 5 compatibility repairs; both sides kept.
* **Merge Record (v1.7.3):** 309 commits, 14 collisions (3 code, 11 locale); key-level JSON merge preserved 6,712 keys.
* **Merge Record (v1.7.4):** 6 commits; upstream recovery logic adopted, local Ed25519 signing key retained.
* **Merge Record (v1.7.7):** 1,010 commits (`v1.7.6` + `v1.7.7`); 26 file collisions resolved keeping additive fork + upstream behavior, local signing key retained, and Zone 3 upstreams audited.
* **Audit Remediation:** 25 defects and 7 UI issues reviewed and remediated, with explicit waivers documented; the item ledger lives in `docs/modules/fork-audit-history.md`.
* **Verified By:** `git remote -v` CLI smoke command

### Local Paradee TTS Integration
Local Paradee TTS (`http://127.0.0.1:8855/v1`) is a first-class voice provider with a voice picker and lightweight on-demand silent auto-start.
* **User Intention (Non-Negotiable):** Zero RAM is used until speech is requested; `stop.ps1` cleanly stops port `8855` alongside DeepTutor.
* **Visual / UI Behavior:** Voice settings list Paradee voices (`af_heart`, `am_puck`, `bf_isabella`, `bm_fable`); selecting one starts the local service silently when needed.
* **Verified By:** `tests/services/test_paradee_voice.py :: ParadeeTTSAdapter`

### Export Presets & Anki Cards
Learners can save reusable export presets, restore the last-used preset, and export quiz or mastery questions as Anki-importable CSV.
* **User Intention (Non-Negotiable):** Recurring study exports must not require re-selecting the same format and element toggles, and flashcards must import into Anki with stable fields.
* **Visual / UI Behavior:** The export modal exposes saved presets and a one-click Anki CSV action from quiz and mastery sessions.
* **Verified By:** `tests/unit/test_export_presets.py :: load_export_presets`; `web/tests/lib/anki-csv.spec.ts :: quizQuestionsToAnkiCards`

### Pentagram & RAG Manager Integration
Connects DeepTutor to `RAG Manager` (`:27130`), live+disk `Obsidian Agent Manager` (`:27125`), server-side `AnkiConnect` (`:8765`), `CLIProxyAPI` (`:8317`), and loopback-first bindings under `@contract :: pentagram-interop` (Phases 1–4 implemented under `deeptutor/extensions/pentagram/`).
* **Verified By:** `tests/extensions/test_pentagram_phase1.py :: test_pentagram_auth_scoped_mode`, `tests/extensions/test_pentagram_phase2.py :: test_rag_manager_pipeline_search_and_provenance`, `tests/extensions/test_pentagram_phase3.py :: test_doctor_pentagram_peer_probes_non_destructive`, `tests/extensions/test_pentagram_phase4.py :: test_anki_connect_proxy_http_roundtrip_and_offline_fallback`
* **User Intention:** Eliminate duplicate KB indexing, unsafe `0.0.0.0` defaults, hardcoded local paths, and browser-CORS blocks across DeepTutor, Obsidian, GaussBoard, Mermaid Manager, and Anki while keeping all fork code isolated under `deeptutor/extensions/`.

### LearnHarness Diagnostic DAG And Open Notebook Workflow
Incorporates LearnHarness's 4-stage diagnostic mastery loop (`Measure -> Plan DAG -> Teach -> Practice` + deterministic compaction) and Open Notebook's `content-core`, Fabric-style Transformations + Insight Cards, per-source 3-state context toggles (`Off`/`Summary`/`Full`), and multi-speaker podcasts (`Paradee TTS`) directly into the DeepTutor fork (Phases A, C, D implemented).
* **Verified By:** `tests/extensions/test_transformations_phase_a.py :: test_store_seeds_defaults_and_crud_roundtrip`, `tests/extensions/test_multi_speaker_podcast_phase_c.py :: test_multi_speaker_paradee_synthesis_and_offline_fallback`, `tests/extensions/test_diagnostic_dag_phase_d.py :: test_stage_transitions_quiz_statuses_coverage_and_compaction`
* **User Intention:** Probe baseline understanding via a concept DAG before lecturing and provide source-centric transformations, granular context control, and multi-speaker local podcasts without adopting a separate app or database.

### YouTube Queue Transcript Triage And Obsidian RAG Bridge
Receives YouTube URLs or watch-queue batches over loopback HTTP from `Web Clipper Manager`, extracts captions/chapters via `content-core` / `video_learning` (with `RAG Manager` Groq Whisper fallback), generates timestamped Watch-or-Skip summaries via Transformations, saves canonical `xref_id` notes into Obsidian `Zettelkasten` (migrating legacy `Nihon` fallback in Batch 1), and triggers `RAG Manager` (`:27130`) re-indexing (Phase B implemented).
* **Verified By:** `tests/extensions/test_youtube_queue_phase_b.py :: test_extractor_captioned_and_whisper_fallback`, `tests/extensions/test_youtube_queue_phase_b.py :: test_ingest_idempotency_by_video_id`
* **User Intention:** Read a timestamped summary before watching a long video, jump straight to high-signal `?t=` segments, and automatically compound takeaways into Obsidian `Zettelkasten` and `RAG Manager`.

### Unified Learning Harness And Pentagram Spine (Batches 1–4)
Unifies LearnHarness (Zone 3b) directly onto canonical `LearningProgress` behind thin `# [FORK-HOOK: unified_harness]` seams, enforces Pentagram loopback/staging contracts (`Zettelkasten` `DeepTutor/Staging/`, `X-Local-Token` + Host/Origin guards, `:8766` Anki lapse pull-back, Wave 2 study snapshots), adds configurable active-learning enforcement levels (0–3), KST-inspired binary-search prerequisite diagnostics, FIRe-lite FSRS, interleaved practice mixing, sandbox STEM verification, cross-capability learner snapshots, active-reading cloze/occlusion + 3-question `personal_kg` promotion gate, and Today's Study Queue (`GET /api/pentagram/study-queue`).
* **Verified By:** `tests/extensions/test_unified_harness_batch2.py :: test_probe_mode_gating_and_e2e_tool_flow`, `tests/extensions/test_unified_harness_batch3.py :: test_kst_binary_search_diagnostic_and_frontier_gating`, `tests/extensions/test_unified_harness_batch4.py :: test_study_queue_aggregates_frontier_due_stale_and_20min_plan`
* **User Intention:** Keep one canonical learner state across mastery, chat, solve, research, reading, Anki, and Obsidian with configurable rigor and zero split-brain databases.

### RAG Manager Concept Graph Retrieval
Extends DeepTutor's retrieval-only `RagManagerPipeline` (`deeptutor/extensions/pentagram/rag_manager.py :: RagManagerPipeline`) to consume `RAG Manager`'s centralized LightRAG + Learning-Ontology + HippoRAG (Personalized PageRank) + optional RAPTOR summary graph and `xref_edges` over `POST http://127.0.0.1:27130/retrieve` (`hybrid`, `graph`, `associative`, `summary` modes plus `cluster` and `domain` filters) with zero local index duplication.
* **Verified By:** `tests/extensions/test_pentagram_phase2.py :: test_rag_manager_pipeline_search_and_provenance`
* **User Intention:** Keep the concept graph centralized inside `RAG Manager` so all Pentagram apps share one conceptual map without duplicating 1,000-page book indexes inside DeepTutor.

## 3. Planned Features & App-Merge Wishlist
*(Phased roadmap, completed extension specs, and verification checklist live in [implementation-plan.md](modules/implementation-plan.md).)*

### Guided Upstream Intake
A repeatable checklist that diffs a new upstream tag, classifies commits by subsystem, and flags likely collisions before merging.
* **User Intention:** Make each future DeepTutor release a predictable, reviewable operation instead of manual archaeology.

### Release Automation
Tag-triggered builds that attach portable Windows and macOS artifacts instead of storing binaries in the repository.
* **User Intention:** Ship the fork's desktop build without committing build outputs.

### CLI JSON And Dry Run Tail Parity
Ensure remaining `deeptutor_cli` subcommands (`kb add/sync`, `workspace_cmd.py`, `partner.py`, `book.py`, `memory.py`) emit standardized `emit_cli_result()` `--format json` payloads and `0`/`1`/`2`/`3` exit codes.
* **User Intention:** Make every headless CLI workflow deterministic across Pentagram scripts and agents.

### Deferred Audit Backlog
Lateral features and OSS evaluations that were reviewed, deliberately deferred, and must not be silently dropped.
* **Deferred Lateral Items:** document import into a workspace (`L-02`), bulk workspace ZIP export (`L-04`), in-app transcript print parity (`L-05`), subagent trace sidecar (`L-07`), accessible export metadata (`L-08`), and an "explain this export" trust surface (`L-10`).
* **Deferred / Rejected OSS:** `reamkit` reference only (`OSS-03`), `officeParser` inverse import (`OSS-04`), MathJax as canonical TeX source (`OSS-05`), `exceljs` for export (`OSS-06`, retained only for previews), bundled Unicode font bytes for `pdf-lib` (`BUG-03`), and `OSS-07`.
* **User Intention:** Keep the reviewed backlog visible so a future audit re-evaluates it instead of rediscovering it.
