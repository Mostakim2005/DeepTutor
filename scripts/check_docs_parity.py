"""Documentation parity check for DeepTutor.

Mirrors Stage 9 of the canonical CI template plus the fork's 250-line and
Mermaid-legibility rules. Run locally with:

    python scripts/check_docs_parity.py
"""

from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
VALID_TYPES = ("FEATURE", "WISHLIST", "SUBSYSTEM", "FLOW", "DECISION", "TRAP")
TEXT_SUFFIXES = {".json", ".md", ".yml", ".yaml", ".ps1", ".toml"}
DISPOSABLE_RE = re.compile(
    r" - (Local )?CI Failure Report| - (Code|Security|UIUX) Audit", re.IGNORECASE
)
HEADER_RE = re.compile(
    r"^### \[(FEATURE|WISHLIST|SUBSYSTEM|FLOW|DECISION|TRAP): ([^\]]+)\] "
    r"\| Aliases: .+\S"
)
REF_RE = re.compile(r"\[(FEATURE|WISHLIST|SUBSYSTEM|FLOW|DECISION|TRAP): ([^\]]+)\]")
MD_LINK_RE = re.compile(r"\]\(([^)]+\.md)\)")
COLON_ANCHOR_RE = re.compile(
    r"`([^`\n]+?\.[A-Za-z0-9_+-]+)\s*::\s*([A-Za-z_][A-Za-z0-9_.:$]*)`"
    r"|`([^`\n]+?\.[A-Za-z0-9_+-]+)`\s*::\s*`([A-Za-z_][A-Za-z0-9_.:$]*)`"
)
LEGACY_BULLET_RE = re.compile(r"^\s*[-*]\s+`([^`\n]+?\.[A-Za-z0-9_+-]+)`\s*->")
MERMAID_RE = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)
PLACEHOLDER_PREFIXES = (
    "src/path/",
    "path/to/",
    "tests/feature.test.",
    "fileA",
    "fileB",
)


