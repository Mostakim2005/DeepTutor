# Project Operating Instructions (`AGENTS.md`)

> Inherits universal operating rules, tool routing, security boundaries, and delivery workflow from global `AGENTS.md`. Do not duplicate those rules here.

## 1. Run & Recover
- **Python syntax & tests:** `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli` and `.venv/Scripts/python.exe -m pytest -q`
- **Fast frontend gate:** `cd web && npm run check:fast`
- **Repo hygiene & doc parity:** `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`.

## 2. Repository Identity & Stack
- **Project Name:** DeepTutor *(long-lived personal fork `v1.7.4` of `HKUDS/DeepTutor` — Apache-2.0 preserved; `origin` -> `Mostakim2005/DeepTutor`, pull-only `upstream` -> `HKUDS/DeepTutor`; never push to `upstream`)*
- **Verification Mode:** `GitHub-First (Remote Configured)`
- **Runtime / Stack:** Python 3.11–3.14 (`pyproject.toml`, local `.venv` 3.12), Typer + FastAPI + uvicorn + WebSocket; Node.js 22 LTS + Next.js 16 + React 19 + TypeScript 5 + Electron 45 (`apps/desktop/`).
- **Target OS / Output:** Windows x64 primary (`apps/desktop/` portable package).
- **Shared Libraries & Local Ports:** API `:8001`, Web `:3782`, RAG Manager `:27130`, Obsidian Agent Manager `:27125`, AnkiConnect `:8765`, CLIProxyAPI `:8317`, Ollama `:11434`, Paradee TTS `:8855`. Discover peers from `%USERPROFILE%\.local\share\ecosystem-registry.json`.

## 3. Verification & Build Commands
*(Mirrored in `.github/workflows/tests.yml`, `docs-parity.yml`, `repository-hygiene.yml`, and `ci.yml`.)*
- **Python lint & format:** `ruff check .` and `ruff format --check .`
- **Python tests:** `.venv/Scripts/python.exe -m pytest -q`
- **Frontend install & checks:** `cd web && npm ci --legacy-peer-deps`, `npm run typecheck`, `npm run test:unit`, `npm run test:node`, `npm run lint`, `npm run contracts:check`, `npm run architecture:check`, `npm run i18n:check`, `npm run check`
- **Structure & hygiene:** `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`.

## 4. Repository Layout & Fork Code Separation
- `deeptutor/`, `deeptutor_cli/` — Python backend & Typer CLI; `web/` — Next.js frontend; `apps/desktop/` — Electron shell; `packages/chat-engine/` — chat engine; `scripts/` — `configure_ai.py`, `validate-repo.py`, `report-ci-failure.py`; `docs/` — Plain Markdown suite (`PRODUCT.md`, `ARCHITECTURE.md`, `DECISIONS_AND_TRAPS.md`, `modules/`); `docs-for-dev/` — upstream-owned handbook (never add fork notes there); `downloads/` — gitignored reference clones; `preview/` — temporary HTML previews only.
- **Four-Way Code Separation:** Zone 1 (Upstream DeepTutor Core via minimal `# [FORK-HOOK: ...]` seams), Zone 2 (Fork-native `pentagram/`, `export/`, custom subagents, Paradee TTS), Zone 3 (`_upstream/open_notebook/`, `_upstream/learnharness/` tracked via `UPSTREAM_PROVENANCE.json` — keep Zone 3 pure), Zone 4 (Custom adapters/SQLite/UI glue importing Zone 4 -> Zone 3 only).

## 5. Critical Trap Warnings
*(Full rationale and code anchors live in `docs/DECISIONS_AND_TRAPS.md`.)*
- **Taking Upstream Wholesale:** Never overwrite custom export, subagent, or model-preference subsystems during upstream merges.
- **Windows npm Shims Live at Prefix Root:** Never collapse Windows Node resolution to `<prefix>/bin`; `.cmd`/`.bat` shims sit at prefix root.
- **Duplicate Interpreter Path Math:** Keep `interpreter_path()` and `bin_dir()` sharing `_env_bin_dir()`.
- **Never Treat `.env` as App Config:** Runtime settings live in `data/user/settings/`.
- **Idempotent LaTeX Normalizer & Line Anchors:** Never re-wrap already-math-blocked LaTeX; use `path :: symbolName` instead of line numbers.
- **Keep `CREATE_NO_WINDOW` Fallback & Loopback Isolation:** Preserve `getattr(subprocess, "CREATE_NO_WINDOW", ...)` and never fetch `:8765` from browser or bind `0.0.0.0`.
- **Duplicate Table Rendering & Effort Fallback:** Extract tables once in adapter; resolve subagent effort through shared fallback ladder.
- **Zone 3 `_upstream/` Purity:** Never add DeepTutor-specific glue inside `_upstream/`; keep adapters in Zone 4.
