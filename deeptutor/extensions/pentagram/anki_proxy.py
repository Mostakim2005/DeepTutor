"""Server-side AnkiConnect (:8765) proxy, Anki Pentagram Bridge (:8766) client, and lapse pull-back.

Routes flashcard pushes and lapse/leech pull-backs through FastAPI to
``http://127.0.0.1:8765`` and ``http://127.0.0.1:8766`` so DeepTutor never needs
to relax AnkiConnect's browser CORS allowlist. Every pushed card carries a
deterministic ``xref_id``, a ``deeptutor://`` backlink, and Anki-compatible
MathJax ``\\(...\\)`` / ``\\[...\\]`` delimiters.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from typing import Any
import urllib.error
import urllib.request

from pydantic import BaseModel, Field

from deeptutor.extensions.pentagram.registry import get_pentagram_token, get_service_url

logger = logging.getLogger(__name__)

DEFAULT_ANKI_CONNECT_URL = "http://127.0.0.1:8765"
DEFAULT_ANKI_BRIDGE_URL = "http://127.0.0.1:8766"
ANKI_CONNECT_VERSION = 6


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


class AnkiSyncLapsesRequest(BaseModel):
    path_id: str | None = None
    min_lapses: int = 1
    include_leeches: bool = True
    flush_bridge: bool = True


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
        front = (
            normalize_anki_mathjax(str(card.get("front") or ""))
            .replace("\t", " ")
            .replace("\n", "<br>")
        )
        back = (
            normalize_anki_mathjax(str(card.get("back") or ""))
            .replace("\t", " ")
            .replace("\n", "<br>")
        )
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
        resolved = (
            url
            or get_service_url("ankiConnect", DEFAULT_ANKI_CONNECT_URL)
            or DEFAULT_ANKI_CONNECT_URL
        )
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

    async def fetch_lapsed_cards(
        self,
        *,
        min_lapses: int = 1,
        include_leeches: bool = True,
        query: str | None = None,
    ) -> dict[str, Any]:
        """Pull lapsed / leech DeepTutor-tagged cards from AnkiConnect (:8765)."""
        search_query = query or "(tag:deeptutor OR tag:DeepTutor OR tag:xref::*)"
        try:
            note_ids = await asyncio.to_thread(
                self.invoke_sync, "findNotes", {"query": search_query}
            )
            if not isinstance(note_ids, list) or not note_ids:
                return {"reachable": True, "cards": [], "error": None}
            notes_info = await asyncio.to_thread(self.invoke_sync, "notesInfo", {"notes": note_ids})
            card_ids: list[int] = []
            for note in notes_info if isinstance(notes_info, list) else []:
                for cid in note.get("cards") or []:
                    if isinstance(cid, int):
                        card_ids.append(cid)
            cards_info = (
                await asyncio.to_thread(self.invoke_sync, "cardsInfo", {"cards": card_ids})
                if card_ids
                else []
            )
        except ConnectionError as exc:
            return {"reachable": False, "cards": [], "error": str(exc)}
        except Exception as exc:
            return {"reachable": True, "cards": [], "error": str(exc)}

        cards_by_id: dict[int, dict[str, Any]] = {}
        for card in cards_info if isinstance(cards_info, list) else []:
            if isinstance(card, dict) and isinstance(card.get("cardId"), int):
                cards_by_id[card["cardId"]] = card

        lapsed: list[dict[str, Any]] = []
        for note in notes_info if isinstance(notes_info, list) else []:
            if not isinstance(note, dict):
                continue
            note_id = int(note.get("noteId") or 0)
            tags = [str(t).strip() for t in (note.get("tags") or []) if str(t).strip()]
            is_leech = any(t.lower() == "leech" for t in tags)
            max_lapses = 0
            best_reps = 0
            deck_name = ""
            for cid in note.get("cards") or []:
                cinfo = cards_by_id.get(cid)
                if not cinfo:
                    continue
                lapses = int(cinfo.get("lapses") or 0)
                if lapses >= max_lapses:
                    max_lapses = lapses
                    best_reps = int(cinfo.get("reps") or 0)
                    deck_name = str(cinfo.get("deckName") or "")

            if max_lapses < max(0, int(min_lapses)) and not (include_leeches and is_leech):
                continue

            xref_id = ""
            kp_id = ""
            for tag in tags:
                low = tag.lower()
                if low.startswith("xref::") and not xref_id:
                    xref_id = tag[6:].strip()
                elif low.startswith("kp::") and not kp_id:
                    kp_id = tag[4:].strip()

            fields = note.get("fields") or {}
            pe_raw = ""
            if isinstance(fields, dict):
                pe_field = fields.get("PE_Meta")
                if isinstance(pe_field, dict):
                    pe_raw = str(pe_field.get("value") or "")
                elif isinstance(pe_field, str):
                    pe_raw = pe_field
            if pe_raw and not xref_id:
                cleaned = re.sub(r"<[^>]+>", "", pe_raw).strip()
                try:
                    pe_obj = json.loads(cleaned)
                    if isinstance(pe_obj, dict):
                        xref_id = str(pe_obj.get("xrefId") or "").strip()
                        if not kp_id:
                            kp_id = str(
                                pe_obj.get("kpId") or pe_obj.get("knowledgePointId") or ""
                            ).strip()
                except ValueError:
                    pass

            if not kp_id and xref_id:
                match = re.search(r":kp:([A-Za-z0-9._-]+)", xref_id)
                if match:
                    kp_id = match.group(1)

            lapsed.append(
                {
                    "note_id": note_id,
                    "xref_id": xref_id,
                    "knowledge_point_id": kp_id,
                    "lapses": max_lapses,
                    "reps": best_reps,
                    "is_leech": is_leech,
                    "deck_name": deck_name,
                    "tags": tags,
                    "deep_link": f"anki://note/{note_id}" if note_id else "",
                }
            )
        return {"reachable": True, "cards": lapsed, "error": None}


class AnkiPentagramBridgeClient:
    """Pure-stdlib loopback HTTP client for Anki Pentagram Bridge (``127.0.0.1:8766``)."""

    def __init__(
        self, url: str | None = None, *, token: str | None = None, timeout_s: float = 2.0
    ) -> None:
        resolved = (
            url
            or get_service_url("ankiPentagramBridge", DEFAULT_ANKI_BRIDGE_URL)
            or DEFAULT_ANKI_BRIDGE_URL
        )
        self.url = resolved.rstrip("/")
        self.token = (
            token
            if token is not None
            else (get_pentagram_token("ankiPentagramBridge") or get_pentagram_token("deepTutor"))
        )
        self.timeout_s = timeout_s

    def _headers(self, *, content_type: str | None = None) -> dict[str, str]:
        headers = {"Accept": "application/json", "X-Pentagram-Client": "deepTutor"}
        if content_type:
            headers["Content-Type"] = content_type
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
            headers["X-Local-Token"] = self.token
        return headers

    def _request_sync(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"{self.url}{path}",
            data=data,
            headers=self._headers(content_type="application/json" if data is not None else None),
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.strip() else {}
                return parsed if isinstance(parsed, dict) else {"ok": True, "data": parsed}
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError) as exc:
            raise ConnectionError(
                f"Anki Pentagram Bridge unreachable at {self.url}{path}: {exc}"
            ) from exc

    async def health(self) -> dict[str, Any]:
        try:
            res = await asyncio.to_thread(self._request_sync, "GET", "/health")
            return {"reachable": True, "url": self.url, "bridge": res, "error": None}
        except Exception as exc:
            return {"reachable": False, "url": self.url, "bridge": None, "error": str(exc)}

    async def flush_queue(self) -> dict[str, Any]:
        try:
            res = await asyncio.to_thread(self._request_sync, "POST", "/v1/queue/flush")
            return {"flushed": True, "result": res, "error": None}
        except Exception as exc:
            return {"flushed": False, "result": None, "error": str(exc)}

    async def open_note(self, note_id: int) -> dict[str, Any]:
        return await asyncio.to_thread(
            self._request_sync, "POST", "/v1/open-note", {"noteId": int(note_id)}
        )


def _match_kp_in_progress(card: dict[str, Any], progress: Any) -> tuple[str, str] | None:
    """Return ``(module_id, kp_id)`` when *card* maps to a KnowledgePoint in *progress*."""
    hint = str(card.get("knowledge_point_id") or "").strip()
    xref = str(card.get("xref_id") or "").strip()
    for module in getattr(progress, "modules", ()):
        for kp in getattr(module, "knowledge_points", ()):
            if hint and kp.id == hint:
                return module.id, kp.id
            if xref and kp.id and kp.id in xref:
                return module.id, kp.id
    return None


async def sync_anki_lapses(
    *,
    anki_client: AnkiConnectClient | None = None,
    bridge_client: AnkiPentagramBridgeClient | None = None,
    learning_store: Any = None,
    path_id: str | None = None,
    min_lapses: int = 1,
    include_leeches: bool = True,
    flush_bridge: bool = True,
) -> dict[str, Any]:
    """Flush ``:8766`` queue (best-effort), fetch lapsed/leech cards, and emit gap evidence."""
    bridge_res: dict[str, Any] = {"flushed": False, "result": None, "error": None}
    if flush_bridge:
        bridge = bridge_client or AnkiPentagramBridgeClient()
        bridge_res = await bridge.flush_queue()

    client = anki_client or AnkiConnectClient()
    fetched = await client.fetch_lapsed_cards(
        min_lapses=min_lapses,
        include_leeches=include_leeches,
    )
    lapsed_cards: list[dict[str, Any]] = fetched.get("cards") or []

    evidence_added = 0
    gap_concepts: list[str] = []
    if learning_store is not None and lapsed_cards:
        from deeptutor.learning.models import (
            ErrorRecord,
            ErrorType,
            LearningEvidence,
            RepetitionState,
            ReviewTask,
        )

        target_paths = [path_id] if path_id else list(learning_store.list_all())
        now = time.time()
        for pid in target_paths:
            try:
                with learning_store.transaction(pid) as tx:
                    progress = tx.progress
                    existing_ev = {
                        ev.evidence_id for ev in progress.learning_evidence if ev.evidence_id
                    }
                    existing_err_keys = {
                        (err.question_id, err.knowledge_point_id)
                        for err in progress.error_records
                        if err.status in {"active", "retrying"}
                    }
                    changed_here = False
                    for card in lapsed_cards:
                        matched = _match_kp_in_progress(card, progress)
                        if matched is None:
                            continue
                        mod_id, kp_id = matched
                        note_id = int(card.get("note_id") or 0)
                        lapses = int(card.get("lapses") or 0)
                        is_leech = bool(card.get("is_leech"))
                        ev_id = f"anki-lapse:{note_id}:{lapses}"
                        q_id = f"anki-note-{note_id}"

                        if ev_id not in existing_ev:
                            progress.learning_evidence.append(
                                LearningEvidence(
                                    evidence_id=ev_id,
                                    question_id=q_id,
                                    knowledge_point_id=kp_id,
                                    timestamp=now,
                                    source="anki_lapse",
                                    assessment_type="review",
                                    result="incorrect",
                                    quality=0.05 if is_leech else 0.15,
                                    feedback=(
                                        f"Anki {'leech' if is_leech else 'lapse'} pulled back "
                                        f"(note_id={note_id}, lapses={lapses}, xref={card.get('xref_id') or '-'})"
                                    ),
                                )
                            )
                            existing_ev.add(ev_id)
                            evidence_added += 1
                            changed_here = True

                        if (q_id, kp_id) not in existing_err_keys:
                            progress.error_records.append(
                                ErrorRecord(
                                    id=f"err-anki-{note_id}-{kp_id}",
                                    question_id=q_id,
                                    knowledge_point_id=kp_id,
                                    module_id=mod_id,
                                    error_type=ErrorType.KNOWLEDGE_STRUCTURAL,
                                    self_attribution="",
                                    ai_confirmation=f"Flagged as gap from Anki ({'leech' if is_leech else f'{lapses} lapses'}).",
                                    status="active",
                                    created_at=now,
                                )
                            )
                            existing_err_keys.add((q_id, kp_id))
                            changed_here = True

                        reason = "anki_leech" if is_leech else "anki_lapse"
                        progress.stage_failure_notes[kp_id] = f"gap:{reason}:{note_id}"
                        if kp_id not in gap_concepts:
                            gap_concepts.append(kp_id)

                        existing_task = next(
                            (t for t in progress.review_queue if t.knowledge_point_id == kp_id),
                            None,
                        )
                        if existing_task is not None:
                            existing_task.due_at = min(existing_task.due_at, now)
                            existing_task.reason = reason
                            existing_task.evidence_source = "anki_lapse"
                            existing_task.evidence_id = ev_id
                            existing_task.priority = max(
                                existing_task.priority, 10 if is_leech else 7
                            )
                        else:
                            rep = progress.repetition_states.get(kp_id) or RepetitionState(
                                next_review_at=now,
                                lapse_count=max(1, lapses),
                            )
                            kp_type = progress.knowledge_types.get(kp_id)
                            if kp_type is None:
                                from deeptutor.learning.models import KnowledgeType

                                kp_type = KnowledgeType.CONCEPT
                            progress.review_queue.append(
                                ReviewTask(
                                    id=f"rev-anki-{note_id}-{kp_id}",
                                    knowledge_point_id=kp_id,
                                    knowledge_type=kp_type,
                                    due_at=now,
                                    priority=10 if is_leech else 7,
                                    state=rep,
                                    forgetting_risk=0.9 if is_leech else 0.75,
                                    reason=reason,
                                    evidence_source="anki_lapse",
                                    evidence_id=ev_id,
                                )
                            )
                        changed_here = True

                    if changed_here:
                        tx.emit(
                            "anki.lapses_synced",
                            {"count": evidence_added, "gap_concepts": gap_concepts},
                        )
            except KeyError:
                logger.debug("Learning path %r not found during Anki lapse sync.", pid)

    return {
        "anki_reachable": bool(fetched.get("reachable")),
        "anki_error": fetched.get("error"),
        "bridge_flushed": bool(bridge_res.get("flushed")),
        "bridge_error": bridge_res.get("error"),
        "lapsed_count": len(lapsed_cards),
        "lapsed_cards": lapsed_cards,
        "evidence_added": evidence_added,
        "gap_concepts": gap_concepts,
    }


def mount_pentagram_anki_routes(app: Any) -> bool:
    """Mount ``/api/anki/{status,bridge-status,push,practice-bank,sync-lapses}``."""
    from fastapi import APIRouter

    router = APIRouter(prefix="/api/anki", tags=["pentagram-anki"])

    @router.get("/status")
    async def anki_status() -> dict[str, Any]:
        return await AnkiConnectClient().status()

    @router.get("/bridge-status")
    async def anki_bridge_status() -> dict[str, Any]:
        return await AnkiPentagramBridgeClient().health()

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

    @router.post("/sync-lapses")
    async def anki_sync_lapses(request: AnkiSyncLapsesRequest) -> dict[str, Any]:
        from deeptutor.learning.storage import LearningStore

        return await sync_anki_lapses(
            learning_store=LearningStore(),
            path_id=request.path_id,
            min_lapses=request.min_lapses,
            include_leeches=request.include_leeches,
            flush_bridge=request.flush_bridge,
        )

    app.include_router(router)
    logger.info("Pentagram AnkiConnect proxy routes mounted at /api/anki/*")
    return True
