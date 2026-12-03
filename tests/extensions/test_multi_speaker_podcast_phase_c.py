"""Phase C tests: Multi-speaker (1-4 speakers) podcast profiles, Zone 3a Jinja rendering, and Paradee TTS."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
import wave

from deeptutor.extensions.transformations.podcast_profiles import (
    PARADEE_VOICE_IDS,
    SpeakerProfile,
    build_multi_speaker_script,
    get_speaker_presets,
    render_podcast_outline_prompt,
    render_podcast_transcript_prompt,
    resolve_speaker_voice_map,
    synthesize_multi_speaker_podcast,
)
from deeptutor.services.voice.base import VoiceProviderError


def _make_wav_bytes(frames: int = 800) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


def test_speaker_presets_and_validation_for_1_to_4_speakers() -> None:
    for count in (1, 2, 3, 4):
        presets = get_speaker_presets(count)
        assert len(presets) == count
        voice_map = resolve_speaker_voice_map(presets)
        assert len(voice_map) == count
        for voice in voice_map.values():
            assert voice in PARADEE_VOICE_IDS

    try:
        get_speaker_presets(5)
        raise AssertionError("Expected ValueError for 5 speakers")
    except ValueError:
        pass

    try:
        resolve_speaker_voice_map(
            [SpeakerProfile("Host", "unknown_voice", "Bio", "Style")]
        )
        raise AssertionError("Expected ValueError for unsupported Paradee voice")
    except ValueError:
        pass


def test_zone3_podcast_templates_and_script_validation() -> None:
    speakers = get_speaker_presets(3)
    outline_prompt = render_podcast_outline_prompt(
        briefing="Explain attention mechanisms.",
        context="Self-attention computes query-key dot products.",
        speakers=speakers,
        num_segments=3,
    )
    assert "Host" in outline_prompt
    assert "Analyst" in outline_prompt
    assert "Skeptic" in outline_prompt

    transcript_prompt = render_podcast_transcript_prompt(
        briefing="Explain attention mechanisms.",
        context="Self-attention computes query-key dot products.",
        speakers=speakers,
        outline='{"segments": [{"name": "Intro", "description": "Setup", "size": "short"}]}',
        segment="Intro",
        turns=3,
        is_final=True,
    )
    assert "Host, Analyst, Skeptic" in transcript_prompt

    raw_json = json.dumps(
        {
            "transcript": [
                {"speaker": "Host", "dialogue": "Welcome to the episode."},
                {"speaker": "Analyst", "dialogue": "Attention weights tokens dynamically."},
                {"speaker": "Skeptic", "dialogue": "What about quadratic memory cost?"},
            ]
        }
    )
    script = build_multi_speaker_script(
        title="Attention Deep Dive",
        speakers=speakers,
        raw_transcript_payload=raw_json,
    )
    assert script.speakers == ["Host", "Analyst", "Skeptic"]
    assert len(script.segments) == 3


def test_multi_speaker_paradee_synthesis_and_offline_fallback(tmp_path: Path) -> None:
    speakers = get_speaker_presets(4)
    script = build_multi_speaker_script(
        title="Four-Voice Panel",
        speakers=speakers,
        raw_transcript_payload={
            "transcript": [
                {"speaker": "Host", "dialogue": "Line 1."},
                {"speaker": "Analyst", "dialogue": "Line 2."},
                {"speaker": "Skeptic", "dialogue": "Line 3."},
                {"speaker": "Practitioner", "dialogue": "Line 4."},
            ]
        },
    )

    wav_sample = _make_wav_bytes()

    async def fake_synth(_text: str, _voice: str) -> tuple[bytes, str]:
        return wav_sample, "audio/wav"

    res = asyncio.run(
        synthesize_multi_speaker_podcast(
            script=script,
            speakers=speakers,
            output_dir=tmp_path,
            stem="panel",
            synthesize_func=fake_synth,
        )
    )
    assert res["status"] == "synthesized"
    assert res["synthesized_voices"] == ["af_heart", "am_puck", "bf_isabella", "bm_fable"]
    assert res["audio_path"] is not None
    assert Path(res["audio_path"]).is_file()

    async def offline_synth(_text: str, _voice: str) -> tuple[bytes, str]:
        raise VoiceProviderError("Paradee TTS is not reachable")

    offline_res = asyncio.run(
        synthesize_multi_speaker_podcast(
            script=script,
            speakers=speakers,
            synthesize_func=offline_synth,
        )
    )
    assert offline_res["status"] == "paradee_offline"
    assert offline_res["audio_path"] is None