def tracked_files() -> list[str]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        return [line for line in out.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        return [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*") if p.is_file()]


def iter_non_fenced_lines(md_file: pathlib.Path):
    in_fence = False
    lines = md_file.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield idx, line, lines


def main() -> int:
    errors: list[str] = []
    files = tracked_files()

    for rel in files:
        path = ROOT / rel
        if not path.is_file():
            continue
        if rel.startswith((".ci-logs/", ".ci-report/")):
            continue
        if path.suffix.lower() == ".md" and DISPOSABLE_RE.search(path.name):
            errors.append(f"Disposable report committed to git: {rel}")
        if rel.startswith("docs/") and path.suffix.lower() in {".html", ".htm"}:
            errors.append(f"HTML file inside docs/ (move to preview/): {rel}")
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            errors.append(f"UTF-8 BOM detected (must be without BOM): {rel}")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            errors.append(f"Invalid UTF-8 in {rel}: {exc}")
            continue
        if (
            path.suffix.lower() == ".json"
            and path.name != "package-lock.json"
            and not path.name.lower().startswith("tsconfig")
        ):
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in {rel}: {exc}")

    doc_files = sorted(DOCS.rglob("*.md")) if DOCS.is_dir() else []
    defined: dict[str, str] = {}

    for md_path in doc_files:
        rel = md_path.relative_to(ROOT).as_posix()
        line_count = len(md_path.read_text(encoding="utf-8").splitlines())
        if md_path.parent == DOCS and line_count > 250:
            errors.append(f"{rel} exceeds the 250-line limit ({line_count} lines)")
        for idx, line, all_lines in iter_non_fenced_lines(md_path):
            if line.startswith("### ["):
                match = HEADER_RE.match(line)
                if not match:
                    errors.append(f"{rel}:{idx + 1} invalid doc header: {line}")
                else:
                    tag_id = f"{match.group(1)}: {match.group(2)}"
                    if tag_id in defined:
                        errors.append(
                            f"{rel}:{idx + 1} duplicate [{tag_id}] "
                            f"(already in {defined[tag_id]})"
                        )
                    else:
                        defined[tag_id] = f"{rel}:{idx + 1}"
                next_line = all_lines[idx + 1] if idx + 1 < len(all_lines) else ""
                if not next_line.startswith("> **1-Line Summary:**"):
                    errors.append(
                        f"{rel}:{idx + 2} missing immediate '> **1-Line Summary:**'"
                    )

    scan_targets = list(doc_files)
    agents = ROOT / "AGENTS.md"
    if agents.is_file():
        scan_targets.append(agents)

    cache: dict[str, str] = {}

    def check_anchor(src: str, line_no: int, target: str, symbol: str) -> None:
        norm = target.strip().replace("\\", "/")
        if norm.startswith(PLACEHOLDER_PREFIXES) or any(
            ch in norm for ch in "<>[]*%$"
        ):
            return
        target_path = ROOT / norm
        if not target_path.is_file():
            errors.append(f"{src}:{line_no} anchor file not found: {norm}")
            return
        if norm not in cache:
            cache[norm] = target_path.read_text(encoding="utf-8", errors="replace")
        body = cache[norm]
        for part in [p for p in re.split(r"(?:\.|::)+", symbol.strip()) if p]:
            if part not in body:
                errors.append(
                    f"{src}:{line_no} anchor symbol '{part}' "
                    f"(from '{symbol}') not found in {norm}"
                )

    for md_path in scan_targets:
        rel = md_path.relative_to(ROOT).as_posix()
        text = md_path.read_text(encoding="utf-8")
        for block in MERMAID_RE.findall(text):
            if "classDef" not in block:
                errors.append(f"{rel} has a Mermaid block without classDef colors")
            if "subgraph Legend" not in block:
                errors.append(f"{rel} has a Mermaid block without a Legend subgraph")
            if ":::" not in block:
                errors.append(f"{rel} has a Mermaid block without a class assignment")

        for idx, line, _ in iter_non_fenced_lines(md_path):
            if LEGACY_BULLET_RE.match(line):
                errors.append(f"{rel}:{idx + 1} legacy 'path -> symbol' anchor")
            for match in REF_RE.finditer(line):
                slug = match.group(2)
                tag_id = f"{match.group(1)}: {slug}"
                if slug == "Slug" or "<" in slug:
                    continue
                if tag_id not in defined:
                    errors.append(f"{rel}:{idx + 1} broken cross-link [{tag_id}]")
            for match in MD_LINK_RE.finditer(line):
                target = match.group(1)
                if target.startswith(("http://", "https://", "#")):
                    continue
                if not (md_path.parent / target).is_file():
                    errors.append(f"{rel}:{idx + 1} broken Markdown file link: {target}")
            for match in COLON_ANCHOR_RE.finditer(line):
                check_anchor(
                    rel,
                    idx + 1,
                    match.group(1) or match.group(3),
                    match.group(2) or match.group(4),
                )

    for md_path in doc_files:
        rel = md_path.relative_to(ROOT).as_posix()
        lines = md_path.read_text(encoding="utf-8").splitlines()
        current: str | None = None
        has_links = False
        has_verified = False
        for line in lines:
            if line.startswith("### ["):
                if current and not has_links:
                    errors.append(f"{rel} item [{current}] is missing '* **Links:**'")
                if current and current.startswith("FEATURE: ") and not has_verified:
                    errors.append(f"{rel} item [{current}] is missing '* **Verified By:**'")
                match = re.match(r"^### \[([^\]]+)\]", line)
                current = match.group(1) if match else None
                has_links = False
                has_verified = False
                continue
            if current and re.match(r"^\s*[-*]\s+\*\*Links:\*\*\s*\S", line):
                has_links = True
            if current and re.match(
                r"^\s*[-*]\s+\*\*Verified By:\*\*\s*\S", line
            ):
                has_verified = True
        if current and not has_links:
            errors.append(f"{rel} item [{current}] is missing '* **Links:**'")
        if current and current.startswith("FEATURE: ") and not has_verified:
            errors.append(f"{rel} item [{current}] is missing '* **Verified By:**'")

    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"Documentation parity failed with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(
        f"Documentation parity passed: {len(defined)} doc node(s), "
        f"{len(doc_files)} doc file(s), zero broken links or anchors."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
