# Product Intent & Feature Map (`PRODUCT.md`)

> **1-Line Summary:** Permanent source of truth for what this DeepTutor fork must do and feel like, linking every active feature to its architecture flow, trap guards, and verification. *(Implementation code anchors live in `docs/ARCHITECTURE.md`.)*

## 1. Core Vision & User Experience Intent

* **What This App Does (Plain English):** DeepTutor is a lifelong, personalized tutoring companion. It answers questions, solves problems, researches topics, reads documents and media with the learner, builds mastery paths, and produces lessons, visualizations, and study artifacts inside durable workspaces that remember the learner.
* **How It Must Feel to Use:** Fast and calm on a local Windows machine. Every turn survives a restart. Light and dark themes stay readable with no contrast inversions. Nothing the learner installed or configured may disappear because upstream shipped an update.
* **Non-Negotiable Constraint:** This is a long-lived personal fork of `HKUDS/DeepTutor`. Upstream features are welcome; local customizations are never sacrificed to obtain them.

## 2. Active Features (Do Not Break)

### [FEATURE: Agent-Native Turn Pipeline] | Aliases: durable turns, replay, session recovery, turn engine, application service
> **1-Line Summary:** CLI, WebSocket, and SDK requests all pass through one durable service that persists, replays, and recovers every turn.
* **Links:** `[FLOW: Turn Submission and Replay]`, `[SUBSYSTEM: Durable Turn Execution]`, `[TRAP: Treating .env as Application Configuration]`
* **User Intention (Non-Negotiable):** A reply must not vanish because a browser tab closed or a process restarted. Reconnecting resumes the same turn instead of starting a new one.
* **Visual / UI Behavior:** Streaming text, tool activity, and status events appear incrementally; reconnecting replays the same events without duplication.
* **Verified By:** `tests/app/test_turn_application_service.py :: TurnApplicationService`

### [FEATURE: Capability Suite] | Aliases: chat, ask questions, deep solve, deep question, deep research, visualize, mastery path, reading, video lesson, math animator, audio overview
> **1-Line Summary:** Eleven turn-owning capabilities cover conversation, questioning, solving, research, visuals, mastery learning, immersive reading, narrated video lessons, and audio overviews.
* **Links:** `[FLOW: Capability Turn Execution]`, `[SUBSYSTEM: Capability and Tool Composition]`
* **User Intention (Non-Negotiable):** Each capability keeps its own multi-stage behavior and emits the common result envelope, including cost data.
* **Visual / UI Behavior:** The composer selects a capability; stage progress appears in the chat timeline, and results render in the matching workspace.
* **Verified By:** `deeptutor plugin list` CLI smoke command

### [FEATURE: Tool Registry & Context Gating] | Aliases: tools, web search, paper search, reason, brainstorm, image generation, video generation
> **1-Line Summary:** The model may call eight user-toggleable tools, while sensitive or workspace tools mount only when the context authorizes them.
* **Links:** `[FLOW: Tool Authorization and Mounting]`, `[SUBSYSTEM: Capability and Tool Composition]`
* **User Intention (Non-Negotiable):** Turning a tool off in settings must actually remove it. A capability must not gain a tool it was not granted.
* **Visual / UI Behavior:** Settings lists the toggleable tools; unavailable tools stay out of the composer and out of model prompts.
* **Verified By:** `deeptutor plugin list` CLI smoke command

### [FEATURE: Multi-Format Export Engine] | Aliases: export, download chat, Word, Excel, PDF, HTML, Markdown, JSON, text
> **1-Line Summary:** Any conversation can be exported to seven formats with per-element and per-message selection, entirely in the browser.
* **Links:** `[FLOW: Conversation Export]`, `[SUBSYSTEM: Browser Export Pipeline]`
* **User Intention (Non-Negotiable):** Export must survive upstream updates, include native equations and real tables, and never require a server round trip or an API key.
* **Visual / UI Behavior:** The Export action opens a modal with message range, role filters, element toggles, and a live preview; the same action is available from the chat header and the session list.
* **Verified By:** `web/tests/lib/export-snapshots.spec.ts :: exportSession`

