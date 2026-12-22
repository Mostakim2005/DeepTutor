# Fork Audit History (`fork-audit-history.md`)

> The complete ledger of the 2026-11-19 fork-scoped audit: 25 defects, 7 UI issues, parity/pruning items, OSS evaluations, lateral features, and the waivers that remain deliberate.

### Fork Audit Remediation
The fork-scoped audit found 25 defects and 7 UI issues in fork-authored code; the remediation addressed every actionable item, adopted the two high-impact document libraries, and left a small set of explicit waivers plus a documented deferred backlog.
* **Decision Maker:** Agent - Approved By Human
* **Original User Intention:** Fix what the audit found, keep `main` untouched, and leave the documentation honest about what is fixed and what is not.
* **Options Considered:**
  * **Rejected:** Mix the library migrations, the behavioural fixes, and the documentation rewrite into one unreviewable change.
  * **Chosen:** Land behaviour fixes under deterministic export snapshots, migrate DOCX and PDF behind the `L-09` goldens, decompose the modal afterwards, and keep deferred items visible in `Deferred Audit Backlog`.

## Part 1 — Logic, Data & Concurrency

| ID | Area | Status | Resolution |
| :--- | :--- | :--- | :--- |
| BUG-01 | DOCX/PDF tables | Fixed | `web/lib/export/adapter.ts :: extractMarkdownTables` returns table-free text and a structured table list, so builders render a table once |
| BUG-02 | Subagent exits | Fixed | Every non-zero exit in `deeptutor/services/subagent/command_code.py :: consult` sets `success = False` and records stderr |
| BUG-03 | Non-Latin PDF | Mitigated | Non-Latin conversations route to the vector print path; `pdf-lib` can embed a supplied Unicode font but no font asset is bundled |
| BUG-04 | PDF clipping | Fixed | Long code blocks and prompts paginate instead of drawing past the page edge |
| BUG-05 | HTML export | Fixed | `web/lib/export/html-builder.ts :: safeHref` allows only `http`, `https`, and `mailto` |
| BUG-06 | Export selection | Fixed | `ExportChatModal` reseeds selection on the closed-to-open transition only |
| BUG-07 | Object URL lifetime | Fixed | The legacy download revokes its URL after the click instead of before it |
| BUG-08 | Preference race | Fixed | `deeptutor/services/subagent/model_preferences.py :: _WRITE_LOCK` serializes read-modify-write and uses a unique temp file |
| BUG-09 | Malformed preferences | Fixed | `_coerce` drops unexpected shapes instead of letting strings change membership semantics |
| BUG-10 | Preference path | Fixed | The service resolves an absolute runtime path, not a process-CWD relative path |
| BUG-11 | Event-loop blocking | Fixed | Session existence and transcript work moved off the event loop |
| BUG-12 | Long prompt argv | Fixed | Long prompts are passed without exceeding the Windows argv limit |
| BUG-13 | Process output | Fixed | Process output queues are bounded and drained |
| BUG-14 | Preference endpoints | Waived (partial) | Size and length validation landed; a CSRF/origin check was deliberately deferred (see Waivers) |
| BUG-15 | Print iframe | Fixed | The print path removes its iframe and refuses to blank an in-progress print |
| BUG-16 | OMML fidelity | Fixed | Accents, over/under structures, and stacked limits are emitted; depth is capped |
| BUG-17 | MathML recursion | Fixed | Recursion is bounded to avoid stack exhaustion |
| BUG-18 | Table parsing | Fixed | The adapter tokenizer is fence-aware and splits only on unescaped pipes |
| BUG-19 | Tool-result pairing | Fixed | Tool results attach only to the matching call ID |
| BUG-20 | Display math | Fixed | The scanner bails at prose and headings instead of swallowing them |
| BUG-21 | Currency ranges | Fixed | Dollar ranges are no longer parsed as inline math |
| BUG-22 | Filename helpers | Fixed | One `sanitizeFilename` implementation is canonical |
| BUG-23 | Windows handles | Fixed | `close_fds=True` is restored while `CREATE_NO_WINDOW` still hides the console |
| BUG-24 | CLI app install | Fixed | The installer resolves an absolute environment path, not a CWD-relative `.venv` |
| BUG-25 | `uv` fallback | Fixed | A failing `uv` path falls back to the stdlib `venv` |

