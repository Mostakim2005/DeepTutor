"""Server-side AnkiConnect (:8765) proxy, MathJax normalizer, and Practice Engine export.

Routes flashcard pushes through FastAPI to ``http://127.0.0.1:8765`` so
DeepTutor never needs to relax AnkiConnect's browser CORS allowlist. Every
pushed card carries a deterministic ``xref_id``, a ``deeptutor://`` backlink,
and Anki-compatible MathJax ``\\(...\\)`` / ``\\[...\\]`` delimiters.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from typing import Any
import urllib.error
import urllib.request

from deeptutor.extensions.pentagram.registry import get_service_url

logger = logging.getLogger(__name__)

DEFAULT_ANKI_CONNECT_URL = "http://127.0.0.1:8765"
ANKI_CONNECT_VERSION = 6

_DISPLAY_MATH_RE = re.compile(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$", re.DOTALL)
_INLINE_MATH_RE = re.compile(r"(?<!\\)\$(?!\$)(.+?)(?<!\\)\$")


def normalize_anki_mathjax(text: str) -> str:
    """Convert ``$$...$$`` / ``$...$`` into Anki MathJax ``\\[...\\]`` / ``\\(...\\)`` idempotently."""
    if not text:
        return ""
    out = _DISPLAY_MATH_RE.sub(lambda m: f"\\[{m.group(1)}\\]", text)
    out = _INLINE_MATH_RE.sub(lambda m: f"\\({m.group(1)}\\)", out)
    return out


def build_xref_id(source_kind: str, source_id: str, index: int, front: str = "") -> str:
    """Build a deterministic Pentagram ``xref_id`` for a DeepTutor flashcard."""
    kind = re.sub(r"[^a-z0-9_-]", "", (source_kind or "quiz").lower()) or "quiz"
    clean_id = re.sub(r"[^A-Za-z0-9._:-]", "_", (source_id or "").strip())
    if not clean_id:
        clean_id = hashlib.sha256(front.encode("utf-8")).hexdigest()[:12]
    return f"deeptutor:{kind}:{clean_id}#c{index}"


def build_deeptutor_backlink(source_kind: str, source_id: str) -> str:
    """Build a ``deeptutor://<kind>/<id>`` deep link for cross-app navigation."""
    kind = "note" if (source_kind or "").lower() in {"note", "notes"} else "quiz"
    clean_id = (source_id or "").strip().strip("/")
    return f"deeptutor://{kind}/{clean_id}" if clean_id else f"deeptutor://{kind}"


def render_offline_anki_tsv(cards: list[dict[str, Any]]) -> str:
    """Render an offline tab-separated Anki import fallback when Anki is closed."""
    lines = ["#separator:tab", "#html:true", "#tags column:3"]
    for card in cards:
        front = normalize_anki_mathjax(str(card.get("front") or "")).replace("\t", " ").replace("\n", "<br>")
        back = normalize_anki_mathjax(str(card.get("back") or "")).replace("\t", " ").replace("\n", "<br>")
        tags = " ".join(str(t).strip() for t in (card.get("tags") or []) if str(t).strip())
        lines.append(f"{front}\t{back}\t{tags}")
    return "\n".join(lines) + "\n"


def export_practice_engine_bank(
    cards: list[dict[str, Any]],
    *,
    deck_name: str = "DeepTutor",
    source_kind: str = "quiz",
    source_id: str = "",
) -> dict[str, Any]:
    """Build a Pentagram Practice Engine JSON bank with ``xref_id`` and ``deeptutor://`` links."""
    backlink = build_deeptutor_backlink(source_kind, source_id)
    items: list[dict[str, Any]] = []
    for idx, card in enumerate(cards, start=1):
        front = str(card.get("front") or "").strip()
        back = str(card.get("back") or "").strip()
        if not front:
            continue
        xref_id = str(card.get("xref_id") or "").strip() or build_xref_id(
            source_kind, source_id, idx, front
        )
        items.append(
            {
                "xref_id": xref_id,
                "deep_link": str(card.get("deep_link") or backlink),
                "front": normalize_anki_mathjax(front),
                "back": normalize_anki_mathjax(back),
                "tags": list(card.get("tags") or ["deeptutor"]),
            }
        )
    return {
        "schemaVersion": 1,
        "deck": deck_name,
        "source_kind": source_kind,
        "source_id": source_id,
        "deep_link": backlink,
        "count": len(items),
        "cards": items,
    }