### [FEATURE: Publication Vector PDF & LaTeX Hardening] | Aliases: print PDF, vector export, KaTeX errors, matrix formulas, equation systems, Unicode PDF
> **1-Line Summary:** A browser print engine produces paginated, searchable vector PDFs, a pdf-lib builder can embed a supplied Unicode font, and targeted normaliser patches stop cascading KaTeX failures.
* **Links:** `[FLOW: Conversation Export]`, `[TRAP: Re-Wrapping Already-Normalized LaTeX]`
* **User Intention (Non-Negotiable):** Exported math must look correct. A malformed delimiter must not swallow every following formula in the message.
* **Visual / UI Behavior:** PDF export offers true pagination, page numbers, and selectable Unicode text instead of a screenshot. The modal routes scripts the built-in PDF fonts cannot encode to the vector print path, so a conversation containing CJK, Cyrillic, Hebrew, Arabic, Devanagari, Thai, or Hangul never becomes tofu boxes.
* **Known Limit (Do Not Overclaim):** The pdf-lib path embeds a subsetted Unicode font only when `metadata.unicodeFontBytes` is supplied; no Unicode font asset is bundled, so non-Latin downloads still use the print path.
* **Verified By:** `web/tests/lib/chat-export-suite.spec.ts :: exportSession`

### [FEATURE: Model Preferences, Pinning & Hiding] | Aliases: star model, hide model, model catalog, friendly names, model picker, prune stale, unavailable model
> **1-Line Summary:** The model picker shows human-friendly names and lets the learner star favorites, hide unused models, flag plan-unavailable models, export/import preferences, and prune stale entries.
* **Links:** `[FLOW: Model Catalog and Preferences]`, `[DECISION: Human-Editable JSON for Model Preferences]`
* **User Intention (Non-Negotiable):** Preferences are human-editable, portable across machines, persist across restarts and upstream updates, and never require editing source code.
* **Visual / UI Behavior:** A glowing star pins a model; an eye toggle hides it; hidden models remain reachable under a hidden drawer; stale or plan-unavailable models can be flagged and pruned cleanly.
* **Verified By:** `tests/unit/test_model_preferences_portability.py :: export_preferences_bundle`

### [FEATURE: Cross-Provider Reasoning Effort Normalisation] | Aliases: reasoning effort, thinking level, Gemini 400, minimal effort, effort badges
> **1-Line Summary:** One effort scale in the UI is translated to each provider's accepted values so a model never rejects a request with an HTTP 400.
* **Links:** `[FLOW: Model Catalog and Preferences]`, `[TRAP: Passing Unsupported Reasoning Effort to a Subagent]`
* **User Intention (Non-Negotiable):** Choosing one tier must not error out because a provider speaks a different set, and a promoted value must be visible rather than silent.
* **Visual / UI Behavior:** Effort pills in the composer reflect the supported tiers for the selected model.
* **Verified By:** `tests/services/llm/test_reasoning_params.py :: test_gemini_thinking_models_default`

### [FEATURE: Windows Desktop Scripts & Model Catalog Setup] | Aliases: start.bat, stop.bat, configure-ai, provider keys, DEEPTUTOR_HOME, live models
> **1-Line Summary:** Single-click PowerShell/Batch launchers start, stop, and configure the app, while the `configure_ai.py` wizard manages custom API providers, live `/models` discovery, multi-model profiles, CLI harnesses, and preference pruning.
* **Links:** `[FLOW: Model Catalog and Preferences]`, `[FLOW: Windows Launch and CLI App Install]`
* **User Intention (Non-Negotiable):** A Windows user can run and configure the app without editing source code, and all provider credentials, custom harnesses, and model lists stay under `data/user/settings/`.
* **Visual / UI Behavior:** Interactive terminal wizard for API providers, OAuth subscriptions, CLI harnesses (`agy`, `cmdc`, `opencode`, `dsh`, `freebuff`), and preference portability.
* **Verified By:** `deeptutor config providers` CLI smoke command

