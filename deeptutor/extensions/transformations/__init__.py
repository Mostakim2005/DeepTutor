"""Zone 4 Transformations, Insight Cards, Context Bridge, and Multi-Speaker Podcast Profiles."""

from __future__ import annotations

from deeptutor.extensions.transformations.context_bridge import (
    DEFAULT_NOTEBOOK_SOURCE_MAX_TOKENS,
    inject_notebook_sources_into_context,
    items_from_context_entries,
)
from deeptutor.extensions.transformations.export_bridge import (
    build_insight_xref_id,
    build_obsidian_uri,
    export_insight_to_obsidian_and_rag,
    export_insight_to_obsidian_and_rag_sync,
    resolve_nihon_vault_dir,
    resolve_vault_dir,
    resolve_vault_name,
)
from deeptutor.extensions.transformations.podcast_profiles import (
    DEFAULT_SPEAKER_PRESETS,
    PARADEE_VOICE_IDS,
    SpeakerProfile,
    build_multi_speaker_script,
    get_speaker_presets,
    render_podcast_outline_prompt,
    render_podcast_transcript_prompt,
    resolve_speaker_voice_map,
    synthesize_multi_speaker_podcast,
)
from deeptutor.extensions.transformations.router import (
    create_transformations_router,
    mount_transformations_routes,
)
from deeptutor.extensions.transformations.runner import (
    render_transformation_prompt,
    run_transformation,
)
from deeptutor.extensions.transformations.store import (
    DEFAULT_TRANSFORMATIONS,
    TransformationStore,
    default_transformations_db_path,
)

__all__ = [
    "DEFAULT_NOTEBOOK_SOURCE_MAX_TOKENS",
    "DEFAULT_SPEAKER_PRESETS",
    "DEFAULT_TRANSFORMATIONS",
    "PARADEE_VOICE_IDS",
    "SpeakerProfile",
    "TransformationStore",
    "build_insight_xref_id",
    "build_multi_speaker_script",
    "build_obsidian_uri",
    "create_transformations_router",
    "default_transformations_db_path",
    "export_insight_to_obsidian_and_rag",
    "export_insight_to_obsidian_and_rag_sync",
    "get_speaker_presets",
    "inject_notebook_sources_into_context",
    "items_from_context_entries",
    "mount_transformations_routes",
    "render_podcast_outline_prompt",
    "render_podcast_transcript_prompt",
    "render_transformation_prompt",
    "resolve_nihon_vault_dir",
    "resolve_speaker_voice_map",
    "resolve_vault_dir",
    "resolve_vault_name",
    "run_transformation",
    "synthesize_multi_speaker_podcast",
]
