# Project Operating Instructions (`AGENTS.md`)

> **Notice:** This project inherits user profile, confirmation gates, OS-default vs. Shared Libraries/Ecosystem Registry rules, GitHub-first CI/CD defaults, Top-Secret Local-Only rules, closed-loop `AUDITS.md`/`UIUX.md` and `Downloads\` report routing, pre-commit doc sync, and visual/doc standards from master `AGENTS.md`. Do not duplicate those rules here.

## 1. Repository Classification & Tech Stack

* **Project Name:** DeepTutor
* **Project Identity:** A long-lived personal fork (`v1.7.4`) of `HKUDS/DeepTutor`: an agent-native tutoring app where CLI, WebSocket, and SDK requests share one durable turn service. The fork adds a browser export engine, extra subagent backends, model pinning/hiding, a local TTS provider, and Windows launcher/CLI-app fixes.
* **Verification Mode:** `[GitHub-First (Remote Configured)]`
* **Runtime / Language:** Python 3.11–3.14 (`pyproject.toml`; the local `.venv` is 3.12) with Typer and FastAPI; Node.js 22 LTS with Next.js 16, React 19, and TypeScript 5.
* **Framework / Host:** FastAPI + uvicorn + WebSocket backend; Next.js App Router frontend; Electron 45 desktop shell in `apps/desktop/`.
* **Target OS / Build Output:** Windows x64 primary; portable Electron package produced from `apps/desktop/`.
* **Shared Libraries & Local Ports:** DeepTutor API `:8001`, Web `:3782`, RAG Manager `:27130`, Obsidian Agent Manager `:27125`, AnkiConnect `:8765`, CLIProxyAPI `:8317`, Ollama `:11434`, Paradee TTS `:8855`. Optional peers are discovered from `%USERPROFILE%\.local\share\ecosystem-registry.json`; do not add hardcoded user paths.

### Remotes, Branching & Licensing

* **`origin`:** `https://github.com/Mostakim2005/DeepTutor` — push here.
* **`upstream`:** `https://github.com/HKUDS/DeepTutor` — pull-only; **never** push to it.
* **Upstream sync:** merge official release tags on `sync/vX.Y.Z`, verify, and fast-forward `main` only after explicit approval. Never pull `upstream/dev` unless instructed.
* **Licensing exception:** `LICENSE` stays **Apache-2.0** because a fork cannot relicense upstream Apache-2.0 code. Preserve upstream credits in `THIRD_PARTY_NOTICES.md` and `CITATION.cff`.

## 2. Verification & Build Commands (Mirrored in CI)

* **Python syntax:** `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli` (Windows) or `python3 -m compileall -q deeptutor deeptutor_cli` (Linux/macOS)
* **Python tests:** `.venv/Scripts/python.exe -m pytest -q` (requires the `dev` extras)
* **Python lint / format:** `ruff check .` and `ruff format --check .`
* **Frontend install:** `cd web && npm ci --legacy-peer-deps`
* **Frontend type check:** `cd web && npm run typecheck`
* **Frontend unit tests:** `cd web && npm run test:unit`
* **Frontend node tests:** `cd web && npm run test:node`
* **Frontend lint:** `cd web && npm run lint`
* **Contracts / architecture / i18n:** `cd web && npm run contracts:check`, `npm run architecture:check`, `npm run i18n:check`
* **Fast frontend gate:** `cd web && npm run check:fast`
* **Full frontend gate:** `cd web && npm run check` (adds build + route budgets; used by `.github/workflows/tests.yml`)
* **Repository hygiene:** `python scripts/check_workspace_hygiene.py` (CI) and `python scripts/check_repo_hygiene.py`
* **Documentation parity:** `python scripts/check_docs_parity.py` (Stage 9 mirror; runs in `.github/workflows/docs-parity.yml`)

## 3. Repository Directory Structure & Conventions

