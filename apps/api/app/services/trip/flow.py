"""Trip planning over SSE (the orchestration half of Travility's trips.py)."""
import datetime as dt
import json
import logging
from collections.abc import Iterator
from zoneinfo import ZoneInfo

import openai
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.adapters.llm.provider import LLMNotConfigured, LLMProviderError, StructuredOutputProvider
from app.models.entities import User
from app.models.trip_entities import Trip as TripRow
from app.schemas.ai import ChatDestinationContext, ChatMessage, ChatTripContext, TravelQuestionAnswer
from app.services import chat_response_service
from app.services.prompt_service import PromptRunner
from app.services.trip import forecast, llm, store
from app.services.trip.agent import (TripParseError, UnsupportedDestination, apply_answers, merge_trip, missing_questions,
                                     parse_trip, plan)
from app.services.trip.catalog_plan import catalogue_option, short_trip
from app.services.chat_edits import class_terms, fold, parse_edit
from app.services.trip.domain import FixedStop, Itinerary, Trip, TripAnswers
from app.services.trip.replan import to_draft
from app.services.trip.followup import InvalidEdit, changed_trip, cost_answer, followup, review_group_feedback
from app.services.trip.places import list_destinations, search_places
from app.services.trip.rules import InvalidDraft, budget_problem, build_itinerary, last_day_limit, missing_prices, validate_candidate, vnd

logger = logging.getLogger(__name__)
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
HCM_SLUG = "tp-hcm"
HCM = ChatDestinationContext(name="TP. Hồ Chí Minh", latitude=10.7769, longitude=106.7009)
NO_AI = "Chưa cấu hình AI cho lập lịch trình, bạn liên hệ quản trị viên nhé."


def _today() -> dt.date:
    return dt.datetime.now(VN_TZ).date()


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def guarded(db: Session, events):
    """Chạy generator chuỗi SSE của một việc; lỗi → event error tiếng Việt."""
    try:
        yield from events
    except InvalidDraft as exc:
        db.rollback()
        yield sse({"type": "error", "message": str(exc)})
    except openai.APITimeoutError:
        db.rollback()
        yield sse({"type": "error", "message": "AI mất quá nhiều thời gian lập lịch trình. Bạn thử lại hoặc giảm số ngày nhé."})
    except openai.RateLimitError:
        db.rollback()
        yield sse({"type": "error", "message": "AI đang đạt hạn mức. Vui lòng thử lại sau; lịch trình đã lưu vẫn được giữ."})
    except (openai.OpenAIError, LLMProviderError):
        db.rollback()
        logger.exception("Lỗi gọi AI khi lập lịch trình")
        yield sse({"type": "error", "message": "Không kết nối được AI, kiểm tra mạng rồi thử lại nhé."})
    except LLMNotConfigured:
        db.rollback()
        yield sse({"type": "error", "message": NO_AI})
    except Exception:
        db.rollback()
        logger.exception("Lỗi không lường trước khi lập lịch trình")
        yield sse({"type": "error", "message": "Có lỗi khi lập lịch trình, bạn thử lại nhé."})


def _ai(db: Session) -> tuple[openai.OpenAI, str]:
    ai = llm.chat_client(db)
    if ai is None:
        raise LLMNotConfigured(NO_AI)
    return ai


def _dest(db: Session, slug: str) -> dict:
    return next(d for d in list_destinations(db) if d["slug"] == slug)


def _trip_event(trip_id: int, trip: Trip, dest: dict) -> str:
    return sse({"type": "trip", "trip_id": trip_id, "trip": trip.model_dump(mode="json"),
                "center": [dest["lon"], dest["lat"]]})


def _match_class(visit, itinerary: Itinerary, names: dict[int, str]) -> FixedStop:
    """Bind a requested class only to a unique timed stop, never to a guessed catalog ID."""
    terms = class_terms(visit.name)
    matches = [
        FixedStop(day=i, place_id=stop.place_id, name=visit.name, start_time=visit.start_time)
        for i, day in enumerate(itinerary.days, 1) for stop in day.stops
        if stop.start_time == visit.start_time and terms and terms <= class_terms(names.get(stop.place_id, ""))
    ]
    if len(matches) != 1:
        raise InvalidDraft(f"Chưa xác định được duy nhất {visit.name} lúc {visit.start_time} trong lịch. "
                           "Hãy kiểm tra tên lớp, ngày và giờ trước khi chỉnh sửa.")
    return matches[0]


