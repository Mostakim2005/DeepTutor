# Upstream Merge History (`upstream-merge-history.md`)

> **1-Line Summary:** How each official release was merged into the fork, which collisions were resolved on which side, and why the local Windows, locale, and desktop-signing behavior survived.

### [FLOW: Upstream Release Intake] | Aliases: sync branch, merge upstream, release tag, collision review, fast-forward
> **1-Line Summary:** Fetch the official tag, merge it on a disposable `sync/vX.Y.Z` branch, resolve collisions in favour of local behavior, verify every gate, then fast-forward `main` only after approval.
* **Links:** `[FEATURE: Upstream Sync Without Regression]`, `[DECISION: Fork-and-Merge Instead of Rebase]`, `[TRAP: Taking Upstream Wholesale in Custom Subsystems]`
* **Plain-English Walkthrough:** The official tag is merged once on a branch that is never pushed to `upstream`. Collisions are reviewed file by file; additive collisions keep both sides, and genuine product choices go back to the human. The branch is verified before it touches `main`.

```mermaid
flowchart LR
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef storeNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef trapNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    TAG([Official upstream tag]):::startNode -->|"fetch tags"| BR[Create sync/vX.Y.Z]:::processNode
    LOCAL[Fork main]:::processNode -->|"merge --no-commit"| BR
    BR -->|"review collisions"| KEEP{Keep local behavior?}:::processNode
    KEEP -->|"yes"| BOTH[Resolve file by file]:::processNode
    KEEP -->|"genuine product choice"| HUMAN([Ask the human]):::startNode
    BOTH -->|"run gates"| VERIFY[compileall + typecheck + tests]:::processNode
    VERIFY -->|"approved"| MAIN[(Fast-forward main)]:::storeNode
    WHOLESALE[git checkout --theirs]:::trapNode -.->|"never"| BOTH

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Trigger / decision]):::startNode
        L2[Teal = Merge and verify]:::processNode
        L3[(Green = Delivered branch)]:::storeNode
        L4[Red = Forbidden shortcut]:::trapNode
    end
```

* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _python_interpreter`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`

## Release Train Status

| Wave | Scope | Outcome |
| :--- | :--- | :--- |
| Wave 1 | Locale parity, deterministic export snapshots, repo-only `AGENTS.md`, visual documentation | Complete: 49 Hungarian/Italian keys added, `L-09` goldens landed, root protocol trimmed |
| Wave 2 | Unified settings, model catalog overrides, plug-and-play harnesses, local TTS | Complete: `Bravo 1`, `Bravo 4`, `Bravo 5`, `Delta 1` (omniroute intentionally skipped), `Charlie 1` |
| Wave 3 | Export decomposition, presets, Anki CSV, OSS document migrations | Complete: `SUN-03`, `L-01`, `L-03`, `OSS-01` (`docx`), `OSS-02` (`pdf-lib` + fontkit) |

### [DECISION: v1.7.2 Merge Kept Both Sides] | Aliases: merge record, launcher conflict, installer conflict, paths conflict, compatibility repairs
> **1-Line Summary:** The v1.7.2 merge preserved local Windows behavior and adopted upstream's shared helpers; five custom UI patterns were adapted to the release gates without changing user-visible behavior.
* **Links:** `[FLOW: Upstream Release Intake]`, `[FEATURE: Upstream Sync Without Regression]`, `[DECISION: One Interpreter Path for CLI App Installs]`
* **Decision Maker:** `[DECIDED BY: AGENT - Approved by Human]`
* **Intake Shape:** 19 local commits were present at the time of this merge; the count is historical, not current.
* **Collisions and Resolutions:**

| File | Local behavior | Upstream change | Resolution |
| :--- | :--- | :--- | :--- |
| `deeptutor/runtime/launcher.py` | `getattr(subprocess, "CREATE_NO_WINDOW", ...)` so stripped Python builds still launch | Hidden-console launch plus `PYTHONSAFEPATH=1` | Kept the fallback and upstream's other launcher changes |
| `deeptutor/services/cli_apps/installer.py` | `uv` fast path and a Windows venv redirector override | Shared `interpreter_path()` and rollback-backup preservation | Used `interpreter_path()` everywhere; kept the `uv` and redirector branches |
| `deeptutor/services/cli_apps/paths.py` | Windows npm prefix-root `.cmd` / `.bat` probing | Shared `_env_bin_dir()` and deterministic interpreter naming | Adopted the shared helper; kept prefix-root and extension probing |

* **Compatibility Repairs (No Behavior Change):**

| Area | New gate | Repair |
| :--- | :--- | :--- |
| Model preference toggles | No raw `fetch` outside the shared client | `requestVoid` in `AnswerModeMenu` |
| Hover hints | Native `title` is not accessible enough | Shared `Tooltip` on pin/hide and print controls |
| Prop-to-state sync | React forbids effect-based syncing | Derive the selected model during render |
| API and turn contracts | Generated files must match source | Regenerated under `web/contracts/generated/` |
| Locale keys | Every `t()` key must exist in strict locales | Added 48 export/model keys and `Export`; en/zh translated, others fall back to English |

* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _launch_detached`
  * `deeptutor/services/cli_apps/installer.py :: _steps`
  * `deeptutor/services/cli_apps/paths.py :: _env_bin_dir`
  * `web/shared/api/client.ts :: requestVoid`
  * `web/shared/ui/Tooltip.tsx :: Tooltip`

### [DECISION: v1.7.3 Merge Kept Both Sides] | Aliases: merge record, ACP backend, locale key merge, launcher interpreter, macOS exclusion, sync branch
> **1-Line Summary:** The v1.7.3 intake collapsed 309 commits into four decisions and kept both sides everywhere the branches simply added different things; the only intentional loss is macOS framework-Python detection.
* **Links:** `[FLOW: Upstream Release Intake]`, `[DECISION: v1.7.2 Merge Kept Both Sides]`, `[FEATURE: Subagent Backends]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Intake Shape:** Upstream shipped the entire gap as one tag. 198 non-merge commits changed 564 files; 173 of those commits touch nothing in the fork. Only 14 files collided (3 code, 11 locale), producing four decisions.
* **Collisions and Resolutions:**

| File | Local behavior | Upstream change | Resolution |
| :--- | :--- | :--- | :--- |
| `deeptutor/services/subagent/registry.py` | Registers `CommandCodeBackend()` | Registers generic `AcpBackend()` on the adjacent line | Kept both entries; ACP agents plug in alongside Command Code |
| `web/features/chat/components/ChatWorkspace.tsx` | `display_name`, `is_pinned`, `is_hidden` on `KnowledgeBase` | `available`, `status` on the same interface | Kept both field sets; purely additive |
| `deeptutor/runtime/launcher.py` | Compares against `_python_interpreter()` | Adds a local `psutil.Process().exe()` comparison for macOS framework Python | Kept `_python_interpreter()`; macOS detection deliberately not used |
| `web/locales/*/app.json` (11 files) | 6,632 keys including export and model-preference strings | 6,663 keys with new release strings | Key-level JSON deep merge; 6,712 keys, nothing lost |

* **Deliberate Exclusion (macOS):** The fork targets Windows. Upstream's `psutil.Process().exe()` comparison exists so framework Python on macOS is not mistaken for a foreign interpreter. The merge keeps the shared `_python_interpreter()` path and marks the deviation with an inline comment.
* **Why Locales Need Key-Level Merges:** A text-level union of two JSON objects produces duplicate or missing commas and breaks parsing. Merging parsed objects preserves both key sets; re-serialize with `indent=2` and `ensure_ascii=False`, which round-trips upstream files byte-for-byte.
* **Wave 1 Locale Parity:** All 49 missing fork export/model keys were added to Hungarian and Italian, and both catalogs reported 100% strict parity at the time of the merge.
* **Adopted User-Visible Features:** Generic ACP subagent support, PDF reader zoom and in-page images, a per-conversation reasoning-effort selector, Hindi / Hungarian / Italian languages, SearchApi and DeepSeek search providers, book chapter editing without recompiling, Docling enrichments, and the release's runtime, mastery, parsing, and LLM fixes.
* **Code Anchors:**
  * `deeptutor/runtime/launcher.py :: _python_interpreter`
  * `deeptutor/services/subagent/registry.py :: _BACKENDS`
  * `web/features/chat/components/ChatWorkspace.tsx :: KnowledgeBase`
  * `web/locales/hu/app.json`
  * `web/locales/it/app.json`

### [DECISION: v1.7.4 Merge Kept Local Signing Key] | Aliases: v1.7.4, desktop security, key rotation, runtime-public.pem, signing key conflict
> **1-Line Summary:** The v1.7.4 intake absorbed upstream's desktop signing hardening and Electron recovery logic while intentionally retaining the fork's local Ed25519 public key so self-compiled packages stay authentic.
* **Links:** `[FLOW: Upstream Release Intake]`, `[FEATURE: Upstream Sync Without Regression]`, `[DECISION: v1.7.3 Merge Kept Both Sides]`
* **Decision Maker:** `[DECIDED BY: HUMAN]`
* **Intake Shape:** 6 commits from `upstream/main` (`v1.7.4` / `341af371b`). Four transient exfiltration test commits net zero files; `d697b5af7` adds key rotation, recovery logic, and CI protection; `341af371b` bumps `__version__ = "1.7.4"`.
* **Collisions and Resolutions:**

| File | Local behavior | Upstream change | Resolution |
| :--- | :--- | :--- | :--- |
| `apps/desktop/assets/runtime-public.pem` | Fork public key (`MCow...iwwo=`) | Rotated upstream key (`MCow...DJu0=`) after a credential leak | Kept local key; self-built desktop binaries authenticate against personal signing secrets |
| `apps/desktop/src/bundles.mjs` | Generic error on invalid signature | `InvalidRuntimeSignature` plus `{ replaceUntrusted: true }` recovery | Kept upstream change; safe recovery from mismatched runtimes |
| `apps/desktop/src/main.mjs` | Did not replace an untrusted core | Automatic seed replacement, workspace backup, and recovery transaction | Kept upstream change; seamless upgrade safety |
| `.github/workflows/desktop-release.yml` | Open secret access on pushes | Gated to the `desktop-release` environment on official tags | Kept upstream change; prevents credential exposure |
| `deeptutor/__version__.py` | `1.7.3` | `1.7.4` | Kept upstream change; official version bump |

* **Adopted Security & Desktop Features:** Automatic fallback recovery for retired desktop keys with workspace backup in `bundles.mjs` and `main.mjs`, tag-gated CI environments for release credentials, and the official version bump to `1.7.4`.
* **Why Keep the Local Key:** An official pre-built runtime is signed with HKUDS's private key, which the fork cannot reproduce. Keeping the local public key lets self-compiled desktop packages authenticate their own bundled runtime; adopting the upstream key would make the fork reject its own builds.
* **Code Anchors:**
  * `apps/desktop/src/bundles.mjs :: InvalidRuntimeSignature`
  * `apps/desktop/src/main.mjs :: replaceUntrusted`
  * `deeptutor/__version__.py :: __version__`
