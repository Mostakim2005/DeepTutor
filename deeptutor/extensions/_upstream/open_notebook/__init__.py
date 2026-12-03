"""Zone 3a: Verbatim Open Notebook prompt templates + pure 3-state context core.

See ``UPSTREAM_PROVENANCE.json`` for source repo, commit SHA, and license.
Do NOT add DeepTutor-specific glue here; place adapters in Zone 4
(``deeptutor/extensions/transformations/``, ``deeptutor/extensions/youtube_queue/``).
"""

from .source_context import (
    AssembledSourceContext,
    SourceContextItem,
    SourceContextMode,
    assemble_source_context,
    estimate_tokens,
)

__all__ = [
    "AssembledSourceContext",
    "SourceContextItem",
    "SourceContextMode",
    "assemble_source_context",
    "estimate_tokens",
]