def _plan_and_save(db, client, model, trip_id: int, trip: Trip, dest: dict, user_messages: list[str], previous=None,
                   option=None, replan_row: TripRow | None = None):
    weather_forecasts = forecast.get_daily_forecasts(dest["lat"], dest["lon"], trip.start_date, trip.days,
                                                     today=_today(), location_name=dest["name"])
    rain = ([item.get("precipitation_probability_pct") if item else None for item in weather_forecasts]
            if weather_forecasts is not None else None)
    for ev in plan(db, client, model, trip, lambda texts: llm.embed(db, texts), rain, store.hub_for(dest, trip),
                   user_messages, previous, weather_forecasts, option=option):
        if ev["type"] == "itinerary":
            if not previous and user_messages and (visit := parse_edit(user_messages[0]).visit):
                names = {int(i): p["name"] for i, p in ev["places"].items()}
                trip.fixed_visit = _match_class(visit, Itinerary.model_validate(ev["itinerary"]), names)
                db.get(TripRow, trip_id).spec = trip.model_dump(mode="json")
                db.flush()
            # Commit changed constraints together with a valid new version. A failed
            # replan must leave both the previous budget and itinerary untouched.
            if replan_row is not None:
                replan_row.spec = trip.model_dump(mode="json")
                replan_row.user_messages = user_messages
                replan_row.pending_replan = None
                db.flush()
            version = store.save_itinerary(db, trip_id, ev["itinerary"], ev["places"])
            store.log_message(db, trip_id, "ai", ev["itinerary"]["summary"], version)
            if replan_row is not None or trip.fixed_visit:
                yield _trip_event(trip_id, trip, dest)
            ev = {**ev, "trip_id": trip_id, "version": version}
        yield sse(ev)


def _parse_input(user_messages: list[str]) -> str:
    if len(user_messages) == 1:
        return user_messages[0]
    return "\n".join(f"Tin nhắn {i + 1}: {m}" for i, m in enumerate(user_messages))


def _replan(db, client, model, trip_id: int, trip: Trip, user_messages: list[str], changes: dict, message: str):
    """Đổi Trip đã được đồng ý → lưu spec, lập lại với lịch cũ làm gợi ý."""
    try:
        trip = changed_trip(trip, changes)
    except ValidationError as e:
        yield sse({"type": "error", "message": e.errors()[0]["msg"].removeprefix("Value error, ")})
        return
    row = db.get(TripRow, trip_id)
    dest = _dest(db, trip.destination)
    loaded = store.load_itinerary(db, trip_id)
    previous = (loaded[1], store.itinerary_places(db, loaded[1], loaded[2])) if loaded else None
    option = None
    edit = parse_edit(message)
    if previous and edit.simple and set(changes) <= {"travelers"}:
        pending = row.pending_replan or {}
        if (pending.get("message") != message or pending.get("changes") != changes
                or pending.get("version") != loaded[0]):
            yield sse({"type": "error", "message": "Yêu cầu đã thay đổi. Hãy kiểm tra lịch mới nhất."})
            return
        # Reprice the existing stops, rather than asking a model to recreate the schedule.
        itinerary, places = previous
        if edit.visit:
            trip.fixed_visit = _match_class(edit.visit, itinerary, {i: p.name for i, p in places.items()})
        recalculated = build_itinerary(trip, to_draft(itinerary), places,
                                       [day.rain_chance for day in itinerary.days], store.hub_for(dest, trip),
                                       weather_forecasts=[day.weather_forecast for day in itinerary.days])
        validate_candidate(recalculated, trip.budget)
        recalculated.summary = f"Lịch cho {trip.travelers} người."
        if unknown := missing_prices(recalculated):
            if recalculated.total_cost:
                recalculated.summary += f" Tạm tính {vnd(recalculated.total_cost)}."
            recalculated.summary += f" Có {unknown} khoản chưa rõ giá, chưa thể xác định tổng chi phí."
        else:
            recalculated.summary += f" Tổng chi phí dự kiến {vnd(recalculated.total_cost)}."
        if trip.fixed_visit:
            recalculated.summary += f" Giữ {trip.fixed_visit.name} lúc {trip.fixed_visit.start_time}, chưa đặt chỗ."
        option, client = (recalculated, places), None
    if (option is None and previous and budget_problem(previous[0].total_cost, trip.budget)
            and not changes and not row.pinned_place_ids
            and len(user_messages) == 1 and short_trip(user_messages[0])):
        yield sse({"type": "thinking", "text": "Đang tìm chỗ ở và điểm ghé có tổng chi phí dưới ngân sách…"})
        option = catalogue_option(db, trip)
    if client is None and option is None:
        raise LLMNotConfigured(NO_AI)
    yield from _plan_and_save(db, client, model, trip_id, trip, dest, [*user_messages, message], previous,
                              option=option, replan_row=row)


