# Export Engine Deep Dive (`export-engine.md`)

> **1-Line Summary:** How the browser export adapter normalizes a conversation once, how each of the seven format builders consumes it, and how deterministic snapshots, presets, and Anki cards stay safe across upstream merges.

### [SUBSYSTEM: Export Adapter and Builder Ownership] | Aliases: adapter, table extraction, builder, shared budgets, pdf routes
> **1-Line Summary:** The adapter owns normalization and table extraction; each builder renders the normalized object and never re-parses the message body.
* **Links:** `[SUBSYSTEM: Browser Export Pipeline]`, `[FLOW: Conversation Export]`, `[TRAP: Duplicate Table Rendering in Export Builders]`
* **Plain-English Walkthrough:** `normalizeMessages` converts raw chat messages into `NormalizedExportMessage` once. Table extraction happens there, and the returned body has table markdown removed. Builders receive two separate things — table-free prose and a structured `tables` array — and each renders both natively.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    RAW([Raw chat messages]):::startNode -->|"normalize"| NORM[adapter.normalizeMessages]:::processNode
    NORM -->|"cleanedText"| BODY[Table-free prose]:::processNode
    NORM -->|"tables[]"| TBL[Structured tables]:::processNode
    BODY -->|"render"| BUILDERS[Seven format builders]:::processNode
    TBL -->|"render"| BUILDERS
    BUILDERS -->|"download"| OUT([Local file]):::storeNode
    DUP[Re-parse table markdown]:::trapNode -.->|"would print twice"| BUILDERS

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Input]):::startNode
        L2[Teal = Normalize and render]:::processNode
        L3([Green = Output]):::storeNode
        L4[Red = Forbidden duplicate path]:::trapNode
    end
