"""Zone 4 Active Reading & Incremental Extraction extension."""

from __future__ import annotations

from deeptutor.extensions.active_reading.extraction import (
    HighlightQueueStore,
    build_gaussboard_deeplink,
    build_image_occlusion_card,
    build_mermaid_manager_deeplink,
    export_cluster_pack,
    extract_cloze_cards,
    validate_cluster_pack,
)
from deeptutor.extensions.active_reading.promotion_gate import (
    DEFAULT_PROMOTION_QUESTIONS,
    evaluate_promotion_gate,
    promote_staging_note,
)
from deeptutor.extensions.active_reading.router import (
    create_active_reading_router,
    mount_active_reading_routes,
)

__all__ = [
    "DEFAULT_PROMOTION_QUESTIONS",
    "HighlightQueueStore",
    "build_gaussboard_deeplink",
    "build_image_occlusion_card",
    "build_mermaid_manager_deeplink",
    "create_active_reading_router",
    "evaluate_promotion_gate",
    "export_cluster_pack",
    "extract_cloze_cards",
    "mount_active_reading_routes",
    "promote_staging_note",
    "validate_cluster_pack",
]