def _follow_up(db, client, model, prev: TripRow, itin, dest: dict, message: str):
    """Trip đã có lịch trình: trả lời / sửa, không lập lại từ đầu (#22)."""
    trip = Trip.model_validate(prev.spec)
    rain = [d.rain_chance for d in itin.days]
    weather_forecasts = [d.weather_forecast for d in itin.days]
    loaded = store.load_itinerary(db, prev.id)
    places = store.itinerary_places(db, itin, loaded[2] if loaded else None)
    pending = prev.pending_replan
    prev.pending_replan = None  # chỉ sống 1 lượt
    db.commit()
    for ev in followup(db, client, model, trip, itin, places, message, rain,
                       store.hub_for(dest, trip), lambda texts: llm.embed(db, texts), pending, weather_forecasts):
        if ev["type"] == "replan_confirmed":
            yield from _replan(db, client, model, prev.id, trip, prev.user_messages, pending["changes"],
                               pending["message"])
            return
        if ev["type"] == "confirm_replan":
            prev.pending_replan = {k: ev[k] for k in ("changes", "message", "text")}
            db.commit()
            store.log_message(db, prev.id, "ai", ev["text"])
            ev = {**ev, "trip_id": prev.id}
        elif ev["type"] == "itinerary":
            version = store.save_itinerary(db, prev.id, ev["itinerary"], ev["places"])
            store.log_message(db, prev.id, "ai", ev["itinerary"]["summary"], version)
            prev.user_messages = [*prev.user_messages, message]  # reassign: JSON columns are not mutation-tracked
            db.commit()
            ev = {**ev, "trip_id": prev.id, "version": version}
        elif ev["type"] == "answer":
            store.log_message(db, prev.id, "ai", ev["text"])
        yield sse(ev)


def _run(db: Session, user: User, message: str, prev: TripRow | None = None, parsed: Trip | None = None):
    dests = {d["slug"]: d for d in list_destinations(db)}
    if parsed and parsed.destination not in dests:
        yield sse({"type": "error", "message": "Danh mục địa điểm lập lịch trình chưa được nạp. Vui lòng thử lại sau."})
        return
    # A complete short brief needs only the transport question, not two model calls.
    client, model = (None, "") if parsed else _ai(db)
    user_messages = [*(prev.user_messages if prev else []), message]
    yield sse({"type": "thinking", "text": "Đang đọc yêu cầu của bạn…"})
    latest = store.latest_itinerary(db, prev.id) if prev else None
    if latest:
        store.log_message(db, prev.id, "user", message)
        yield from _follow_up(db, client, model, prev, latest[1], dests[prev.spec["destination"]], message)
        return
    try:
        trip = parsed or parse_trip(client, model, _parse_input(user_messages),
                                    {slug: d["name"] for slug, d in dests.items()}, _today())
        if prev:  # tin nhắn tiếp theo: giữ câu trả lời cũ, không hỏi lại lần 2 (spec §3)
            trip = apply_answers(merge_trip(Trip.model_validate(prev.spec), trip), TripAnswers())
    except (UnsupportedDestination, TripParseError) as e:
        yield sse({"type": "error", "message": str(e)})
        return
    except ValidationError as e:
        yield sse({"type": "error", "message": e.errors()[0]["msg"].removeprefix("Value error, ")})
        return
    d = dests[trip.destination]
    spec = trip.model_dump(mode="json")
    if prev:
        prev.spec, prev.user_messages = spec, user_messages
        row = prev
    else:
        row = TripRow(user_id=user.id, spec=spec, user_messages=user_messages)
        db.add(row)
        db.flush()
    store.log_message(db, row.id, "user", message)  # commits the Trip too
    yield _trip_event(row.id, trip, d)
    questions = [] if prev else missing_questions(trip)
    if questions:
        yield sse({"type": "clarify", "trip_id": row.id, "questions": questions})
        return
    yield from _plan_and_save(db, client, model, row.id, trip, d, user_messages)


def _travel_answer(db: Session, provider: StructuredOutputProvider, message: str, trip: Trip | None) -> str:
    found = search_places(db, HCM_SLUG, message, embed_fn=lambda texts: None, limit=5)
    catalog_context = json.dumps([{"name": p.name, "description": p.description, "open_hours": p.open_hours,
                                   "price": p.price} for p in found], ensure_ascii=False)
    trip_context = {"trip_date": trip.start_date.isoformat() if trip and trip.start_date else None,
                    "destination": HCM.model_dump()}
    return PromptRunner(provider).run(
        "TRAVEL_ASSISTANT",
        {"message": message, "language": "vi", "trip_context": trip_context, "catalog_context": catalog_context},
        TravelQuestionAnswer,
    ).reply