* `.github/workflows/` — Upstream CI (`tests.yml`, `modules.yml`, `repository-hygiene.yml`, release workflows) plus the fork-added `docs-parity.yml`.
* `deeptutor/` — Python backend: turn engine, capabilities, runtime launcher, subagent backends, knowledge/RAG, voice adapters, and CLI-app manager.
* `deeptutor_cli/` — Typer CLI entry points.
* `web/` — Next.js 16 / React 19 frontend, locales (`web/locales/`), browser export engine (`web/lib/export/`, `web/features/export/`), and Vitest/Playwright suites (`web/tests/`).
* `apps/desktop/` — Electron shell, packaged runtime verification, and desktop release tests.
* `packages/chat-engine/` — Experimental TypeScript chat engine with its own boundary checks.
* `scripts/` — Configuration wizard (`configure_ai.py`), hygiene checks, and the documentation parity checker.
* `docs/` — Search-first Markdown suite: `PRODUCT.md`, `ARCHITECTURE.md`, `DECISIONS_AND_TRAPS.md`, and deep dives under `docs/modules/`.
* `docs-for-dev/` — **Upstream-owned** developer handbook. Do not add fork notes here; upstream merges own this tree.
* `preview/` — On-demand temporary HTML visual previews only (create when requested; never permanent documentation).
* `downloads/` — Gitignored local reference clones (`downloads/learnharness/`, `downloads/open-notebook/`) used for diffing and pulling updates into Zone 3.

### Four-Way Code Separation (Upstream Pull Safety)

* **Zone 1 (Upstream DeepTutor Core):** Original `HKUDS/DeepTutor` files; touch only via minimal `# [FORK-HOOK: <feature>]` seams.
* **Zone 2 (DeepTutor Fork Customizations):** Fork-native features (`deeptutor/extensions/pentagram/`, `web/lib/export/`, `web/features/export/`, custom subagents, model preferences, Paradee TTS).
* **Zone 3 (Direct-Reuse Upstream Cores):** Strictly separated verbatim/minimal-port code from external repos — `deeptutor/extensions/_upstream/open_notebook/` + `web/features/_upstream/open-notebook/` (Zone 3a) and `deeptutor/extensions/_upstream/learnharness/` + `web/features/_upstream/learnharness/` (Zone 3b), each tracked by `UPSTREAM_PROVENANCE.json`.
* **Zone 4 (Custom Glue on Top of Zone 3):** DeepTutor adapters, SQLite stores, Pentagram/Obsidian/RAG/FSRS/Paradee bridges, and UI wrappers (`deeptutor/extensions/transformations/`, `youtube_queue/`, `diagnostic_dag/`; `web/features/notebook-sources/`, `diagnostic-dag/`). Imports flow **Zone 4 → Zone 3** only.

## 4. Critical Trap Pointers (1-Line Warnings Only)

* **`[TRAP: Taking Upstream Wholesale in Custom Subsystems]`:** Never accept upstream wholesale in export, subagent, or model-preference code — see `docs/DECISIONS_AND_TRAPS.md`.
* **`[TRAP: Windows npm Shims Live at the Prefix Root]`:** Never collapse Windows Node resolution to `<prefix>/bin` — `.cmd`/`.bat` shims live at the prefix root.
* **`[TRAP: Duplicate Interpreter Path Math]`:** Never inline venv interpreter math; `interpreter_path()` and `bin_dir()` share `_env_bin_dir()`.
* **`[TRAP: Treating .env as Application Configuration]`:** Never add `.env` loading; runtime settings live in `data/user/settings/`.
* **`[TRAP: Re-Wrapping Already-Normalized LaTeX]`:** Never wrap an environment already inside a math block; the normalizer must stay idempotent.
* **`[TRAP: Assuming CREATE_NO_WINDOW Exists]`:** Keep the `getattr(subprocess, "CREATE_NO_WINDOW", ...)` fallback in the launcher.
* **`[TRAP: Line Numbers as Documentation Anchors]`:** Never cite line numbers; use `path/to/file.ext :: symbolName`.
* **`[TRAP: Browser Direct Calls to AnkiConnect or 0.0.0.0 Binds]`:** Never fetch `:8765` from the browser, default new listeners to `0.0.0.0`, or hardcode personal paths.
* **`[TRAP: Duplicate Table Rendering in Export Builders]`:** Never re-parse table markdown inside a builder; the adapter extracts tables once.
* **`[TRAP: Passing Unsupported Reasoning Effort to a Subagent]`:** Always resolve effort through the shared fallback ladder before invoking a CLI harness.
* **Zone 3 `_upstream/` Purity:** Never edit Zone 3 (`_upstream/open_notebook/` or `_upstream/learnharness/`) with DeepTutor-specific glue; put all adapters and bridges in Zone 4 so external upstreams remain cleanly pullable.