## Part 2 — UI, Contrast & Interaction

| ID | Area | Status | Resolution |
| :--- | :--- | :--- | :--- |
| UI-01 | Light-mode pin glow | Fixed | Star glow meets contrast in both themes |
| UI-02 | Hide-control hover | Fixed | Hover no longer lightens the icon below contrast |
| UI-03 | Error text | Fixed | Error text has a dark-mode variant |
| UI-04 | Export modal keyboard | Fixed (partial) | `role="dialog"`, `aria-modal`, Escape, and initial focus landed; Tab cycling is still a waiver |
| UI-05 | Hardcoded format labels | Fixed | Format labels are translated in every locale |
| UI-06 | Short viewports | Fixed | Modal layout scrolls instead of clipping |
| UI-07 | PDF table placement | Fixed | Tables stay in reading order and repeat headers across pages |

## Part 3 — Parity, Architecture & Pruning

| ID | Area | Status | Resolution |
| :--- | :--- | :--- | :--- |
| PAR-01 | Fork docs in upstream tree | Fixed | Fork docs moved to `docs/`; `docs-for-dev/` stays upstream-owned |
| PAR-02 | Broken `docs-for-dev/INDEX.md` | Fixed | The stale index was removed; the suite is search-first |
| PAR-03 | Orphaned bootstrap script | Fixed | The unused 247-line script was removed |
| PAR-04 | Overstated documentation | Fixed | Claims were re-verified against live code in this pass; stale class names and counts corrected |
| PAR-05 | Duplicate exporters | Fixed | One export engine remains under `web/lib/export/` |
| PAR-06 | Duplicate table parsers | Fixed | The adapter tokenizer is canonical; the HTML parser is a fallback only |
| PAR-07 | Data Tables toggle | Fixed | The toggle now affects HTML export |
| PAR-08 | Unused `base64` field | Fixed | Removed from the input model |
| PAR-09 | Export format exhaustiveness | Fixed | The format union has a compile-time guard |
| SUN-01 | Hand-rolled OOXML | Done | DOCX moved to `docx` (`dolanmiu/docx`) with OMML preserved |
| SUN-02 | jsPDF duplicate path | Done | Downloadable PDF moved to `pdf-lib`; jsPDF remains only for test fixtures |
| SUN-03 | 825-line modal | Done | Decomposed into `useExportSelection`, `ExportMessagePicker`, and `ExportOptionsGrid` |
| SUN-04 | Silent effort remap | Done | Effort values are translated and promoted visibly |
| SUN-05 | Preference re-parsing | Done | Preferences are cached by file stamp |
| SUN-06 | No export size guard | Done | `MAX_EXPORT_CHARS` and `assertExportSize` guard every format |
| SUN-07 | Truncation drift | Done | `EXPORT_LIMITS` is shared by all builders |
| SUN-08 | OMML namespace export | Done | Kept only for the DOCX builder's imported XML |
| SUN-09 | Fork-owned files that should not exist | Done | Removed during the documentation and workspace cleanup |
| SUN-10 | Stray workspace artifact | Done | Removed from the workspace tree |
| SUN-11 | Duplicate filename helper | Done | Consolidated with BUG-22 |

## Part 4 — OSS Reuse & Lateral Features

