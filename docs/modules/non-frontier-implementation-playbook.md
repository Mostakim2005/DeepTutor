# Non-Frontier LLM Implementation Playbook (`non-frontier-implementation-playbook.md`)

> **1-Line Summary:** Step-by-step, copy-paste-safe implementation guide for completing the mechanical CRUD, router, and UI work for Phases A–D on top of the Zone 3 cores and Zone 1 `# [FORK-HOOK]` seams. *(Status: Phases A–D implemented and verified under Zone 4 + Zone 3a/3b.)*

## 0. Hard Guardrails (Read Before Editing Any File)

1. **DO NOT EDIT Zone 3 (`deeptutor/extensions/_upstream/`).** All hard algorithms (`plan.py`, `coverage.py`, `compaction.py`, `source_context.py`) and verbatim Jinja templates are already implemented and locked by unit tests. Only **import** from them.
2. **DO NOT add `langgraph`, `langchain-*`, `esperanto`, or `surrealdb` to `pyproject.toml`.** Use DeepTutor's existing `aiosqlite`, `jinja2`, `fastapi`, `httpx`, and LLM provider stack.
3. **DO NOT import `deeptutor.api` inside `deeptutor.core`, `deeptutor.runtime`, or `deeptutor.capabilities`** (`.importlinter` forbids it).
4. **DO NOT import `web/components/*` inside `web/features/<name>/(model|store|transport)/`** (`web/.dependency-cruiser.cjs` forbids it).
5. **NEVER fetch AnkiConnect (`:8765`) directly from the browser** or default new listeners to `0.0.0.0`.
6. **All new code goes in Zone 4:** `deeptutor/extensions/transformations/`, `deeptutor/extensions/youtube_queue/`, `deeptutor/extensions/diagnostic_dag/`, `web/features/notebook-sources/`, and `web/features/diagnostic-dag/`.

---

## 1. Phase A — Transformations, Insight Cards & 3-State Context UI

### Backend (`deeptutor/extensions/transformations/`)
1. **Create `store.py`** using `aiosqlite` against `data/user/transformations.db` with two tables:
   ```sql
   CREATE TABLE IF NOT EXISTS transformations (
       id TEXT PRIMARY KEY,
       name TEXT UNIQUE NOT NULL,
       title TEXT NOT NULL,
       description TEXT NOT NULL DEFAULT '',
       prompt TEXT NOT NULL,
       apply_default INTEGER NOT NULL DEFAULT 0,
       created_at TEXT NOT NULL,
       updated_at TEXT NOT NULL
   );
   CREATE TABLE IF NOT EXISTS source_insights (
       id TEXT PRIMARY KEY,
       source_id TEXT NOT NULL,
       transformation_id TEXT NOT NULL,
       title TEXT NOT NULL,
       content TEXT NOT NULL,
       url TEXT NOT NULL DEFAULT '',
       created_at TEXT NOT NULL
   );
   ```
2. **Seed built-in transformations** on first init: `dense_summary`, `key_insights`, `paper_analysis`, `reflection_questions`, and `youtube_watch_or_skip` (prompt instructing the LLM to output a Watch-or-Skip verdict plus clickable `?t=<seconds>` timestamp bullets).
3. **Create `runner.py`:**
   - Render `deeptutor/extensions/_upstream/open_notebook/prompts/transformation/execute.jinja` using `jinja2`.
   - Call DeepTutor's configured LLM client, save the result to `source_insights`, and return the insight record.
4. **Create `context_bridge.py`:**
   - Convert `UnifiedContext.notebook_source_context` entries into `SourceContextItem` objects and call `deeptutor/extensions/_upstream/open_notebook/source_context.py :: assemble_source_context`.
   - Inject `result.rendered_text` into the turn prompt via a minimal `# [FORK-HOOK: notebook_sources]` call in `deeptutor/runtime/orchestrator.py :: ChatOrchestrator`.
5. **Create `export_bridge.py`:**
   - Write canonical `xref_id` Markdown notes to Obsidian `Nihon` (`:27125` live-first + disk fallback via `deeptutor/extensions/pentagram/obsidian_live.py :: try_live_search` pattern) and POST to `http://127.0.0.1:27130/v1/ingest/event`.
6. **Create `router.py`:** FastAPI `APIRouter(prefix="/api/pentagram/transformations")` exposing `GET/POST/PUT/DELETE /`, `POST /execute`, `GET /insights/{source_id}`, and `POST /insights/{insight_id}/export-obsidian`. Mount via `# [FORK-HOOK: transformations]` in `deeptutor/api/`.

### Frontend (`web/features/notebook-sources/`)
1. Adapt `downloads/open-notebook/frontend/src/components/common/ContextToggle.tsx` into `web/features/_upstream/open-notebook/ContextToggle.tsx` (Zone 3a, with `UPSTREAM_PROVENANCE.json`).
2. Build `web/features/notebook-sources/` (Zone 4) wrapping `ContextToggle` (`off` / `summary` / `full`), displaying Insight Cards, and sending `notebook_source_context` on chat turns.

### Phase A Verification
```powershell
.venv\Scripts\python.exe -m pytest -q tests/extensions/test_transformations_phase_a.py
ruff check deeptutor/extensions/transformations
cd web && npm run check:fast
```