def _message(db: Session, user: User, message: str, trip_id: int | None, provider: StructuredOutputProvider):
    prev = store.trip_row(db, user.id, trip_id) if trip_id is not None else None
    if trip_id is not None and not prev:
        yield sse({"type": "error", "message": "Không tìm thấy chuyến đi"})
        return
    if prev:
        edit = parse_edit(message)
        pending = prev.pending_replan or {}
        if pending and fold(message).strip(" .!") in {"giu nguyen", "huy", "keep original", "cancel"}:
            prev.pending_replan = None
            store.log_message(db, prev.id, "user", message)
            text = "Kept the original itinerary." if message.lower() in {"keep original", "cancel"} else "Đã giữ nguyên lịch trình."
            store.log_message(db, prev.id, "ai", text)
            yield sse({"type": "answer", "text": text})
            return
        if pending.get("version") and fold(message).strip(" .!") in {"ok", "oke", "dong y", "xac nhan", "yes"}:
            store.log_message(db, prev.id, "user", message)
            yield from _replan_job(db, user, prev.id, pending["changes"], pending["message"])
            return
        # Read-only questions must not consume a pending confirmation or change the active version.
        if reply := cost_answer(message, prev.spec, lambda: store.latest_itinerary(db, prev.id)):
            store.log_message(db, prev.id, "user", message, commit=False)
            store.log_message(db, prev.id, "ai", reply)
            yield sse({"type": "answer", "text": reply})
            # An answer clears the confirmation card in the client. Redisplay the same
            # proposal only if the user is still looking at its base itinerary.
            if pending and (not pending.get("version") or pending["version"] == store.versions(db, prev.id)[-1]):
                yield sse({"type": "confirm_replan", "trip_id": prev.id, "changes": pending["changes"],
                           "message": pending["message"], "text": pending["text"]})
            return
        if edit.simple and (latest := store.latest_itinerary(db, prev.id)):
            store.log_message(db, prev.id, "user", message)
            prev.pending_replan = None
            db.commit()
            current = Trip.model_validate(prev.spec)
            count = current.travelers + edit.delta
            if not 1 <= count <= 10:
                raise InvalidDraft("Số khách sau khi thay đổi phải từ 1 đến 10 người.")
            visit = current.fixed_visit
            if edit.visit:
                places = store.itinerary_places(db, latest[1])
                visit = _match_class(edit.visit, latest[1], {i: p.name for i, p in places.items()})
            changes = {"travelers": count} if edit.delta else {}
            text = f"Tính lại lịch cho {count} người với ngân sách nhóm {current.budget:,} ₫"
            if (limit := last_day_limit(current)) is not None:
                text += f", hạn về {limit // 60:02d}:{limit % 60:02d}"
            if visit:
                text += f", giữ {visit.name} lúc {visit.start_time} ngày {visit.day}"
            text += "?"
            prev.pending_replan = dict(changes=changes, message=message, text=text, version=latest[0])
            store.log_message(db, prev.id, "ai", text)
            yield sse({"type": "confirm_replan", "trip_id": prev.id, "changes": changes,
                       "message": message, "text": text})
            return
    if parsed := short_trip(message):
        if not prev:
            yield from _run(db, user, message, parsed=parsed)
            return
        if prev.user_messages == [message]:
            latest = store.latest_itinerary(db, prev.id)
            if not latest:
                yield from _plan(db, user, prev.id, TripAnswers())
                return
            if budget_problem(latest[1].total_cost, prev.spec["budget"]):
                yield from _replan_job(db, user, prev.id, {}, message)
                return
    trip = Trip.model_validate(prev.spec) if prev else None
    intent, topic, reason = chat_response_service.classify_chat_intent(message, prev is not None, provider)
    if reason is not None and topic != "weather":
        # The offline keyword router misreads most trip requests as out of scope; only trust its weather match
        # and let the planner (which reports a missing or unreachable AI itself) take everything else.
        intent = "planning"
    text = None
    if intent == "out_of_scope":
        text = chat_response_service._out_of_scope_reply("vi")
    elif intent == "travel_information" and topic == "weather":
        # ChatMessage caps messages at 1000 chars; the trip chat allows 2000.
        payload = ChatMessage(message=message[:1000], language="vi",
                              trip_context=ChatTripContext(trip_date=trip.start_date if trip else None, destination=HCM))
        text = chat_response_service._weather_reply(payload, provider, db, None).reply
    elif intent == "travel_information" and not (prev and store.latest_itinerary(db, prev.id)):
        text = _travel_answer(db, provider, message, trip)
    if text is None:
        yield from _run(db, user, message, prev)
        return
    if prev:
        store.log_message(db, prev.id, "user", message)
        store.log_message(db, prev.id, "ai", text)
    yield sse({"type": "answer", "text": text})