| ID | Evaluation | Outcome |
| :--- | :--- | :--- |
| OSS-01 | `dolanmiu/docx` for DOCX | Adopted; native tables, OMML math, repeating headers |
| OSS-02 | `pdf-lib` + `@pdf-lib/fontkit` for PDF | Adopted; Unicode embedding is available when font bytes are supplied |
| OSS-03 | `reamkit` as a browser typography reference | Deferred; reference only |
| OSS-04 | `officeParser` for inverse import | Deferred |
| OSS-05 | MathJax as canonical TeX source | Deferred; KaTeX remains the renderer |
| OSS-06 | `exceljs` for XLSX export | Rejected for export; retained for in-app previews |
| OSS-07 | Deliberately not recommended set | Rejected after review |
| OSS-08 | Evaluation harness | Deferred |
| L-01 | Export presets and last-used preset | Done; see `Export Presets & Anki Cards` |
| L-02 | Import a document into a workspace | Deferred |
| L-03 | Anki CSV from quiz/mastery | Done; `web/lib/export/anki-csv.ts :: quizQuestionsToAnkiCards` |
| L-04 | Bulk workspace ZIP export | Deferred |
| L-05 | In-app transcript print parity | Deferred |
| L-06 | Preference portability and orphan pruning | Done |
| L-07 | Subagent trace sidecar | Deferred |
| L-08 | Accessible export metadata | Deferred |
| L-09 | Deterministic export snapshots | Done; `web/tests/lib/export-snapshots.spec.ts :: exportSession` |
| L-10 | "Explain this export" trust surface | Deferred |

## Deliberate Waivers (Do Not Re-Flag)

* **CSRF/origin guard on preference mutations:** Size and length validation landed; an origin check was not added because the router's existing auth model was out of scope for this pass.
* **Focus trap:** The dialog has `role="dialog"`, `aria-modal`, Escape-to-close, and initial focus; cycling Tab within the dialog is still absent.
* **HTML builder's private table parser:** Kept as a fallback for text that still reaches the Markdown renderer; the adapter tokenizer is canonical for structured tables.
* **`exceljs` for export:** Rejected because the custom OOXML zip already meets the format contract; `exceljs` remains a preview-only dependency.
* **OSS-03, OSS-04, OSS-05, OSS-08:** Reviewed and deferred; re-evaluate only when a concrete user-facing need appears.
* **Pre-existing i18n parity jsxText failure:** At audit time, `web/scripts/i18n_parity.mjs` flagged jsxText in `features/settings/sections/*` (`"MB"`, `"tokens"`, `"parse-"`). It was verified identical with the audit changes stashed; re-check before treating it as a fork regression.

## Code Anchors

* `web/lib/export/adapter.ts :: extractMarkdownTables`
* `deeptutor/services/subagent/command_code.py :: consult`
* `deeptutor/services/subagent/model_preferences.py :: _coerce`
* `web/lib/export/html-builder.ts :: safeHref`
* `deeptutor/runtime/launcher.py :: _launch_detached`

---

## Part 5 — Earlier Fork Defect & Root-Cause Log (BUG-001–BUG-019)

