"""The trip assistant: one conversation for guests and signed-in travelers, streamed step by step."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.guards import require_user
from app.api.permissions import P
from app.api.streaming import TripEventStream
from app.core.client_ip import client_ip
from app.core.config import settings
from app.db.session import get_db
from app.models.entities import User
from app.models.trip_entities import AssistantRun
from app.services.assistant import pipeline, saving, voice
from app.services.integration_config import configured_voice_mode
from app.services.assistant.brief import Brief, Edits
from app.services.assistant.llm import AssistantError, connect
from app.services.assistant.runs import Run, guest_key
from app.services.trip import store
from app.services.trip.domain import Draft
from app.services.trip.rules import InvalidDraft

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class Transcript(BaseModel):
    text: str


class SpeechIn(BaseModel):
    text: str = Field(min_length=1, max_length=420, pattern=r"^[^\[\]<>\x00-\x1f]+$")
    voice: Literal["gentle", "classic"] = "gentle"


async def _speech_job(fn, *args):
    try:
        return await run_in_threadpool(voice.process, fn, *args)
    except voice.VoiceBusy:
        raise HTTPException(429, "Speech service busy") from None
    except voice.VoiceUnavailable:
        raise HTTPException(503, "Local speech unavailable") from None


@router.post("/transcribe", response_model=Transcript, openapi_extra={"requestBody": {
    "required": True, "description": "Mono signed PCM16 little endian, 16 kHz, up to 20 seconds.",
    "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
}})
async def transcribe(request: Request, response: Response, language: Literal["vi", "en"],
                     db: Session = Depends(get_db),
                     _: User | None = Depends(require_user(P.TRIP_USE, optional=True))) -> Transcript:
    """Transcribe one utterance on the API host without submitting a chat message."""
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise HTTPException(415, "Expected PCM audio")
    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > voice.MAX_AUDIO:
            raise HTTPException(413, "Audio too long")
        audio.extend(chunk)
    if len(audio) < 6400 or len(audio) % 2:
        raise HTTPException(422, "Invalid audio length")
    response.headers["Cache-Control"] = "no-store"
    mode = await run_in_threadpool(configured_voice_mode, db, language)
    response.headers["X-Speech-Model"] = voice.MODELS[mode]
    return Transcript(text=await _speech_job(voice.transcribe, bytes(audio), language, mode))


class SpeechAudio(Response):
    media_type = "audio/wav"


@router.post("/speech", response_class=SpeechAudio)
async def speak_vietnamese(body: SpeechIn, _: User | None = Depends(require_user(P.TRIP_USE, optional=True))):
    """Read a short Vietnamese response locally."""
    if not body.text.strip():
        raise HTTPException(422, "Empty speech")
    audio = await _speech_job(voice.speak_vi, body.text, body.voice)
    return SpeechAudio(audio, headers={"Cache-Control": "no-store"})


class Line(BaseModel):
    role: Literal["user", "ai"]
    text: str = Field(min_length=1, max_length=2000)


def _bounded(draft: Draft | None) -> Draft | None:
    """The itinerary comes from the browser: keep it to the size a real one has."""
    if draft and (not 1 <= len(draft.days) <= 7 or any(len(day.stops) > 12 for day in draft.days) or len(draft.summary) > 1000
                  or any(len(stop.reason) > 600 for day in draft.days for stop in day.stops)):
        raise ValueError("Itinerary too large")
    return draft


class Pending(BaseModel):
    """The whole-trip change shown for confirmation, sent back so that "ok" means something."""

    text: str = Field(max_length=1000)
    message: str = Field(min_length=1, max_length=2000)
    changes: dict = Field(default={}, max_length=20)

    @field_validator("changes")
    @classmethod
    def small(cls, value: dict) -> dict:
        if len(json.dumps(value)) > 2000:
            raise ValueError("Too large")
        return value


class TurnIn(BaseModel):
    action: Literal["message", "replan", "edit", "redo_day", "stay"] = "message"
    message: str = Field(default="", max_length=2000)
    trip_id: int | None = None
    # What is on screen and not saved yet. A saved trip is read from the database instead.
    conversation: list[Line] = Field(default=[], max_length=60)
    brief: Brief | None = None
    draft: Draft | None = None
    pending: Pending | None = None
    facts: Edits | None = None
    day: int = Field(default=0, ge=0, le=6)
    stay: int | Literal["other", "none"] = "other"
    language: Literal["vi", "en"] = "vi"

    _size = field_validator("draft")(_bounded)

    @field_validator("message")
    @classmethod
    def trimmed(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def complete(self):
        if self.action in ("message", "replan") and not self.message:
            raise ValueError("Message is empty")
        if self.action == "edit" and self.facts is None:
            raise ValueError("Nothing to change")
        if self.draft and not self.brief:
            raise ValueError("An unsaved itinerary needs its brief")
        return self


class ChoiceIn(BaseModel):
    trip_id: int | None = None
    brief: Brief
    draft: Draft
    conversation: list[Line] = Field(default=[], max_length=60)

    _size = field_validator("draft")(_bounded)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.post("/messages", response_class=TripEventStream)
def send(body: TurnIn, request: Request, db: Session = Depends(get_db), user: User | None = Depends(require_user(P.TRIP_USE, optional=True))):
    if user is None and body.trip_id is not None:
        raise HTTPException(401, "Đăng nhập để mở chuyến đã lưu.")
    row = store.trip_row(db, user.id, body.trip_id) if user and body.trip_id is not None else None
    if body.trip_id is not None and row is None:
        raise HTTPException(404, "Không tìm thấy chuyến đi")
    guest = None if user else guest_key(client_ip(request, settings.trusted_proxy_ips))
    user_id = user.id if user else None

    def events() -> Iterator[str]:
        run = None
        status = "stopped"  # the visitor closed the page before the end
        try:
            run = Run(db, user_id=user_id, guest=guest, trip_id=row.id if row else None, message=body.message or body.action)
            yield _sse({"type": "run", "id": run.id})
            for event in run.follow(_events(run)):
                yield _sse(event)
            status = "done"
        except Exception as error:
            db.rollback()
            status = "failed"
            failed = pipeline.failure(error)
            if run:
                run.events.append(failed | {"at_ms": run.elapsed})
            yield _sse(failed)
        finally:
            if run:
                run.finish(status)
        yield _sse({"type": "done"})

    def _events(run: Run) -> Iterator[dict]:
        run.model = model = connect(db) if body.action != "stay" else None  # changing the hotel asks no model
        turn = pipeline.Turn(db=db, model=model, message=body.message, language=body.language, planning=run.planning, pending=body.pending.model_dump() if body.pending else None,
                             history=[line.text for line in body.conversation if line.role == "user"][-saving.HISTORY:], brief=body.brief, draft=body.draft)
        saved = row is not None and body.draft is None  # a draft sent along with a saved trip is a preview of its next version
        if row is not None:
            trip, brief, draft = saving.opened(db, row)
            turn.history = list(row.user_messages or [])[-saving.HISTORY:]
            if saved:
                turn.trip, turn.brief, turn.draft = trip, brief, draft
        if turn.brief is None and body.action in ("edit", "redo_day", "stay"):
            raise AssistantError("no_brief", "Chuyến này lập từ bản cũ. Bạn nhắn điều muốn đổi để mình lập lại nhé.", "This trip was made with an older version. Send me what you want to change and I will plan it again.")
        if turn.draft is None and guest and not run.may_plan():
            run.planning()  # raises: the next step would cost a model call for nothing
        steps = {"message": lambda: pipeline.message(turn), "replan": lambda: pipeline.replan(turn), "edit": lambda: pipeline.edit(turn, body.facts),
                 "redo_day": lambda: pipeline.redo_day(turn, body.day), "stay": lambda: pipeline.change_stay(turn, body.stay)}[body.action]()
        return saving.keep(db, row, body.message, steps) if saved else steps

    # The request's session stays open until the stream ends. No-buffering keeps proxies from holding the steps back.
    return TripEventStream(events())


@router.post("/trips")
def choose(body: ChoiceIn, db: Session = Depends(get_db), user: User = Depends(require_user(P.TRIP_USE))):
    """Save the chosen itinerary: a new trip, the next version of an open one, or one made before signing in."""
    row = store.trip_row(db, user.id, body.trip_id) if body.trip_id is not None else None
    if body.trip_id is not None and row is None:
        raise HTTPException(404, "Không tìm thấy chuyến đi")
    try:
        return saving.choose(db, user.id, row, body.brief, body.draft, [(line.role, line.text) for line in body.conversation])
    except InvalidDraft as error:
        db.rollback()
        raise HTTPException(422, str(error)) from None


@router.get("/runs")
def runs(db: Session = Depends(get_db), _: User = Depends(require_user(P.ADMIN_AI_TOOLS)), status: Literal["running", "done", "failed", "stopped"] | None = None,
         before: str | None = Query(default=None, max_length=36), limit: int = Query(default=30, ge=1, le=100)):
    query = select(AssistantRun).order_by(AssistantRun.created_at.desc(), AssistantRun.id.desc()).limit(limit)
    if status:
        query = query.where(AssistantRun.status == status)
    if before and (last := db.get(AssistantRun, before)):
        query = query.where(AssistantRun.created_at < last.created_at)
    return [_summary(run) for run in db.scalars(query)]


@router.get("/runs/{run_id}")
def run_detail(run_id: str, db: Session = Depends(get_db), _: User = Depends(require_user(P.ADMIN_AI_TOOLS))):
    run = db.get(AssistantRun, run_id)
    if run is None:
        raise HTTPException(404, "Không tìm thấy lượt này")
    return {**_summary(run), "steps": run.steps}


def _summary(run: AssistantRun) -> dict:
    return {"id": run.id, "kind": run.kind, "status": run.status, "message": run.message, "guest": run.user_id is None, "trip_id": run.trip_id, "model": run.model,
            "tokens_in": run.tokens_in, "tokens_out": run.tokens_out, "duration_ms": run.duration_ms, "created_at": run.created_at}