---

## 2. Phase B — YouTube Queue Receiver (`Web Clipper Manager` → `DeepTutor`)

### Backend (`deeptutor/extensions/youtube_queue/`)
1. Install optional dependency `content-core>=2.3.0,<3` in `.venv`.
2. **Create `extractor.py`:**
   - Extract YouTube captions/chapters via `content-core` (async) with fallback to DeepTutor's existing `video_learning` extractor or `RAG Manager` Groq Whisper when captions are unavailable.
3. **Create `router.py`:**
   - Expose loopback-only Bearer-authenticated endpoints protected by `deeptutor/extensions/pentagram/auth.py :: install_pentagram_auth`:
     - `POST /api/pentagram/youtube/ingest` (single URL + optional `transformation_name="youtube_watch_or_skip"`)
     - `POST /api/pentagram/youtube/queue` (batch list of URLs, idempotent by video ID)
   - For each video: extract transcript → run Phase A `runner.py` → export to Obsidian `Nihon` + `RAG Manager` → return `{status, video_id, insight_id, obsidian_uri}`.

### Phase B Verification
```powershell
.venv\Scripts\python.exe -m pytest -q tests/extensions/test_youtube_queue_phase_b.py
ruff check deeptutor/extensions/youtube_queue
```

---

## 3. Phase C — Multi-Speaker Podcasts (1–4 Speakers via `Paradee TTS`)

### Backend (`deeptutor/extensions/transformations/podcast_profiles.py`)
1. The Zone 1 hook is **already built and tested** in `deeptutor/capabilities/audio_overview/pipeline.py :: AudioOverviewScript` (`speakers: list[str]`, 1–4 speakers).
2. Define 1–4 speaker profile presets mapping speaker names to `Paradee TTS` (`127.0.0.1:8855/v1`) voices: `af_heart`, `am_puck`, `bf_isabella`, `bm_fable`.
3. Render `deeptutor/extensions/_upstream/open_notebook/prompts/podcast/outline.jinja` and `transcript.jinja` via `jinja2`, validate the generated JSON with `AudioOverviewScript(title=..., speakers=..., segments=...)`, and synthesize each segment through `deeptutor/services/voice/adapters/paradee.py :: ParadeeTTSAdapter`.

### Frontend (`web/features/notebook-sources/`)
1. Add a speaker-profile selector (1–4 speakers + Paradee voice dropdown) to the audio overview / notebook-sources panel.

### Phase C Verification
```powershell
.venv\Scripts\python.exe -m pytest -q tests/extensions/test_multi_speaker_podcast_phase_c.py tests/capabilities/test_audio_overview.py
```

---

## 4. Phase D — LearnHarness Diagnostic DAG Mode (`Measure → Plan → Teach → Practice`)

### Backend (`deeptutor/extensions/diagnostic_dag/`)
1. **All hard algorithms are already built and tested in Zone 3b:**
   - `deeptutor/extensions/_upstream/learnharness/plan.py :: parse_mermaid_plan`, `validate_plan_tree`, `topological_order`, `derive_plan_statuses`, `derived_node_status`
   - `deeptutor/extensions/_upstream/learnharness/coverage.py :: coverage_of`, `batch_runs`
   - `deeptutor/extensions/_upstream/learnharness/compaction.py :: estimate_context_tokens`, `effective_compaction_threshold`, `select_compaction_cut`
2. **Create `store.py`:** Save/load per-workspace `PlanTree` JSON + coverage entries under `data/user/workspaces/<workspace_id>/diagnostic_dag.json`.
3. **Create `mode.py`:** Wire a `# [FORK-HOOK: diagnostic_dag]` mode into `deeptutor/capabilities/mastery/loop.py :: MasteryLoopCapability`:
   - Load stage prompts from `downloads/learnharness/src/agent/prompts/` (copying needed `.md` prompt files verbatim into `deeptutor/extensions/_upstream/learnharness/prompts/` and updating `UPSTREAM_PROVENANCE.json`).
   - Enforce **Measure → Plan (Mermaid `graph TD` validated by `parse_mermaid_plan`) → Single-Step Teach → Practice**.
   - On **Practice**, schedule reviews with `deeptutor/extensions/pentagram/fsrs_scheduler.py :: schedule_fsrs` and offer Anki export via `deeptutor/extensions/pentagram/anki_proxy.py :: mount_pentagram_anki_routes`.

### Frontend (`web/features/diagnostic-dag/`)
1. Copy/adapt LearnHarness's pure SVG DAG panel (`plan-core.ts` + `PlanDagCanvas.tsx`) into `web/features/_upstream/learnharness/` (Zone 3b) and wrap it in `web/features/diagnostic-dag/` (Zone 4) with status badges (`current` / `visited` / `upcoming`) and optional `.mmd` / Obsidian export.

### Phase D Verification
```powershell
.venv\Scripts\python.exe -m pytest -q tests/extensions/test_diagnostic_dag_phase_d.py tests/extensions/test_upstream_learnharness_core.py
cd web && npm run check:fast
.venv\Scripts\python.exe scripts\check_docs_parity.py
```