| ID | Area | Symptom | Root Cause | Resolution |
| :--- | :--- | :--- | :--- | :--- |
| BUG-001 | Windows launcher | `deeptutor start` spawned `[sys.executable, "-m", ...]`, throwing `Error: No such option: -m` | On Windows, `sys.executable` pointed at `deeptutor.exe` | Added `deeptutor/runtime/launcher.py :: _python_interpreter` to resolve venv `python.exe` |
| BUG-002 | Detached process | `Popen` failed with handle-inheritance errors in detached mode | Older Windows Python builds forbade `close_fds=True` with redirected handles; later superseded by `BUG-23` | Initially set `close_fds = sys.platform != "win32"`; current live code restores `"close_fds": True` (supported on Windows Python 3.7+ with redirected stdio) so restarts never inherit listening sockets, while `CREATE_NO_WINDOW` hides the console (`deeptutor/runtime/launcher.py :: _launch_detached`) |
| BUG-003 | Gemini reasoning | `reasoning_effort="minimal"` returned HTTP 400 | `deeptutor/services/llm/reasoning_params.py :: _MINIMAL_NOT_OFF_PATTERNS` injected `minimal` for Gemini 3 | Gemini 3 exposes `none\|low\|medium\|high`; `minimal`/`minimum` coerced to `none` |
| BUG-004 | Codex catalog | `gpt-4o` failed on Codex OAuth | Stale `llm-profile-agent-setup` profile remained in `model_catalog.json` | Removed obsolete profile |
| BUG-005 | Windows CLI apps | Install failed with `ensurepip` and `Git executable not found` | `deeptutor/services/cli_apps/installer.py :: _steps` hardcoded `bin/python` and stripped `SystemRoot`/`PATHEXT`/`COMSPEC` | Handled Windows `Scripts`, preserved system env vars, enabled `uv` fast path |
| BUG-006 | InferX provider | DeepSeek Flash returned HTTP 429 | Only oversubscribed `-basic` endpoint registered | Registered non-basic endpoints; defaulted to `deepseek-v4.1-flash-1017` |
| BUG-007 | Subagent catalog | `/api/subagents/options` crashed with `NameError: BackendModel` | `deeptutor/services/subagent/models.py :: _antigravity_options` used wrong class | Replaced with `ModelOption(slug=..., display_name=...)` |
| BUG-008 | DeepSeek Harness | `dsh` not detected on Windows | Runtime `bin` missing from PATH; running servers miss PATH edits | Added runtime dir to user PATH and fallback search in `deeptutor/services/subagent/process.py :: resolve_cli_command` |
| BUG-009 | DeepSeek Harness | Headless profile returned `MISSING_CREDENTIAL` | Headless profile disabled local credentials extension | Re-enabled local credentials and routed defaults to configured profile |
| BUG-010 | Gemini quota | `gemini-4-argon` 429 / `gemini-3.8-flash` timeout | Free tier had no quota for those models | Pruned both from Gemini catalog |
| BUG-011 | Command Code | `cmdc exited with code 1` on unminted session ID | Passed `--session dt-...` before transcript existed | Added `deeptutor/services/subagent/command_code.py :: _session_exists` checking `.jsonl` |
| BUG-012 | OpenCode | `405 Method Not Allowed` and HTTP 402 | OpenCode v2.2.5 moved REST under `/api/` and defaulted to paid model | Retargeted routes and added `deeptutor/services/subagent/opencode_family.py :: _configure_session_model` |
| BUG-013 | Command Code effort | `Unknown effort "medium"` | Command Code accepts `off\|low\|high\|max` only | Added `_EFFORT_ALIASES`, `.jsonl` check, and stderr propagation |
| BUG-014 | Handoff overrides | Selected KB model/effort ignored | `deeptutor/capabilities/handoff/capability.py` ignored KB metadata | Applied `meta["model"]` / `meta["effort"]` and added variant support |
| BUG-015 | Effort rejection | Models without adjustable effort failed | `cmdc`/OpenCode reject unsupported `--effort`/`variant` | Added automatic retry without effort/variant |
| BUG-016 | Export | Only flat Markdown existed | `web/lib/chat-export.ts` stripped traces/tables/math | Built `web/lib/export/` exposed via `web/features/export/ExportChatModal.tsx :: ExportChatModal` |
| BUG-017 | Export UI | Header said "Download Markdown"; no per-message picker | Old label + missing selection hook | Added `web/features/export/useExportSelection.ts :: useExportSelection` and `web/features/export/ExportMessagePicker.tsx :: ExportMessagePicker` |
| BUG-018 | Model picker & export | Missing pin/hide; Word/PDF lacked headers/outline | Plain buttons and bare builders | Added `web/components/chat/home/AnswerModeMenu.tsx :: ModelPreferenceActions`, outline levels, repeating headers |
| BUG-019 | LaTeX & PDF | Cascading KaTeX failures; mojibake in jsPDF | Non-idempotent `wrapBareEnvironments` + no Unicode font | Made normalization idempotent and added `printPublicationPdf` |