### [FEATURE: Subagent Model Catalog & Composer Badges] | Aliases: Antigravity models, effort tier, model pill, friendly label, custom model catalog, effort fallback
> **1-Line Summary:** Each subagent backend publishes its live model catalog with user-owned JSON add/retire overrides and safe effort fallback, while the composer renders friendly labels and reasoning badges.
* **Links:** `[FLOW: Model Catalog and Preferences]`, `[SUBSYSTEM: Subagent Connectors]`
* **User Intention (Non-Negotiable):** Learners can add newly released models or retire unavailable ones in `data/user/settings/custom_model_catalogs.json` without editing Python code, and unsupported effort tiers degrade safely.
* **Visual / UI Behavior:** The model selector shows `ModelOptionRow` entries with a reasoning pill (`high`/`medium`/`low`), reflecting discovered models and user-owned overrides.
* **Verified By:** `tests/unit/test_custom_catalog.py :: test_add_remove_restore_and_merge`

### [FEATURE: Subagent Backends] | Aliases: Command Code, OpenCode, Antigravity, DeepSeek Harness, FreeBuff, Codex, Claude Code, Kimi, ACP, custom harness
> **1-Line Summary:** External coding agents run as first-class subagents behind one backend interface, with per-connection model and reasoning-effort settings.
* **Links:** `[FLOW: Subagent Consultation]`, `[SUBSYSTEM: Subagent Connectors]`, `[TRAP: Passing Unsupported Reasoning Effort to a Subagent]`
* **User Intention (Non-Negotiable):** Each backend keeps its own transport and session rules; model and effort choices made in the composer reach the backend with safe fallback, and new CLI/ACP harnesses can be configured in `data/user/settings/custom_harnesses.json` without editing Python code.
* **Visual / UI Behavior:** The composer lists available auto-detected subagents and their model tiers; a run streams its transcript into the chat.
* **Verified By:** `tests/unit/test_custom_harnesses.py :: load_custom_harnesses`

### [FEATURE: Windows Detached Launcher] | Aliases: start server, background worker, hidden console, CREATE_NO_WINDOW, launcher
> **1-Line Summary:** The Windows launcher starts backend and frontend as detached processes without leaking or flashing console windows.
* **Links:** `[FLOW: Windows Launch and CLI App Install]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`, `[TRAP: Assuming CREATE_NO_WINDOW Exists]`
* **User Intention (Non-Negotiable):** Starting the app must not leave a visible console, and the detached worker must be stoppable through its recorded state.
* **Visual / UI Behavior:** The start command returns immediately; logs are written to the runtime home and the app opens in the browser or Electron shell.
* **Verified By:** `tests/runtime/test_launcher.py :: _launch_detached`

### [FEATURE: CLI Apps Runtime] | Aliases: Blender, Calibre, ChromaDB, local tools, uv, venv, npm prefix
> **1-Line Summary:** Catalogued command-line apps install into isolated per-app environments and execute with the correct Windows paths.
* **Links:** `[FLOW: Windows Launch and CLI App Install]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`, `[TRAP: Windows npm Shims Live at the Prefix Root]`, `[TRAP: Duplicate Interpreter Path Math]`
* **User Intention (Non-Negotiable):** An app installed with `uv` or the stdlib `venv` must resolve to the same interpreter and entry point. Windows `.cmd` shims must be found.
* **Visual / UI Behavior:** Settings shows install progress and logs; installed apps appear as callable tools.
* **Verified By:** `tests/services/cli_apps/test_state_and_paths.py :: bin_dir`

