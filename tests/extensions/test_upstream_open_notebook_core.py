"""Edge-case unit tests for Zone 3a Open Notebook staging & 3-state context core."""

from __future__ import annotations

from pathlib import Path

from deeptutor.extensions._upstream.open_notebook import (
    SourceContextItem,
    assemble_source_context,
)

UPSTREAM_ROOT = (
    Path(__file__).resolve().parents[2]
    / "deeptutor"
    / "extensions"
    / "_upstream"
    / "open_notebook"
)


def test_verbatim_jinja_templates_staged() -> None:
    expected = (
        UPSTREAM_ROOT / "prompts" / "transformation" / "execute.jinja",
        UPSTREAM_ROOT / "prompts" / "podcast" / "outline.jinja",
        UPSTREAM_ROOT / "prompts" / "podcast" / "transcript.jinja",
    )
    for path in expected:
        assert path.is_file(), f"Missing staged Zone 3a template: {path}"
        content = path.read_text(encoding="utf-8")
        assert len(content.strip()) > 0


def test_assemble_source_context_modes_downgrade_and_omit() -> None:
    items = [
        SourceContextItem(
            source_id="s_off",
            title="Disabled Source",
            mode="off",
            full_text="Should never appear",
        ),
        SourceContextItem(
            source_id="s_sum",
            title="Summary Source",
            mode="summary",
            summary_text="Short summary.",
        ),
        SourceContextItem(
            source_id="s_downgrade",
            title="Large Full Source",
            mode="full",
            summary_text="Compact fallback summary.",
            full_text="X" * 2000,
        ),
        SourceContextItem(
            source_id="s_omit",
            title="Too Big Even For Summary",
            mode="summary",
            summary_text="Y" * 2000,
        ),
    ]

    result = assemble_source_context(items, max_tokens=100)
    assert "s_off" not in result.included_sources
    assert "s_off" not in result.omitted_sources
    assert result.included_sources == ("s_sum", "s_downgrade")
    assert result.downgraded_to_summary == ("s_downgrade",)
    assert result.omitted_sources == ("s_omit",)
    assert result.total_tokens <= 100
    assert "Compact fallback summary." in result.rendered_text
    assert "Should never appear" not in result.rendered_text