def run_message(db: Session, user: User, message: str, trip_id: int | None,
                provider: StructuredOutputProvider) -> Iterator[str]:
    return guarded(db, _message(db, user, message, trip_id, provider))


def _plan(db: Session, user: User, trip_id: int, answers: TripAnswers):
    row = store.trip_row(db, user.id, trip_id)
    trip = apply_answers(Trip.model_validate(row.spec), answers)
    row.spec = trip.model_dump(mode="json")
    db.commit()
    dest = _dest(db, trip.destination)
    yield _trip_event(trip_id, trip, dest)
    option = None
    if len(row.user_messages) == 1 and short_trip(row.user_messages[0]):
        yield sse({"type": "thinking", "text": "Đang kiểm tra giờ mở cửa, chi phí và quãng đường…"})
        option = catalogue_option(db, trip)
        client, model = llm.chat_client(db) or (None, "")
        if not option and client is None:
            yield sse({"type": "error", "message": (
                "Chưa tìm được lịch từ danh mục đáp ứng sở thích, giờ mở cửa và ngân sách nhóm "
                f"dưới {trip.budget:,} ₫. Bạn có thể đổi phương tiện, giảm số ngày hoặc điều chỉnh ngân sách."
            )})
            return
    else:
        client, model = _ai(db)
    yield from _plan_and_save(db, client, model, trip_id, trip, dest, row.user_messages, option=option)


def run_plan(db: Session, user: User, trip_id: int, answers: TripAnswers) -> Iterator[str]:
    return guarded(db, _plan(db, user, trip_id, answers))


def _replan_job(db: Session, user: User, trip_id: int, changes: dict, message: str):
    row = store.trip_row(db, user.id, trip_id)
    client, model = llm.chat_client(db) or (None, "")
    yield from _replan(db, client, model, trip_id, Trip.model_validate(row.spec), row.user_messages, changes, message)


def run_replan(db: Session, user: User, trip_id: int, changes: dict, message: str) -> Iterator[str]:
    return guarded(db, _replan_job(db, user, trip_id, changes, message))


def _group_review(db: Session, user: User, trip_id: int, source_version: int, feedback: str):
    row = store.trip_row(db, user.id, trip_id)
    source = store.load_itinerary(db, trip_id, source_version)
    base = store.load_itinerary(db, trip_id)
    if not row or not source or not base:
        yield sse({"type": "error", "message": "Không tìm thấy chuyến đi hoặc phiên bản lịch trình"})
        return
    client, model = _ai(db)
    source_number, source_itinerary, _ = source
    base_number, base_itinerary, _ = base
    trip = Trip.model_validate(row.spec)
    places = (store.itinerary_places(db, source_itinerary, source[2])
              | store.itinerary_places(db, base_itinerary, base[2]))
    rain = [day.rain_chance for day in base_itinerary.days]
    weather_forecasts = [day.weather_forecast for day in base_itinerary.days]
    yield sse({"type": "thinking", "text": "Đang đọc góp ý của nhóm…"})
    try:
        for event in review_group_feedback(db, client, model, trip, source_number, source_itinerary, base_number,
                                           base_itinerary, places, feedback, rain,
                                           store.hub_for(_dest(db, trip.destination), trip),
                                           lambda texts: llm.embed(db, texts), weather_forecasts):
            if event["type"] != "group_review_candidate":
                yield sse(event)
                continue
            candidate = event["candidate"]
            saved = store.add_group_review(db, trip_id, source_number, base_number, feedback, candidate)
            if saved is None:
                yield sse({"type": "error", "code": "stale_base", "status": 409,
                           "message": "Lịch trình đã có bản mới, hãy tạo lại góp ý trên bản mới nhất."})
                return
            db.commit()
            review = {"review_id": saved.id, "source_version": source_number, "base_version": base_number,
                      "source_is_old": source_number != base_number, "feedback": feedback, **candidate}
            yield sse({"type": "group_review_preview", "review": review})
            return
    except (InvalidEdit, InvalidDraft) as exc:
        db.rollback()
        yield sse({"type": "error", "message": f"Không tạo được bản xem trước: {exc}"})


def run_group_review(db: Session, user: User, trip_id: int, source_version: int, feedback: str) -> Iterator[str]:
    return guarded(db, _group_review(db, user, trip_id, source_version, feedback))