### [FEATURE: Dual Learning Workspaces] | Aliases: STEM and Engineering, Polymath and Cognitive, Zettelkasten, LightRAG, knowledge graph
> **1-Line Summary:** Two purpose-built workspaces share settings, subagents, skills, and an Obsidian vault, with local LightRAG graph retrieval available to both.
* **Links:** `[FLOW: Workspace and Skill Loading]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
* **User Intention (Non-Negotiable):** Workspace-specific skills and knowledge stay scoped to their workspace; the shared vault remains readable through wikilinks.
* **Visual / UI Behavior:** The workspace switcher lists both environments; each shows its own skills, knowledge bases, and recent sessions.
* **Verified By:** `deeptutor workspace show` CLI smoke command

### [FEATURE: Learning Skills & Personas] | Aliases: EduHub, Khan tutor, Feynman, layman persona, study planner, quiz generator
> **1-Line Summary:** Imported STEM and active-learning skills plus a Feynman-style layman persona shape how the tutor explains and tests understanding.
* **Links:** `[FLOW: Workspace and Skill Loading]`, `[FEATURE: Dual Learning Workspaces]`
* **User Intention (Non-Negotiable):** Skills are plain files the learner can inspect, edit, and move between workspaces.
* **Visual / UI Behavior:** Skills appear in the workspace skill list; the layman persona is selectable wherever personas are offered.
* **Verified By:** `deeptutor skill list` CLI smoke command

### [FEATURE: Upstream Sync Without Regression] | Aliases: fork, merge upstream, v1.7.2, v1.7.3, v1.7.4, origin, upstream remote
> **1-Line Summary:** The fork keeps a clean `upstream` remote and merges official releases on a dedicated branch so local commits remain intact and reviewable.
* **Links:** `[FLOW: Upstream Release Intake]`, `[DECISION: Fork-and-Merge Instead of Rebase]`, `[DECISION: v1.7.4 Merge Kept Local Signing Key]`
* **User Intention (Non-Negotiable):** A future upstream release must be installable with a merge, not a re-implementation. Local behavior wins every collision until the human decides otherwise.
* **Merge Record (v1.7.2):** 3 Windows collisions and 5 compatibility repairs; both sides kept.
* **Merge Record (v1.7.3):** 309 commits, 14 collisions (3 code, 11 locale); key-level JSON merge preserved 6,712 keys.
* **Merge Record (v1.7.4):** 6 commits; upstream recovery logic adopted, local Ed25519 signing key retained.
* **Audit Remediation:** 25 defects and 7 UI issues reviewed and remediated, with explicit waivers documented; the item ledger lives in `docs/modules/fork-audit-history.md`.
* **Verified By:** `git remote -v` CLI smoke command

### [FEATURE: Local Paradee TTS Integration] | Aliases: Paradee TTS, port 8855, af_heart, local voice, Charlie 1
> **1-Line Summary:** Local Paradee TTS (`http://127.0.0.1:8855/v1`) is a first-class voice provider with a voice picker and lightweight on-demand silent auto-start.
* **Links:** `[FLOW: Local TTS Playback]`, `[FEATURE: Cross-Provider Reasoning Effort Normalisation]`
* **User Intention (Non-Negotiable):** Zero RAM is used until speech is requested; `stop.ps1` cleanly stops port `8855` alongside DeepTutor.
* **Visual / UI Behavior:** Voice settings list Paradee voices (`af_heart`, `am_puck`, `bf_isabella`, `bm_fable`); selecting one starts the local service silently when needed.
* **Verified By:** `tests/services/test_paradee_voice.py :: ParadeeTTSAdapter`

### [FEATURE: Export Presets & Anki Cards] | Aliases: export templates, saved export settings, last used preset, Anki CSV, flashcards
> **1-Line Summary:** Learners can save reusable export presets, restore the last-used preset, and export quiz or mastery questions as Anki-importable CSV.
* **Links:** `[FLOW: Export Presets and Anki Cards]`, `[SUBSYSTEM: Browser Export Pipeline]`
* **User Intention (Non-Negotiable):** Recurring study exports must not require re-selecting the same format and element toggles, and flashcards must import into Anki with stable fields.
* **Visual / UI Behavior:** The export modal exposes saved presets and a one-click Anki CSV action from quiz and mastery sessions.
* **Verified By:** `tests/unit/test_export_presets.py :: load_export_presets`; `web/tests/lib/anki-csv.spec.ts :: quizQuestionsToAnkiCards`

## 3. Planned Features & App-Merge Wishlist

### [WISHLIST: Guided Upstream Intake] | Aliases: update assistant, release diff, feature picker, merge helper
> **1-Line Summary:** A repeatable checklist that diffs a new upstream tag, classifies commits by subsystem, and flags likely collisions before merging.
* **Links:** `[FLOW: Upstream Release Intake]`, `[FEATURE: Upstream Sync Without Regression]`
* **User Intention:** Make each future DeepTutor release a predictable, reviewable operation instead of manual archaeology.

