# LearnHarness & Open Notebook Integration Blueprint (`learnharness-open-notebook-blueprint.md`)

> **1-Line Summary:** Phased implementation blueprint for directly reusing core modules, packages, prompts, and UI components from `amosblomqvist/learnharness` and `lfnovo/open-notebook` inside `DeepTutor` under `deeptutor/extensions/` and `web/features/`. *(Status: Planning / Documentation Only — not yet implemented.)*

### [FLOW: LearnHarness-OpenNotebook-Integration-Blueprint] | Aliases: learnharness, open notebook, content-core, podcast-creator, transformations, measure plan teach practice, prerequisite dag, context toggle, youtube queue
> **1-Line Summary:** Combines LearnHarness's diagnostic Measure → Plan DAG → Single-Step Teach → Practice loop with Open Notebook's `content-core`, `podcast-creator`, Transformations, 3-state source context toggles, and `Web Clipper Manager` YouTube queue ingestion inside fork-isolated `DeepTutor` extensions.
* **Links:** `[WISHLIST: LearnHarness-Diagnostic-DAG-And-Open-Notebook-Workflow]`, `[WISHLIST: YouTube-Queue-Transcript-Triage-And-Obsidian-RAG-Bridge]`, `[DECISION: Direct-Reuse-From-Open-Notebook-And-LearnHarness]`, `[DECISION: Fork-Isolated Extensions With Minimal Hook Seams]`, `[SUBSYSTEM: Pentagram and RAG Manager Bridge]`
* **Plain-English Walkthrough:** External YouTube queues (from `Web Clipper Manager`), web links, PDFs, and notes enter a unified source list via `content-core` (with `RAG Manager` Groq Whisper fallback for uncaptioned videos). Reusable **Transformations** (including *Watch-or-Skip YouTube Triage*) run automatically or in batch to attach persistent **Insight Cards** and write canonical `xref_id` notes into Obsidian `Nihon` + `RAG Manager` (`:27130`). Inside chat/notebooks, each source has a 3-state context toggle (`Off` / `Summary` / `Full`), `podcast-creator` generates 1–4 speaker podcasts via `Paradee TTS` (`:8855`), and `mastery` gains LearnHarness's **Measure → Plan DAG → Single-Step Teach → Practice** diagnostic mode.

```mermaid
flowchart TB
    classDef entryNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef extNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef peerNode fill:#6d28d9,stroke:#4c1d95,color:#ffffff
    classDef outNode fill:#15803d,stroke:#14532d,color:#ffffff

    WCM(["Web Clipper Manager<br/>Multi-Account YouTube Queue"]):::entryNode -->|"loopback URL handoff"| YQ["deeptutor/extensions/youtube_queue<br/>content-core + video_learning"]:::extNode
    DOCS(["PDFs, Web Links, Vault Notes"]):::entryNode --> YQ
    YQ -->|"source text + timestamps"| TR["deeptutor/extensions/transformations<br/>Watch-or-Skip Triage + Insight Cards"]:::extNode
    TR -->|"xref_id note"| OBS["Obsidian Nihon (:27125)"]:::outNode
    TR -->|"POST /v1/ingest/event"| RAG["RAG Manager (:27130)<br/>FTS5 + embeddinggemma-2:440m"]:::peerNode
    TR -->|"Off / Summary / Full toggle"| CTX["Notebook Context Selector<br/>(web/features/notebook-sources)"]:::extNode
    CTX -->|"grounded context"| DAG["deeptutor/extensions/diagnostic_dag<br/>Measure -> Plan DAG -> Teach -> Practice"]:::extNode
    CTX -->|"1-4 speaker scripts"| POD["podcast-creator -> Paradee TTS (:8855)"]:::outNode

    subgraph Legend["Legend (Color Guide)"]
        L1(["Blue = Incoming Sources & Browser Queue"]):::entryNode
        L2[Teal = Fork-Isolated DeepTutor Extensions]:::extNode
        L3[Purple = Central Pentagram RAG Hub]:::peerNode
        L4[Green = Durable Vault & Audio Outputs]:::outNode
    end
```

---

## 1. Upstream Code & Packages to Reuse Directly

*(Owner direction: licensing is a non-issue for this personal fork; reuse packages, modules, prompts, and UI components freely while keeping all fork additions isolated under `deeptutor/extensions/` and `web/features/`.)*

