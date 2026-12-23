"""Multi-speaker podcast profiles (1-4 speakers) via Zone 3a templates + Paradee TTS."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from jinja2 import Environment, FileSystemLoader

from deeptutor.services.voice.adapters.paradee import (
    DEFAULT_PARADEE_BASE_URL,
    DEFAULT_PARADEE_MODEL,
    ParadeeTTSAdapter,
)
from deeptutor.services.voice.base import VoiceProviderError
from deeptutor.services.voice.config import TTSConfig
from deeptutor.utils.json_parser import parse_json_response

if TYPE_CHECKING:
    from deeptutor.capabilities.audio_overview.pipeline import AudioOverviewScript

CompleteFunc = Callable[[str, str], Awaitable[str]]
SynthesizeSegmentFunc = Callable[[str, str], Awaitable[tuple[bytes, str]]]

PARADEE_VOICE_IDS: tuple[str, ...] = ("af_heart", "am_puck", "bf_isabella", "bm_fable")

_PODCAST_TEMPLATE_DIR = (
    Path(__file__).resolve().parents[1] / "_upstream" / "open_notebook" / "prompts" / "podcast"
)


@dataclass(frozen=True, slots=True)
class SpeakerProfile:
    name: str
    voice: str
    backstory: str
    personality: str


DEFAULT_SPEAKER_PRESETS: tuple[SpeakerProfile, ...] = (
    SpeakerProfile(
        name="Host",
        voice="af_heart",
        backstory="Curious science communicator guiding the episode.",
        personality="Warm, probing, asks clarifying questions.",
    ),
    SpeakerProfile(
        name="Analyst",
        voice="am_puck",
        backstory="Domain specialist explaining core mechanisms and evidence.",
        personality="Crisp, analytical, concrete examples.",
    ),
    SpeakerProfile(
        name="Skeptic",
        voice="bf_isabella",
        backstory="Critical reviewer probing assumptions and edge cases.",
        personality="Sharp, inquisitive, constructive.",
    ),
    SpeakerProfile(
        name="Practitioner",
        voice="bm_fable",
        backstory="Applied engineer connecting concepts to real-world workflows.",
        personality="Pragmatic, grounded, synthesis-focused.",
    ),
)


def get_speaker_presets(count: int = 2) -> list[SpeakerProfile]:
    """Return 1 to 4 default Paradee-mapped speaker profiles."""
    if not 1 <= count <= 4:
        raise ValueError(f"Speaker count must be between 1 and 4, got {count}.")
    return list(DEFAULT_SPEAKER_PRESETS[:count])


def resolve_speaker_voice_map(
    profiles: Sequence[SpeakerProfile | dict[str, Any]],
) -> dict[str, str]:
    """Validate 1-4 speaker profiles and return ``{speaker_name: paradee_voice_id}``."""
    if not 1 <= len(profiles) <= 4:
        raise ValueError(f"Expected 1 to 4 speaker profiles, got {len(profiles)}.")

    voice_map: dict[str, str] = {}
    for idx, item in enumerate(profiles):
        if isinstance(item, SpeakerProfile):
            name = item.name.strip()
            voice = item.voice.strip()
        else:
            name = str(item.get("name") or "").strip()
            voice = str(item.get("voice") or "").strip()
        if not name:
            raise ValueError(f"Speaker profile {idx + 1} requires a non-empty name.")
        if name in voice_map:
            raise ValueError(f"Duplicate speaker name: {name!r}")
        if not voice:
            voice = PARADEE_VOICE_IDS[idx % len(PARADEE_VOICE_IDS)]
        if voice not in PARADEE_VOICE_IDS:
            raise ValueError(
                f"Unsupported Paradee voice {voice!r}; expected one of {PARADEE_VOICE_IDS}"
            )
        voice_map[name] = voice
    return voice_map


def _jinja_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(str(_PODCAST_TEMPLATE_DIR)),
        autoescape=False,
    )


def render_podcast_outline_prompt(
    *,
    briefing: str,
    context: str | Sequence[str],
    speakers: Sequence[SpeakerProfile],
    num_segments: int = 3,
    language: str = "English",
    format_instructions: str = "Return valid JSON only.",
) -> str:
    """Render Zone 3a ``prompts/podcast/outline.jinja``."""
    template = _jinja_env().get_template("outline.jinja")
    return template.render(
        briefing=briefing,
        context=context,
        speakers=list(speakers),
        num_segments=num_segments,
        language=language,
        format_instructions=format_instructions,
    )


def render_podcast_transcript_prompt(
    *,
    briefing: str,
    context: str | Sequence[str],
    speakers: Sequence[SpeakerProfile],
    outline: str,
    segment: str,
    transcript: str = "",
    is_final: bool = False,
    turns: int = 4,
    language: str = "English",
    format_instructions: str = "Return valid JSON only.",
) -> str:
    """Render Zone 3a ``prompts/podcast/transcript.jinja``."""
    template = _jinja_env().get_template("transcript.jinja")
    speaker_names = [s.name for s in speakers]
    return template.render(
        briefing=briefing,
        context=context,
        speakers=list(speakers),
        outline=outline,
        segment=segment,
        transcript=transcript,
        is_final=is_final,
        speaker_names=speaker_names,
        turns=turns,
        language=language,
        format_instructions=format_instructions,
    )


def build_multi_speaker_script(
    *,
    title: str,
    speakers: Sequence[SpeakerProfile | dict[str, Any]],
    raw_transcript_payload: str | dict[str, Any],
) -> AudioOverviewScript:
    """Parse Zone 3a transcript JSON and validate with ``AudioOverviewScript``."""
    from deeptutor.capabilities.audio_overview.pipeline import (
        AudioOverviewScript,
        ScriptSegment,
    )

    voice_map = resolve_speaker_voice_map(speakers)
    payload = (
        parse_json_response(raw_transcript_payload, fallback=None)
        if isinstance(raw_transcript_payload, str)
        else raw_transcript_payload
    )
    if not isinstance(payload, dict):
        raise ValueError("Transcript payload must be a JSON object.")

    entries = payload.get("transcript")
    if not isinstance(entries, list):
        entries = payload.get("segments")
    if not isinstance(entries, list) or len(entries) < 2:
        raise ValueError("Podcast transcript must contain at least 2 dialogue entries.")

    segments: list[ScriptSegment] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        speaker = str(entry.get("speaker") or "").strip()
        text = str(entry.get("dialogue") or entry.get("text") or "").strip()
        source_ids = [str(s) for s in (entry.get("source_ids") or []) if str(s).strip()]
        if speaker and text:
            segments.append(ScriptSegment(speaker=speaker, text=text, source_ids=source_ids))

    return AudioOverviewScript(
        title=title.strip() or "Multi-Speaker Podcast",
        speakers=list(voice_map.keys()),
        segments=segments,
    )


async def synthesize_multi_speaker_podcast(
    *,
    script: AudioOverviewScript,
    speakers: Sequence[SpeakerProfile | dict[str, Any]],
    output_dir: Path | str | None = None,
    stem: str = "multi-speaker-podcast",
    paradee_base_url: str = DEFAULT_PARADEE_BASE_URL,
    synthesize_func: SynthesizeSegmentFunc | None = None,
) -> dict[str, Any]:
    """Synthesize each segment of ``script`` through Paradee TTS with offline fallback."""
    voice_map = resolve_speaker_voice_map(speakers)
    adapter = ParadeeTTSAdapter()

    async def _default_synth(text: str, voice: str) -> tuple[bytes, str]:
        cfg = TTSConfig(
            model=DEFAULT_PARADEE_MODEL,
            provider_name="paradee",
            adapter="paradee",
            base_url=paradee_base_url,
            voice=voice,
            response_format="wav",
        )
        return await adapter.synthesize(text, cfg)

    synth = synthesize_func or _default_synth
    parts: list[tuple[bytes, str]] = []
    synthesized_voices: list[str] = []

    for segment in script.segments:
        voice = voice_map.get(segment.speaker)
        if not voice:
            raise ValueError(f"Speaker {segment.speaker!r} has no configured Paradee voice.")
        try:
            audio, content_type = await synth(segment.text, voice)
        except VoiceProviderError as exc:
            return {
                "status": "paradee_offline",
                "title": script.title,
                "speakers": list(voice_map.keys()),
                "voices": voice_map,
                "segment_count": len(script.segments),
                "audio_path": None,
                "error": str(exc),
            }
        parts.append((audio, content_type))
        synthesized_voices.append(voice)

    rendered_path: str | None = None
    if output_dir is not None:
        from deeptutor.capabilities.audio_overview.pipeline import _render_audio

        out_dir = Path(output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        audio_file = _render_audio(parts, out_dir, stem)
        rendered_path = str(audio_file)

    return {
        "status": "synthesized",
        "title": script.title,
        "speakers": list(voice_map.keys()),
        "voices": voice_map,
        "segment_count": len(parts),
        "synthesized_voices": synthesized_voices,
        "audio_path": rendered_path,
    }