### [WISHLIST: Release Automation] | Aliases: portable exe, tagged builds, CI release
> **1-Line Summary:** Tag-triggered builds that attach portable Windows and macOS artifacts instead of storing binaries in the repository.
* **Links:** `[FEATURE: Upstream Sync Without Regression]`, `[SUBSYSTEM: Windows Runtime and CLI Apps]`
* **User Intention:** Ship the fork's desktop build without committing build outputs.

### [WISHLIST: Pentagram & RAG Manager Integration] | Aliases: rag_manager, combined obsidian, anki proxy, cliproxyapi, paradee, ecosystem-registry
> **1-Line Summary:** Connect DeepTutor to `RAG Manager` (`:27130`), live+disk `Obsidian Agent Manager` (`:27125`), server-side `AnkiConnect` (`:8765`), `CLIProxyAPI` (`:8317`), and loopback-first bindings under the Pentagram Integration Contract (Phases 1–4 implemented under `deeptutor/extensions/pentagram/`).
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`
* **Verified By (Phases 1–4):** `tests/extensions/test_pentagram_phase1.py :: test_pentagram_auth_scoped_mode`, `tests/extensions/test_pentagram_phase2.py :: test_rag_manager_pipeline_search_and_provenance`, `tests/extensions/test_pentagram_phase3.py :: test_doctor_pentagram_peer_probes_non_destructive`, `tests/extensions/test_pentagram_phase4.py :: test_anki_connect_proxy_http_roundtrip_and_offline_fallback`
* **User Intention:** Eliminate duplicate KB indexing, unsafe `0.0.0.0` defaults, hardcoded local paths, and browser-CORS blocks across DeepTutor, Obsidian, GaussBoard, Mermaid Manager, and Anki while keeping all fork code isolated under `deeptutor/extensions/`.

### [WISHLIST: FSRS & CLI Automation Parity] | Aliases: fsrs, deeptutor://, json cli, practice engine, cli-hub
> **1-Line Summary:** Align Practice scheduling with FSRS, push flashcards directly to Anki/Practice Engine with `xref_id` links, register `deeptutor://`, and standardize `--format json` across `deeptutor_cli`.
* **Links:** `[FLOW: Pentagram Integration Roadmap]`, `[FEATURE: CLI Apps Runtime]`
* **User Intention:** Make spaced repetition, desktop deep links, and headless CLI workflows consistent across every Pentagram app without losing review-event replayability.

### [WISHLIST: Deferred Audit Backlog] | Aliases: L-02, L-04, L-05, L-07, L-08, L-10, OSS-03, OSS-04, OSS-05, OSS-06
> **1-Line Summary:** Lateral features and OSS evaluations that were reviewed, deliberately deferred, and must not be silently dropped.
* **Links:** `[DECISION: Fork Audit Remediation]`, `[FEATURE: Multi-Format Export Engine]`
* **Deferred Lateral Items:** document import into a workspace (`L-02`), bulk workspace ZIP export (`L-04`), in-app transcript print parity (`L-05`), subagent trace sidecar (`L-07`), accessible export metadata (`L-08`), and an "explain this export" trust surface (`L-10`).
* **Deferred / Rejected OSS:** `reamkit` reference only (`OSS-03`), `officeParser` inverse import (`OSS-04`), MathJax as canonical TeX source (`OSS-05`), `exceljs` for export (`OSS-06`, retained only for previews), and a deliberately not-recommended set (`OSS-07`).
* **User Intention:** Keep the reviewed backlog visible so a future audit re-evaluates it instead of rediscovering it.

