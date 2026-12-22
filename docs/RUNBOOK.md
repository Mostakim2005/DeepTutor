# Operations Runbook & CLI Guide (`RUNBOOK.md`)
Milestone operations guide for `DeepTutor` (`v1.7.7+` personal fork) covering desktop/server startup, `deeptutor_cli` usage, targeted test verification, and Pentagram recovery. *(Pending extension plans live in [implementation-plan.md](modules/implementation-plan.md) and [unified-learning-harness-plan.md](modules/unified-learning-harness-plan.md).)*

## 1. Quickstart Commands
* **Start:** `.\start.bat`
* **Stop:** `.\stop.bat`
* **Health Check (Human):** `.\doctor.bat`
* **Health Check (JSON):** `.\doctor.bat --json`
* **Smoke Test:** `.\doctor.bat --smoke`
* **Save Diagnostic Report:** `.\doctor.bat --report`
* **Configure Providers / Harnesses:** `.\configure-ai.bat`
* **Safe Reset:** Run `.\stop.bat`, ensure ports `8001` and `3782` are free, then re-run `.\start.bat`.

## 2. CLI Navigation Guide

| Command | Purpose | Key Flags | Example |
| :--- | :--- | :--- | :--- |
| `deeptutor start` | Start FastAPI (`:8001`) + Next.js (`:3782`) | `--home` | `.venv/Scripts/python.exe -m deeptutor_cli.main start` |
| `deeptutor stop` | Stop running DeepTutor server processes | `--home` | `.venv/Scripts/python.exe -m deeptutor_cli.main stop` |
| `deeptutor doctor` | Check runtime, providers, and Pentagram peers | `--format json` | `.venv/Scripts/python.exe -m deeptutor_cli.main doctor --format json` |
| `deeptutor workspace show` | Show active learning workspace | — | `.venv/Scripts/python.exe -m deeptutor_cli.main workspace show` |
| `deeptutor plugin list` | List loaded capabilities and tools | — | `.venv/Scripts/python.exe -m deeptutor_cli.main plugin list` |
| `deeptutor config providers` | List configured LLM / gateway providers | — | `.venv/Scripts/python.exe -m deeptutor_cli.main config providers` |
| `deeptutor skill list` | List active workspace skills | — | `.venv/Scripts/python.exe -m deeptutor_cli.main skill list` |
| `deeptutor pentagram ingest-snapshot` | Ingest a Gemini Notebook / Antigravity Markdown or JSON snapshot | `--path-id`, `--format json` | `.venv/Scripts/python.exe -m deeptutor_cli.main pentagram ingest-snapshot snapshot.md --json` |
| `deeptutor pentagram sync-lapses` | Flush `:8766` bridge queue and pull lapsed/leech Anki cards into `LearningProgress` | `--path-id`, `--min-lapses`, `--format json` | `.venv/Scripts/python.exe -m deeptutor_cli.main pentagram sync-lapses --json` |

## 3. Targeted Test & Smoke Matrix

| Feature / Area | Targeted Unit or Integration Test | 1-Line Smoke Check |
| :--- | :--- | :--- |
| Durable turn service & runtime | `.venv/Scripts/python.exe -m pytest tests/app/test_turn_application_service.py -q` | `.venv/Scripts/python.exe -m compileall -q deeptutor deeptutor_cli` |
| Pentagram & RAG Manager extensions | `.venv/Scripts/python.exe -m pytest tests/extensions/ -q` | `.\doctor.bat --smoke` |
| Subagent catalog & reasoning effort | `.venv/Scripts/python.exe -m pytest tests/unit/test_custom_catalog.py tests/services/llm/test_reasoning_params.py -q` | `python scripts/validate-repo.py` |
| Frontend export, LaTeX & checks | `cd web && npm run check:fast` | `cd web && npm run typecheck` |
| Repo & workspace hygiene | `python scripts/validate-repo.py` | `python scripts/check_workspace_hygiene.py` |

## 4. Diagnostics, Extension Endpoints & State Locations
* **Diagnostic Report:** `.\doctor.bat --report` writes `%USERPROFILE%\Downloads\DeepTutor - Diagnostic Report.md`.
* **User Settings & Data:** `data/user/settings/` (`model_preferences.json`, `custom_harnesses.json`, `custom_model_catalogs.json`, `learning_enforcement.json`, `transformations.db`); workspace-scoped `pentagram_snapshots.sqlite3` lives under the active workspace directory.
* **Pentagram, Phase A–D & Unified Harness Loopback Endpoints (`http://127.0.0.1:8001`):**
  * Transformations & Insight Cards: `/api/pentagram/transformations/*`
  * YouTube Queue Receiver: `/api/pentagram/youtube/ingest`, `/api/pentagram/youtube/queue`
  * Diagnostic DAG (canonical `LearningProgress` projection + legacy read fallback): `/api/pentagram/diagnostic-dag/*`
  * Wave 2 Study Snapshots: `POST /api/pentagram/snapshots/ingest`, `GET /api/pentagram/snapshots`
  * Learning Enforcement Levels (0–3 + overrides): `GET`/`PUT /api/settings/learning-enforcement`
  * Cross-Capability Learner Model: `GET /api/pentagram/learner-model/snapshot`, `POST /api/pentagram/learner-model/evidence`, `POST /api/pentagram/learner-model/propositions`
  * Active Reading & Promotion Gate: `/api/pentagram/active-reading/{highlights,cloze-cards,image-occlusion,cluster-pack/export,cluster-pack/import,promote-staging-note,deep-links}`
  * Today's Study Queue: `GET /api/pentagram/study-queue`
  * Server-Side AnkiConnect / Bridge Proxy: `/api/anki/status`, `/api/anki/bridge-status`, `/api/anki/push`, `/api/anki/practice-bank`, `/api/anki/sync-lapses`
  * Desktop Deep Links: `deeptutor://quiz/<id>`, `deeptutor://kb/<name>`, `deeptutor://session/<id>`
* **Never Use `.env` for Runtime Config:** Application configuration belongs in `data/user/settings/`.

## 5. Common Failures & Exact Fixes

| Symptom / Error | Likely Cause | Exact Fix |
| :--- | :--- | :--- |
| Ports `8001`/`3782` stuck or orphan worker | Previous session crashed | Run `.\stop.bat`, then re-run `.\start.bat` |
| Pentagram peer warning in `doctor` | Optional peer (`:27130`, `:27125`, `:8765`, `:8855`) closed | Start needed peer via `server-manager start <id>` or `ensure-obsidian` |
| AnkiConnect push fails from UI | Browser attempted direct `:8765` fetch instead of `/api/anki/*` | Route all Anki calls through FastAPI `deeptutor/extensions/pentagram/anki_proxy.py` |
| Subagent `Unknown effort` or HTTP 400 | Raw UI effort passed without normalization | Ensure caller resolves via `resolve_effort_with_fallback` |