```

* **Shared Budgets:** `EXPORT_LIMITS` (tool result, artifact text, citation snippet) and `MAX_EXPORT_CHARS` live in `web/lib/export/types.ts`. Builders must consume them rather than inventing local caps.
* **Code Anchors:**
  * `web/lib/export/adapter.ts :: normalizeMessages`
  * `web/lib/export/adapter.ts :: extractMarkdownTables`
  * `web/lib/export/types.ts :: EXPORT_LIMITS`
  * `web/lib/export/types.ts :: MAX_EXPORT_CHARS`
  * `web/lib/export/exporter.ts :: assertExportSize`

### [FLOW: Conversation Export] | Aliases: export modal, seven formats, download, print pdf, vector pdf
> **1-Line Summary:** The modal gathers scope and element choices, the adapter normalizes once, and one of seven builders produces a downloadable file without a server.
* **Links:** `[FEATURE: Multi-Format Export Engine]`, `[FEATURE: Publication Vector PDF & LaTeX Hardening]`, `[SUBSYSTEM: Export Adapter and Builder Ownership]`
* **Plain-English Walkthrough:** `ExportChatModal` collects message range, role filters, and element toggles. `exportSession` selects the builder, applies the shared size budget, and triggers a local download. The print path opens a paginated vector document for scripts the built-in PDF fonts cannot encode.

| Format | Builder | What It Produces |
| :--- | :--- | :--- |
| Word (`.docx`) | `docx` library + `omml.ts` | Native tables, styled dialogue cards, OMML equations, repeating headers |
| Excel (`.xlsx`) | Custom OOXML zip | One real worksheet per extracted table, numeric cells preserved |
| PDF (`.pdf`) | `pdf-lib` + optional fontkit font | Paginated vector PDF with a Unicode font when bytes are supplied |
| HTML (`.html`) | Standalone publication builder | Self-contained KaTeX, dark/light styles, safe links |
| Markdown (`.md`) | Markdown builder | YAML frontmatter, folded details, raw tables restored |
| JSON (`.json`) | Structured builder | Full normalized conversation with element toggles applied |
| Text (`.txt`) | Text builder | Human-readable plain-text transcript |

* **Two PDF Routes (Intentional):** `printPublicationPdf` uses the browser print engine and is correct for every script and equation. `buildPdfBlob` uses `pdf-lib`; it embeds a subsetted Unicode font only when `metadata.unicodeFontBytes` is provided, and otherwise falls back to standard Latin fonts. `ExportChatModal` routes non-Latin conversations to the print path because no Unicode font asset is bundled.
* **Code Anchors:**
  * `web/features/export/ExportChatModal.tsx :: ExportChatModal`
  * `web/features/export/useExportSelection.ts :: useExportSelection`
  * `web/features/export/ExportMessagePicker.tsx :: ExportMessagePicker`
  * `web/features/export/ExportOptionsGrid.tsx :: ExportOptionsGrid`
  * `web/lib/export/exporter.ts :: exportSession`
  * `web/lib/export/exporter.ts :: printPublicationPdf`
  * `web/lib/export/docx-builder.ts :: buildDocxBlob`
  * `web/lib/export/xlsx-builder.ts :: buildXlsxBlob`
  * `web/lib/export/pdf-builder.ts :: buildPdfBlob`
  * `web/lib/export/html-builder.ts :: buildPublicationHtml`
  * `web/lib/export/markdown-builder.ts :: buildMarkdownString`
  * `web/lib/export/text-builder.ts :: buildJsonString`
  * `web/lib/export/text-builder.ts :: buildTextString`
  * `web/lib/export/omml.ts :: mathMlToOmml`
  * `web/lib/export/zip.ts :: createZipBlob`

### [FLOW: Export Presets and Anki Cards] | Aliases: export preset, last used preset, anki csv, flashcard export
> **1-Line Summary:** Named export presets live in user settings, and quiz or mastery questions convert into Anki-importable CSV without a server round trip.
* **Links:** `[FEATURE: Export Presets & Anki Cards]`, `[FEATURE: Multi-Format Export Engine]`, `[SUBSYSTEM: Export Adapter and Builder Ownership]`
* **Plain-English Walkthrough:** The modal loads saved presets through the presets API and records the last-used choice. Quiz and mastery views call the Anki converter, which builds stable front/back/tags/source rows and downloads a UTF-8 CSV.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    UI([Export modal / Quiz]):::startNode -->|"load or save"| API[presets-api.ts]:::processNode
    API -->|"locked JSON"| STORE[(data/user/settings)]:::storeNode
    UI -->|"quiz or mastery questions"| ANKI[anki-csv.ts]:::processNode
    ANKI -->|"UTF-8 CSV"| FILE([Anki import file]):::storeNode
    BROWSER[Browser calls AnkiConnect :8765]:::trapNode -.->|"never"| FILE

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = User action]):::startNode
        L2[Teal = Local conversion]:::processNode
        L3([Green = Portable output]):::storeNode
        L4[Red = Forbidden direct call]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/services/settings/export_presets.py :: load_export_presets`
  * `deeptutor/services/settings/export_presets.py :: upsert_export_preset`
  * `deeptutor/services/settings/export_presets.py :: set_last_used_export_preset`
  * `web/lib/export/presets-api.ts :: getExportPresets`
  * `web/lib/export/presets-api.ts :: saveExportPreset`
  * `web/lib/export/anki-csv.ts :: quizQuestionsToAnkiCards`
  * `web/lib/export/anki-csv.ts :: masteryQuestionsToAnkiCards`
  * `web/lib/export/anki-csv.ts :: serializeAnkiCsv`
  * `web/lib/export/anki-csv.ts :: downloadAnkiCsv`
  * `web/components/quiz/QuizViewer.tsx :: quizQuestionsToAnkiCards`
  * `tests/unit/test_export_presets.py :: load_export_presets`
  * `web/tests/lib/anki-csv.spec.ts :: quizQuestionsToAnkiCards`

### [FLOW: Deterministic Export Snapshot Guard] | Aliases: L-09, golden snapshots, binary hashes, fixture
> **1-Line Summary:** A fixed multi-element fixture exercises all seven formats under frozen time and locale settings, so a library migration cannot silently change bytes.
* **Links:** `[DECISION: Deterministic Export Snapshots Guard Format Migrations]`, `[FEATURE: Multi-Format Export Engine]`
* **Plain-English Walkthrough:** The suite locks timers, stubs locale formatting, exports the same fixture twice, and compares text goldens plus SHA-256 hashes. ZIP timestamps use UTC getters to remove timezone drift.
* **Code Anchors:**
  * `web/tests/lib/export-snapshots.spec.ts :: exportSession`
  * `web/lib/export/zip.ts :: getDosDateTime`
  * `web/tests/fixtures/export/conversation.fixture.ts :: FIXED_EXPORT_DATE`