### [WISHLIST: LearnHarness-Diagnostic-DAG-And-Open-Notebook-Workflow] | Aliases: learnharness, measure plan teach practice, prerequisite dag, open notebook, multi-source synthesis, audio overview
> **1-Line Summary:** Incorporate LearnHarness's 4-stage diagnostic mastery loop (Measure → Plan prerequisite DAG → Teach step-by-step → Practice + deterministic compaction) and Open Notebook's `content-core`, Fabric-style Transformations + Insight Cards, per-source 3-state context toggles (`Off`/`Summary`/`Full`), and `podcast-creator` (1–4 speakers via `Paradee TTS`) directly into the DeepTutor fork.
* **Links:** `[FEATURE: Capability Suite]`, `[FEATURE: Dual Learning Workspaces]`, `[FEATURE: Local Paradee TTS Integration]`, `[FLOW: LearnHarness-OpenNotebook-Integration-Blueprint]`, `[DECISION: Direct-Reuse-From-Open-Notebook-And-LearnHarness]`
* **Verified By (Phases A, C, D):** `tests/extensions/test_transformations_phase_a.py :: test_store_seeds_defaults_and_crud_roundtrip`, `tests/extensions/test_multi_speaker_podcast_phase_c.py :: test_multi_speaker_paradee_synthesis_and_offline_fallback`, `tests/extensions/test_diagnostic_dag_phase_d.py :: test_stage_transitions_quiz_statuses_coverage_and_compaction`
* **User Intention:** Reuse proven code, packages, prompts, and UI components from both repos (license is a non-issue) so DeepTutor probes baseline understanding via a concept DAG before lecturing and provides source-centric transformations, granular context control, and multi-speaker local podcasts without adopting a separate app or database.

### [WISHLIST: YouTube-Queue-Transcript-Triage-And-Obsidian-RAG-Bridge] | Aliases: youtube triage, watch or skip, timestamped summary, web clipper handoff, obsidian nihon, rag manager sync
> **1-Line Summary:** Receive YouTube URLs or watch-queue batches over loopback HTTP from `Web Clipper Manager`, extract captions/chapters via `content-core` / `video_learning` (with `RAG Manager` Groq Whisper fallback), generate timestamped Watch-or-Skip summaries via Transformations, save canonical `xref_id` notes into Obsidian `Nihon`, and trigger `RAG Manager` (`:27130`) re-indexing.
* **Links:** `[WISHLIST: Pentagram & RAG Manager Integration]`, `[FEATURE: Capability Suite]`, `[FLOW: LearnHarness-OpenNotebook-Integration-Blueprint]`, `[DECISION: Direct-Reuse-From-Open-Notebook-And-LearnHarness]`
* **Verified By (Phase B):** `tests/extensions/test_youtube_queue_phase_b.py :: test_extractor_captioned_and_whisper_fallback`, `tests/extensions/test_youtube_queue_phase_b.py :: test_ingest_idempotency_by_video_id`
* **User Intention:** Read a timestamped summary before watching a long video, jump straight to high-signal `?t=` segments, and automatically compound every learned takeaway into Obsidian `Nihon` and `RAG Manager` inside the existing Pentagram ecosystem.

### [WISHLIST: RAG-Manager-Concept-Graph-Retrieval] | Aliases: lightrag, hipporag, raptor, learning ontology, concept graph, knowledge graph, rag_manager, graph mode, antigravity on demand
> **1-Line Summary:** Extend DeepTutor's retrieval-only `RagManagerPipeline` (`deeptutor/extensions/pentagram/rag_manager.py`) to consume `RAG Manager`'s centralized LightRAG + Learning-Ontology + HippoRAG (Personalized PageRank) + optional RAPTOR summary graph and `xref_edges` over `POST http://127.0.0.1:27130/retrieve` (adding `graph` / `associative` / `summary` modes alongside graph-enriched `hybrid`) with zero local index duplication.
* **Links:** `[WISHLIST: Pentagram & RAG Manager Integration]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`, `[DECISION: Consume-Centralized-Concept-Graph-From-RAG-Manager]`
* **User Intention:** Keep the LightRAG + Learning-Ontology + HippoRAG + RAPTOR concept graph and switchable RAM/SSD vector storage centralized inside `RAG Manager` so DeepTutor, Obsidian, Anki, and Antigravity/MCP agents all share one up-to-date conceptual map without duplicating 1,000-page book indexes inside DeepTutor.
