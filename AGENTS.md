# Project Operating Instructions (`AGENTS.md`)

> Inherits universal operating rules, tool routing, security boundaries, and delivery workflow from global `AGENTS.md`. Do not duplicate those rules here.

## 1. Run & Recover
- **Start / Stop:** `.\start.bat` | `.\stop.bat`
- **Health & Diagnostics:** `.\doctor.bat` (or `.\doctor.bat --json`, `.\doctor.bat --smoke`)
- **Full Runbook & CLI Guide:** `docs/RUNBOOK.md`
- **Python syntax & tests:** `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli` and `.venv/Scripts/python.exe -m pytest -q`
- **Fast frontend gate:** `cd web && npm run check:fast`
- **Repo hygiene & doc parity:** `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`.
- **Doc Impact Check:** `python "%USERPROFILE%\.agent-framework\skills\repo-sync\scripts\doc_graph.py" impact --git-diff .`

## 2. Repository Identity & Stack
- **Project Name:** DeepTutor *(long-lived personal fork `v1.7.7` of `HKUDS/DeepTutor` — Apache-2.0 preserved; `origin` -> `Mostakim2005/DeepTutor`, pull-only `upstream` -> `HKUDS/DeepTutor`; never push to `upstream`)*
- **Verification Mode:** `GitHub-First (Remote Configured)`
- **Runtime / Stack:** Python 3.11–3.14 (`pyproject.toml`, local `.venv` 3.12), Typer + FastAPI + uvicorn + WebSocket; Node.js 22 LTS + Next.js 16 + React 19 + TypeScript 5 + Electron 45 (`apps/desktop/`).
- **Target OS / Output:** Windows x64 primary (`apps/desktop/` portable package).
- **Shared Libraries & Local Ports:** API `:8001`, Web `:3782`, RAG Manager `:27130`, Obsidian Agent Manager `:27125`, AnkiConnect `:8765`, CLIProxyAPI `:8317`, Ollama `:11434`, Paradee TTS `:8855`. Discover peers from `%USERPROFILE%\.local\share\ecosystem-registry.json`.
- **Integrates With:** `RAG Manager` (`:27130`), `Obsidian Agent Manager` (`:27125`), `AnkiConnect` (`:8765`), `Anki Pentagram Bridge` (`:8766`), `GaussBoard`, `Mermaid Manager`, `Paradee TTS` (`:8855`), `@contract :: pentagram-interop` (`@pc-manager/contracts/pentagram-interop.md`, `@pc-manager/initiatives/pentagram-rag-completion.md`)

## 3. Verification & Build Commands
*(Mirrored in `.github/workflows/tests.yml`, `docs-parity.yml`, `repository-hygiene.yml`, and `ci.yml`.)*
- **Python lint & format:** `ruff check .` and `ruff format --check .`
- **Python tests:** `.venv/Scripts/python.exe -m pytest -q`
- **Frontend install & checks:** `cd web && npm ci --legacy-peer-deps`, `npm run typecheck`, `npm run test:unit`, `npm run test:node`, `npm run lint`, `npm run contracts:check`, `npm run architecture:check`, `npm run i18n:check`, `npm run check`
- **Structure & hygiene:** `python scripts/validate-repo.py` and `python scripts/check_workspace_hygiene.py`.

## 4. Repository Layout & Fork Code Separation
- `deeptutor/`, `deeptutor_cli/` — Python backend & Typer CLI; `web/` — Next.js frontend; `apps/desktop/` — Electron shell; `packages/chat-engine/` — chat engine; `scripts/` — `doctor.py`, `configure_ai.py`, `validate-repo.py`, `report-ci-failure.py`; `docs/` — Plain Markdown suite (`PRODUCT.md`, `ARCHITECTURE.md`, `DECISIONS_AND_TRAPS.md`, `RUNBOOK.md`, `modules/implementation-plan.md`, `modules/unified-learning-harness-plan.md`, `modules/export-engine.md`, `modules/runtime-internals.md`, `modules/fork-audit-history.md`, `modules/upstream-merge-history.md`); `docs-for-dev/` — upstream-owned handbook (never add fork notes there); `downloads/` — gitignored reference clones; `preview/` — temporary HTML previews only.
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

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **DeepTutor** (87377 symbols, 211968 relationships, 1237 execution flows).

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only` from the project root — it auto-selects an available runner. No `.gitnexus/run.cjs` yet? Bootstrap with `npx`, `bunx`, or `pnpm dlx` — e.g. `bunx gitnexus@latest analyze` (npm 11 npx crash; #1939).

## Always Do

- **MUST run impact before editing.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers, processes, and risk. Never substitute grep for graph analysis.
- **MUST analyze graph changes before committing.** Use `detect_changes({scope: "all"})` (MCP) or `node .gitnexus/run.cjs detect-changes --scope all --repo .` (CLI fallback). `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review: `detect_changes({scope: "compare", base_ref: "main"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "main" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

## Never Do

- NEVER edit a function, class, or method before MCP/CLI impact analysis.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` which understands the call graph.
- NEVER commit before MCP/CLI graph change analysis.

## Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/DeepTutor/context` | Codebase overview, check index freshness |
| `gitnexus://repo/DeepTutor/clusters` | All functional areas |
| `gitnexus://repo/DeepTutor/processes` | All execution flows |
| `gitnexus://repo/DeepTutor/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
