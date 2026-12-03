"""YouTube transcript & chapter extractor with 3-tier fallback:
1. Optional ``content-core`` library (when installed)
2. DeepTutor's native ``deeptutor.video_learning.service :: resolve_youtube_captions``
3. Local ``RAG Manager`` (:27130) Groq Whisper endpoint fallback when captions are absent
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
import json
import logging
from typing import Any
import urllib.error
import urllib.request

from deeptutor.extensions.pentagram.rag_manager import DEFAULT_RAG_MANAGER_URL
from deeptutor.extensions.pentagram.registry import get_pentagram_token, get_service_url
from deeptutor.video_learning.service import parse_youtube_url, resolve_youtube_captions

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ExtractedVideoTranscript:
    video_id: str
    canonical_url: str
    title: str
    transcript: str
    method: str
    chapters: list[dict[str, Any]] = field(default_factory=list)


ContentCoreFunc = Callable[[str], Awaitable[dict[str, Any] | str | None]]
VideoLearningFunc = Callable[[str, str], Awaitable[Any]]
WhisperFunc = Callable[[str, str, str], Awaitable[str]]


def _format_timestamp(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _format_cues(cues: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for cue in cues:
        text = str(cue.get("text") or "").strip()
        if not text:
            continue
        start = int(float(cue.get("start") or cue.get("start_seconds") or 0))
        lines.append(f"[{_format_timestamp(start)}](?t={start}) {text}")
    return "\n".join(lines)


async def _try_content_core(url: str) -> dict[str, Any] | None:
    try:
        from content_core import extract_content  # type: ignore[import-not-found]
    except ImportError:
        return None
    try:
        result = await extract_content({"url": url})
    except Exception as exc:
        logger.debug("content-core failed for %s: %s", url, exc)
        return None
    if result is None:
        return None
    if isinstance(result, str):
        return {"content": result, "title": "", "chapters": []}
    if isinstance(result, dict):
        return result
    content = getattr(result, "content", None) or getattr(result, "text", None) or ""
    title = getattr(result, "title", None) or ""
    metadata = getattr(result, "metadata", None) or {}
    chapters = metadata.get("chapters", []) if isinstance(metadata, dict) else []
    return {"content": str(content), "title": str(title), "chapters": chapters}


def _post_rag_whisper_sync(
    *,
    video_id: str,
    canonical_url: str,
    language: str,
    rag_url: str | None = None,
    rag_token: str | None = None,
    timeout_s: float = 30.0,
) -> str:
    endpoint = (
        rag_url
        or get_service_url("ragManager", DEFAULT_RAG_MANAGER_URL)
        or DEFAULT_RAG_MANAGER_URL
    ).rstrip("/") + "/v1/audio/transcribe"
    token = rag_token if rag_token is not None else get_pentagram_token("ragManager")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Pentagram-Client": "deepTutor",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    payload = {
        "url": canonical_url,
        "video_id": video_id,
        "language": language,
        "provider": "groq-whisper",
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
        raise RuntimeError(f"RAG Manager Whisper fallback failed for {video_id}: {exc}") from exc

    try:
        parsed = json.loads(raw) if raw.strip() else {}
    except ValueError:
        return raw.strip()
    if isinstance(parsed, dict):
        return str(parsed.get("text") or parsed.get("transcript") or "").strip()
    return ""


async def extract_youtube_transcript(
    url: str,
    *,
    language: str = "en",
    rag_url: str | None = None,
    rag_token: str | None = None,
    content_core_func: ContentCoreFunc | None = None,
    video_learning_func: VideoLearningFunc | None = None,
    whisper_func: WhisperFunc | None = None,
) -> ExtractedVideoTranscript:
    """Extract transcript & chapters from a YouTube URL with Whisper fallback."""
    parsed = parse_youtube_url(url)
    title = f"YouTube Video {parsed.video_id}"
    chapters: list[dict[str, Any]] = []

    cc_caller = content_core_func or _try_content_core
    cc_result = await cc_caller(parsed.canonical_url)
    if isinstance(cc_result, str) and cc_result.strip():
        return ExtractedVideoTranscript(
            video_id=parsed.video_id,
            canonical_url=parsed.canonical_url,
            title=title,
            transcript=cc_result.strip(),
            method="content_core",
        )
    if isinstance(cc_result, dict):
        cc_text = str(cc_result.get("content") or cc_result.get("text") or "").strip()
        if cc_result.get("title"):
            title = str(cc_result["title"]).strip()
        if isinstance(cc_result.get("chapters"), list):
            chapters = list(cc_result["chapters"])
        if cc_text:
            return ExtractedVideoTranscript(
                video_id=parsed.video_id,
                canonical_url=parsed.canonical_url,
                title=title,
                transcript=cc_text,
                method="content_core",
                chapters=chapters,
            )

    vl_caller = video_learning_func or (
        lambda target_url, lang: resolve_youtube_captions(target_url, language=lang)
    )
    try:
        resolution = await vl_caller(parsed.canonical_url, language)
        meta = getattr(resolution, "metadata", None) or {}
        if isinstance(meta, dict):
            title = str(meta.get("title") or title).strip()
            if isinstance(meta.get("chapters"), list):
                chapters = list(meta["chapters"])
        cues = getattr(resolution, "cues", None) or []
        formatted = _format_cues(list(cues))
        if formatted:
            return ExtractedVideoTranscript(
                video_id=parsed.video_id,
                canonical_url=parsed.canonical_url,
                title=title,
                transcript=formatted,
                method="video_learning",
                chapters=chapters,
            )
    except Exception as exc:
        logger.debug("video_learning captions unavailable for %s: %s", parsed.video_id, exc)

    if whisper_func is not None:
        whisper_text = (await whisper_func(parsed.video_id, parsed.canonical_url, language)).strip()
    else:
        whisper_text = await asyncio.to_thread(
            _post_rag_whisper_sync,
            video_id=parsed.video_id,
            canonical_url=parsed.canonical_url,
            language=language,
            rag_url=rag_url,
            rag_token=rag_token,
        )

    if not whisper_text:
        raise RuntimeError(f"No transcript available for YouTube video {parsed.video_id}.")

    return ExtractedVideoTranscript(
        video_id=parsed.video_id,
        canonical_url=parsed.canonical_url,
        title=title,
        transcript=whisper_text,
        method="rag_whisper",
        chapters=chapters,
    )