class AnkiConnectClient:
    """Pure-stdlib JSON-RPC client for local AnkiConnect (``127.0.0.1:8765``)."""

    def __init__(self, url: str | None = None, *, timeout_s: float = 4.0) -> None:
        resolved = (url or get_service_url("ankiConnect", DEFAULT_ANKI_CONNECT_URL) or DEFAULT_ANKI_CONNECT_URL)
        self.url = resolved.rstrip("/")
        self.timeout_s = timeout_s

    def invoke_sync(self, action: str, params: dict[str, Any] | None = None) -> Any:
        payload: dict[str, Any] = {"action": action, "version": ANKI_CONNECT_VERSION}
        if params is not None:
            payload["params"] = params

        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as exc:
            raise ConnectionError(f"AnkiConnect unreachable at {self.url}: {exc}") from exc

        data = json.loads(raw) if raw.strip() else {}
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(f"AnkiConnect error ({action}): {data['error']}")
        return data.get("result") if isinstance(data, dict) else data

    async def status(self) -> dict[str, Any]:
        try:
            version = await asyncio.to_thread(self.invoke_sync, "version")
            return {"reachable": True, "version": version, "url": self.url, "error": None}
        except Exception as exc:
            return {"reachable": False, "version": None, "url": self.url, "error": str(exc)}

    async def push_cards(
        self,
        *,
        deck_name: str,
        cards: list[dict[str, Any]],
        model_name: str = "Basic",
        source_kind: str = "quiz",
        source_id: str = "",
        extra_tags: list[str] | None = None,
    ) -> dict[str, Any]:
        backlink = build_deeptutor_backlink(source_kind, source_id)
        notes: list[dict[str, Any]] = []
        enriched_cards: list[dict[str, Any]] = []

        for idx, card in enumerate(cards, start=1):
            front_raw = str(card.get("front") or "").strip()
            back_raw = str(card.get("back") or "").strip()
            if not front_raw:
                continue
            xref_id = str(card.get("xref_id") or "").strip() or build_xref_id(
                source_kind, source_id, idx, front_raw
            )
            front = normalize_anki_mathjax(front_raw)
            back = normalize_anki_mathjax(back_raw)
            back_with_link = (
                f'{back}<br><hr><small><a href="{backlink}">Open in DeepTutor</a> '
                f"({xref_id})</small>"
            )
            tags = list(
                dict.fromkeys(
                    [
                        "deeptutor",
                        f"xref::{xref_id}",
                        *(str(t).strip() for t in (card.get("tags") or []) if str(t).strip()),
                        *(str(t).strip() for t in (extra_tags or []) if str(t).strip()),
                    ]
                )
            )
            notes.append(
                {
                    "deckName": deck_name,
                    "modelName": model_name,
                    "fields": {"Front": front, "Back": back_with_link},
                    "options": {"allowDuplicate": False},
                    "tags": tags,
                }
            )
            enriched_cards.append({"front": front, "back": back_with_link, "tags": tags})

        if not notes:
            return {"pushed": 0, "duplicates": 0, "note_ids": [], "offline_tsv": ""}

        try:
            await asyncio.to_thread(self.invoke_sync, "createDeck", {"deck": deck_name})
            result = await asyncio.to_thread(self.invoke_sync, "addNotes", {"notes": notes})
        except ConnectionError as exc:
            return {
                "pushed": 0,
                "duplicates": 0,
                "note_ids": [],
                "error": str(exc),
                "offline_tsv": render_offline_anki_tsv(enriched_cards),
            }

        ids = result if isinstance(result, list) else []
        pushed = sum(1 for item in ids if item is not None)
        duplicates = len(ids) - pushed
        return {
            "pushed": pushed,
            "duplicates": duplicates,
            "note_ids": ids,
            "deck": deck_name,
            "deep_link": backlink,
            "error": None,
        }


def mount_pentagram_anki_routes(app: Any) -> bool:
    """Mount ``/api/anki/status``, ``/api/anki/push``, and ``/api/anki/practice-bank``."""
    from fastapi import APIRouter
    from pydantic import BaseModel, Field

    router = APIRouter(prefix="/api/anki", tags=["pentagram-anki"])

    class AnkiCardInput(BaseModel):
        front: str
        back: str = ""
        tags: list[str] = Field(default_factory=list)
        xref_id: str = ""

    class AnkiPushRequest(BaseModel):
        deck_name: str = "DeepTutor"
        model_name: str = "Basic"
        source_kind: str = "quiz"
        source_id: str = ""
        tags: list[str] = Field(default_factory=list)
        cards: list[AnkiCardInput] = Field(default_factory=list)

    @router.get("/status")
    async def anki_status() -> dict[str, Any]:
        return await AnkiConnectClient().status()

    @router.post("/push")
    async def anki_push(request: AnkiPushRequest) -> dict[str, Any]:
        return await AnkiConnectClient().push_cards(
            deck_name=request.deck_name,
            model_name=request.model_name,
            source_kind=request.source_kind,
            source_id=request.source_id,
            extra_tags=request.tags,
            cards=[c.model_dump() for c in request.cards],
        )

    @router.post("/practice-bank")
    async def practice_bank_export(request: AnkiPushRequest) -> dict[str, Any]:
        return export_practice_engine_bank(
            [c.model_dump() for c in request.cards],
            deck_name=request.deck_name,
            source_kind=request.source_kind,
            source_id=request.source_id,
        )

    app.include_router(router)
    logger.info("Pentagram AnkiConnect proxy routes mounted at /api/anki/*")
    return True