| Upstream Repo | Reusable Module / Package | Target Location in `DeepTutor` | What to Keep vs. Skip |
| :--- | :--- | :--- | :--- |
| **`lfnovo/open-notebook`** | **`content-core`** (PyPI Python package) | `deeptutor/extensions/youtube_queue/` & source ingestion | **Keep:** Async multi-modal extraction (YouTube, URLs, PDFs, Office, audio) + SSRF guards. **Skip:** Any standalone DB adapter. |
| **`lfnovo/open-notebook`** | **`podcast-creator`** (PyPI Python package) | `deeptutor/extensions/transformations/` or `audio_overview` hook | **Keep:** 1–4 speaker profiles, customizable dialogue styles, LangGraph script orchestration; route TTS to **`Paradee TTS` (`:8855`)**. |
| **`lfnovo/open-notebook`** | **Transformations engine, built-in prompts & Playground** | `deeptutor/extensions/transformations/` + `web/features/notebook-sources/` | **Keep:** Transformation runner, Insight Cards per source, Playground UI, built-in prompts (*Dense Summary*, *Key Insights*, *Paper Analysis*, *Reflection Questions*) + new *Watch-or-Skip YouTube Triage* pattern. **Skip:** SurrealDB (use SQLite + `RAG Manager :27130`). |
| **`lfnovo/open-notebook`** | **3-state per-source context toggle (`Off` / `Summary` / `Full`)** | `web/features/notebook-sources/` + turn context builder hook | **Keep:** Per-source toggle state and token-budget injection logic so chat can mix summaries and verbatim sources cleanly. |
| **`amosblomqvist/learnharness`** | **4-stage pedagogical prompts (`src/agent/prompts/`)** | `deeptutor/extensions/diagnostic_dag/prompts/` | **Keep:** Measure (baseline probing), Plan (editable curriculum path), Single-Step Teach (active prediction/explain-back gate), and Practice prompts. |
| **`amosblomqvist/learnharness`** | **Concept DAG, coverage & compaction (`src/core/graph.ts`, `coverage.ts`, `compaction.ts`)** | Port/adapt into `deeptutor/extensions/diagnostic_dag/` (Python) + `web/features/diagnostic-dag/` (React/Next.js) | **Keep:** Prerequisite edge tracking (`unmeasured` / `gap` / `in_progress` / `verified`), interactive DAG view projection, and deterministic context compaction. **Skip:** Electron shell and duplicate provider/settings layer. |

---

## 2. Planned Phased Rollout (For Future Implementation)

### Phase A — Open Notebook Core (`content-core`, Transformations & 3-State Context)
1. Install `content-core` and create `deeptutor/extensions/transformations/` with a SQLite-backed store for **Transformations** and per-source **Insight Cards** (including a built-in **Watch-or-Skip YouTube Triage** transformation emitting clickable `?t=<seconds>` links).
2. Add a minimal `# [FORK-HOOK: notebook_sources]` seam in `DeepTutor`'s context builder to honor per-source `Off` / `Summary Only` / `Full Content` toggles from `web/features/notebook-sources/`.
3. Wire `export_to_obsidian_and_rag()` using the existing live-first `Obsidian Agent Manager` (`:27125`) + disk fallback and `POST http://127.0.0.1:27130/v1/ingest/event` so every distilled source compounds into `Nihon` and `RAG Manager`.

### Phase B — Browser Queue Receiver (`Web Clipper Manager` → `DeepTutor`)
1. Expose loopback-only Bearer-authenticated endpoints under `deeptutor/extensions/youtube_queue/` (`POST /api/pentagram/youtube/ingest`, `POST /api/pentagram/youtube/queue`) matching `ECOSYSTEM_INTEGRATION_CONTRACT.md` §3.
2. Accept single YouTube URLs or multi-account watch-queue batches from `Web Clipper Manager`, extract captions + chapters via `content-core` / `video_learning` (with `RAG Manager` Groq Whisper fallback when captions are absent), run the default triage transformation, and return status + Obsidian deep link (`obsidian://open?vault=Nihon&file=...`).

### Phase C — Multi-Speaker Podcasts (`podcast-creator` + `Paradee TTS`)
1. Install `podcast-creator` and wire a `ParadeeTTS` adapter (`127.0.0.1:8855/v1`) mapping 1–4 configurable speaker profiles to local Paradee voices (`af_heart`, `am_puck`, `bf_isabella`, `bm_fable`).
2. Surface speaker-profile presets inside `web/features/notebook-sources/` alongside the existing `audio_overview` capability.

### Phase D — LearnHarness Diagnostic DAG Mode (`Measure → Plan → Teach → Practice`)
1. Port LearnHarness's concept/proposition graph (`graph.ts`, `coverage.ts`) and deterministic context compaction (`compaction.ts`) into `deeptutor/extensions/diagnostic_dag/`, persisted as inspectable local JSON per workspace.
2. Add a `# [FORK-HOOK: diagnostic_dag]` mode into `deeptutor/capabilities/mastery/` enforcing:
   * **Measure:** Probe prerequisite boundaries and confidence before lecturing.
   * **Plan:** Present an editable step-by-step DAG curriculum derived from detected gaps.
   * **Teach:** Gate progression behind single-step active check-ins (prediction or explain-back).
   * **Practice:** Generate targeted retrieval exercises wired to `DeepTutor`'s existing FSRS scheduler and AnkiConnect proxy (`:8765`).
3. Reuse/adapt LearnHarness's interactive React/Next.js DAG visualizer under `web/features/diagnostic-dag/` with optional export to `Mermaid Manager` (`.mmd`) and Obsidian `Nihon`.
