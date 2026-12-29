"""Tin nhắn tiếp theo trên Trip đã có lịch trình: trả lời, sửa bằng thao tác, hoặc xin lập lại (#22)."""
import json
from collections.abc import Callable, Iterator

from pydantic import ValidationError

from app.prompts.registry import catalog
from app.services.chat_edits import fold
from app.services.trip.agent import (MAX_INVALID, MAX_STEPS, PLAN_TOOLS, _trip_tool, itinerary_event, run_search,
                                     trip_brief)
from app.services.trip.domain import INTENT_LABELS, WEEKDAYS, Draft, DraftDay, DraftStop, Hub, Itinerary, Place, Trip
from app.services.trip.replan import to_draft
from app.services.trip.rules import InvalidDraft, build_itinerary, cost_breakdown, missing_prices, push_back, validate_candidate, vnd

ANSWER_TOOL = {"type": "function", "function": {
    "name": "answer", "description": "Trả lời người dùng, KHÔNG đổi lịch trình.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}}

EDIT_TOOL = {"type": "function", "function": {
    "name": "edit_itinerary",
    "description": "Sửa lịch trình hiện tại bằng thao tác. Gọi lại thì gửi đủ thao tác mới, áp lên lịch HIỆN TẠI.",
    "parameters": {"type": "object", "properties": {
        "summary": {"type": "string", "description": "1 câu tiếng Việt nói đã đổi gì"},
        "ops": {"type": "array", "items": {"type": "object", "properties": {
            "op": {"type": "string", "enum": ["replace_stop", "remove_stop", "add_stop", "retime_stop", "change_stay"]},
            "day": {"type": "integer", "description": "từ 1"}, "stop": {"type": "integer", "description": "từ 1"}, "place_id": {"type": "integer"},
            "start_time": {"type": "string", "description": "HH:MM"}, "duration_min": {"type": "integer"},
            "reason": {"type": "string"},
        }, "required": ["op"]}},
    }, "required": ["ops", "summary"]}}}

GROUP_REVIEW_TOOL = {"type": "function", "function": {
    "name": "review_group_feedback", "description": "Đề xuất thao tác cho góp ý nhóm trên lịch nền mới nhất.",
    "parameters": {"type": "object", "properties": {
        "summary": {"type": "string"},
        "ops": {"type": "array", "items": {"type": "object", "properties": {
            "op": {"type": "string", "enum": ["replace_stop", "remove_stop", "add_stop", "retime_stop", "change_stay"]},
            "day": {"type": "integer"}, "stop": {"type": "integer"}, "place_id": {"type": "integer"},
            "start_time": {"type": "string", "description": "HH:MM"}, "duration_min": {"type": "integer"},
            "reason": {"type": "string"},
        }, "required": ["op"]}},
        "unresolved_feedback": {"type": "array", "items": {"type": "string"}},
    }, "required": ["summary", "ops", "unresolved_feedback"]}}}

# Trường Trip người dùng được đổi qua change_trip (destination cố định: muốn nơi khác thì "Chuyến mới")
CHANGEABLE = ("days", "start_date", "budget", "travelers", "required_tags", "preferred_tags", "avoided_tags", "pace",
              "travel_mode", "arrival_mode", "arrival_time", "departure_time", "last_day_end")
CHANGE_TOOL = {"type": "function", "function": {
    "name": "change_trip", "description": "Đổi thông tin gốc của Trip; người dùng xác nhận xong mới lập lại lịch.",
    "parameters": {"type": "object", "properties": {
        "changes": {"type": "object", "properties": {
            k: v for k, v in _trip_tool([])["function"]["parameters"]["properties"].items() if k in CHANGEABLE}},
        "text": {"type": "string"},
    }, "required": ["changes", "text"]}}}


CONFIRM_TOOL = {"type": "function", "function": {
    "name": "confirm_replan", "description": "Người dùng đồng ý thay đổi đang chờ xác nhận → lập lại lịch ngay.",
    "parameters": {"type": "object", "properties": {}}}}


def changed_trip(trip: Trip, changes: dict) -> Trip:
    """Trip sau khi áp changes (chỉ trường CHANGEABLE); ValidationError nếu giá trị sai."""
    return Trip.model_validate(trip.model_dump() | {k: v for k, v in changes.items() if k in CHANGEABLE})


class InvalidEdit(Exception):
    pass


def apply_ops(itin: Itinerary, ops: list, allowed: set[int]) -> tuple[Draft, list[tuple[int, int]]]:
    """Áp thao tác lên lịch cũ (ngày/Stop đánh số từ 1 theo lịch cũ; changed trả chỉ số từ 0). Stop không bị nhắc giữ nguyên → changed chỉ gồm Stop mới/đổi."""
    draft = to_draft(itin)
    days = [[[st, False] for st in d.stops] for d in draft.days]  # [DraftStop, đã đổi?]
    removed: set[tuple[int, int]] = set()

    def at(o) -> tuple[int, int]:  # LLM đánh số từ 1 như Dữ kiện → chỉ số từ 0
        d, s = o.get("day"), o.get("stop")
        if not (isinstance(d, int) and 1 <= d <= len(days) and isinstance(s, int) and 1 <= s <= len(days[d - 1])):
            raise InvalidEdit(f"Không có Stop [{d}.{s}]")
        if days[d - 1][s - 1][0].pinned:
            raise InvalidEdit(f"Stop [{d}.{s}] đã ghim, không được đổi")
        return d - 1, s - 1

    def place(o) -> int:
        if o.get("place_id") not in allowed:
            raise InvalidEdit(f"place_id {o.get('place_id')} chưa có trong kết quả search_places")
        return o["place_id"]

    try:
        for o in ops:
            kind = o.get("op") if isinstance(o, dict) else None
            if kind == "replace_stop":
                d, s = at(o)
                old = days[d][s][0]
                days[d][s] = [DraftStop(place_id=place(o), start_time=o.get("start_time") or old.start_time,
                                        duration_min=o.get("duration_min") or old.duration_min,
                                        reason=o.get("reason") or ""), True]
            elif kind == "retime_stop":
                d, s = at(o)
                old = days[d][s][0]
                days[d][s] = [DraftStop(**old.model_dump() | {
                    "start_time": o.get("start_time") or old.start_time,
                    "duration_min": o.get("duration_min") or old.duration_min}), True]
            elif kind == "remove_stop":
                removed.add(at(o))
            elif kind == "add_stop":
                d = o.get("day")
                if not (isinstance(d, int) and 1 <= d <= len(days)):
                    raise InvalidEdit(f"Không có ngày {d}")
                days[d - 1].append([DraftStop(place_id=place(o), start_time=o.get("start_time") or "",
                                          duration_min=o.get("duration_min") or 60, reason=o.get("reason") or ""),
                                True])
            elif kind == "change_stay":
                draft.stay_place_id = place(o)
            else:
                raise InvalidEdit(f"Không có thao tác {kind}")
    except ValidationError as e:
        raise InvalidEdit(f"Giờ hoặc thời lượng không hợp lệ: {e.errors()[0]['msg']}") from None

    new_days, changed = [], []
    for d, stops in enumerate(days):
        kept = sorted((x for s, x in enumerate(stops) if (d, s) not in removed), key=lambda x: x[0].start_time)
        if not kept:
            raise InvalidEdit(f"Ngày {d + 1} không còn Stop nào")
        changed += [(d, i) for i, (_, ch) in enumerate(kept) if ch]
        new_days.append(DraftDay(stops=[st for st, _ in kept]))
    draft.days = new_days
    return draft, changed


def _hard(itin: Itinerary) -> set[tuple]:
    return {(c.kind, c.day_index, c.place_id) for c in itin.conflicts}


def cost_answer(message: str, spec: dict, load_latest: Callable[[], tuple[int, Itinerary] | None]) -> str | None:
    """Answer only unambiguous cost questions from the saved version, without repricing or editing."""
    question = " ".join(fold(message).strip(" .!?").split())
    en = question in {"how much does it cost", "how much is left", "how much per person", "cost breakdown",
                      "what is the total cost", "how much is left in the budget"}
    if not en and question not in {
        "tong chi phi", "tong chi phi bao nhieu", "tong chi phi la bao nhieu", "het bao nhieu tien",
        "con du bao nhieu", "con bao nhieu tien", "con lai bao nhieu", "ngan sach con bao nhieu",
        "chi tiet chi phi", "moi nguoi bao nhieu", "moi nguoi het bao nhieu", "chia deu moi nguoi bao nhieu",
    }:
        return None
    loaded = load_latest()
    if not loaded or not (parts := loaded[1].cost_breakdown):
        return None
    itin = loaded[1]
    count, budget = spec["travelers"], spec.get("budget")
    unknown = missing_prices(itin)
    labels = {"an_uong": "Food and cafés" if en else "Ăn uống và cà phê",
              "tham_quan": "Visits" if en else "Tham quan", "cho_o": "Lodging" if en else "Lưu trú",
              "di_chuyen": "Local travel" if en else "Di chuyển nội thành"}
    lines = [f"{label} · {vnd(parts[key])}" for key, label in labels.items() if parts[key]]
    if not lines:
        return "No prices available yet." if en else "Chưa có giá để tính tổng chi phí."
    total = itin.total_cost
    lines.insert(0, f"Estimated for {count} people · {vnd(total)}" if en else f"Tạm tính cho {count} người · {vnd(total)}")
    if unknown:
        lines.append("Some prices are missing. The final balance is unknown." if en
                     else "Còn khoản chưa rõ giá nên chưa thể xác định số tiền còn dư.")
    else:
        share = vnd(round(total / count))
        lines.append(f"Average per person · {share}" if en else f"Bình quân mỗi người · {share}")
        left = (budget or 0) - total
        if budget is None:
            lines.append("You set no budget." if en else "Bạn chưa đặt ngân sách.")
        elif left > 0:
            lines.append(f"Estimated group balance · {vnd(left)}" if en else f"Dự kiến còn dư cả nhóm · {vnd(left)}")
        else:
            lines.append("The group limit has been reached or exceeded." if en else "Đã chạm hoặc vượt ngân sách nhóm.")
    lines.append("Excludes travel to and from the city." if en else "Chưa gồm vé đến và rời thành phố.")
    return "\n".join(lines)


def _km_min_cost(legs) -> tuple[float, int, int]:
    return sum(x.distance_km for x in legs), sum(x.duration_min for x in legs), sum(x.cost for x in legs)


def _price(n: int, basis: str | None = None) -> str:
    return vnd(n) if n else "miễn phí" if basis == "free" else "chưa rõ giá"  # these places hold 0 for a price nobody knows


def _cost_line(trip: Trip, itin: Itinerary, places: dict[int, Place]) -> str:
    """The total and its parts. A part with nothing in it, such as a trip on foot, is left out."""
    stops = [s for day in itin.days for s in day.stops]
    stay = places[itin.stay_place_id] if itin.stay_place_id is not None and trip.days > 1 else None  # no night, nothing to pay
    unknown = sum(not s.est_cost and s.cost_basis != "free" for s in stops) + (stay is not None and not stay.price)
    limit = f"Ngân sách {vnd(trip.budget)}" if trip.budget else "Khách không đặt ngân sách"
    if not itin.total_cost:
        return f"Tổng chi phí chưa rõ giá. {limit}"
    b = cost_breakdown(trip, itin, places)
    eats = [places[s.place_id].kind in ("an-uong", "cafe") for s in stops]
    parts = [f"{label} {_price(b[key])}" for key, label, present in (
        ("an_uong", "ăn uống", any(eats)), ("tham_quan", "vé/tham quan", not all(eats)), ("cho_o", "chỗ ở", stay is not None),
        ("di_chuyen", "di chuyển", b["di_chuyen"]),
    ) if present]
    left = (trip.budget or 0) - itin.total_cost
    if unknown:
        return (f"Tạm tính {vnd(itin.total_cost)} = {' + '.join(parts)}, chưa gồm {unknown} điểm chưa rõ giá. "
                f"{limit}." + (" Chưa thể xác định số tiền còn dư." if trip.budget else ""))
    if not trip.budget:
        return f"Tổng chi phí {vnd(itin.total_cost)} = {' + '.join(parts)}. {limit}"
    balance = f"còn {vnd(left)}" if left > 0 else f"vượt {vnd(-left)}" if left else "vừa hết"
    return f"Tổng chi phí {vnd(itin.total_cost)} = {' + '.join(parts)}. {limit}, {balance}"


def itinerary_facts(trip: Trip, itin: Itinerary, places: dict[int, Place]) -> str:
    """Số liệu do code tính để LLM trả lời câu hỏi — LLM không tự tính hay đoán."""
    lines = []
    if itin.stay_place_id is not None:
        lines.append(f"Chỗ ở: {places[itin.stay_place_id].name} (place_id {itin.stay_place_id})")
    for di, day in enumerate(itin.days):
        wd = WEEKDAYS[day.date.weekday()] if day.date else None
        rain = "không có dự báo" if day.rain_chance is None else f"khả năng mưa {day.rain_chance}%"
        km, mins, cost = _km_min_cost(day.legs)
        date = f" ({day.date.isoformat()})" if day.date else ""
        lines.append(f"Ngày {di + 1}{date}: {rain}; di chuyển {km:.1f} km, {mins} phút"
                     + (f", {vnd(cost)}" if cost else ""))
        for si, s in enumerate(day.stops):
            p = places[s.place_id]
            hours = p.open_hours.get(wd) if wd and p.open_hours else None
            extra = [p.kind, _price(s.est_cost, s.cost_basis), "ngoài trời" if p.outdoor else "trong nhà"]
            if hours:
                extra.append("mở " + ", ".join(f"{o}–{c}" for o, c in zip(hours[::2], hours[1::2])))
            elif p.hours_known is False:
                extra.append("chưa rõ giờ mở cửa")
            if s.pinned:
                extra.append("đã ghim")
            lines.append(f"  [{di + 1}.{si + 1}] {s.start_time}, {s.duration_min} phút: {p.name} "
                         f"(place_id {p.id}; {', '.join(extra)})")
    km, mins, _ = _km_min_cost([x for d in itin.days for x in d.legs])
    lines += [f"Tổng di chuyển: {km:.1f} km, {mins} phút", _cost_line(trip, itin, places)]
    if itin.conflicts:
        lines.append("Xung đột: " + "; ".join(c.message for c in itin.conflicts))
    if itin.intents:
        lines.append("Mục đích: " + ", ".join(f"{INTENT_LABELS[k]} {'có' if v else 'thiếu'}"
                                             for k, v in itin.intents.items()))
    lines.append("App KHÔNG có dữ liệu: nhiệt độ, giá vé thật hôm đó, kẹt xe, đánh giá của khách.")
    return "\n".join(lines)


def review_group_feedback(
        db, client, model: str, trip: Trip, source_version: int, source: Itinerary,
        base_version: int, base: Itinerary, places: dict[int, Place], feedback: str,
        rain: list[int | None] | None, hub: Hub | None, embed_fn,
        weather_forecasts: list[dict | None] | None = None,
) -> Iterator[dict]:
    """Tạo candidate review bằng dữ liệu do code kiểm tra và tính lại."""
    seen = dict(places)
    rankings = {p.id: p for p in seen.values() if p.rank_score is not None}
    review_prompt = catalog.get("TRIP_GROUP_REVIEW").system_prompt
    context = (
        f"{review_prompt}\n\nVersion nguồn: {source_version}\n"
        f"Version nền mới nhất: {base_version}\n\nDữ kiện version nguồn:\n"
        f"{itinerary_facts(trip, source, places)}\n\nDữ kiện version nền mới nhất:\n"
        f"{itinerary_facts(trip, base, places)}\n\nGóp ý nhóm: {feedback}"
    )
    messages = [{"role": "system", "content": context}]
    for _ in range(MAX_STEPS):
        msg = client.chat.completions.create(model=model, messages=messages,
                                             tools=[PLAN_TOOLS[0], GROUP_REVIEW_TOOL],
                                             tool_choice="required").choices[0].message
        messages.append(msg.model_dump(exclude_none=True))
        for call in msg.tool_calls or []:
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                raise InvalidEdit("arguments không phải JSON object hợp lệ")
            if call.function.name == "search_places":
                ev, result = run_search(db, trip, embed_fn, args, seen, rankings)
                yield ev
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
                continue
            if call.function.name != "review_group_feedback":
                raise InvalidEdit(f"Không có tool {call.function.name}")
            if "ops" not in args or not isinstance(args["ops"], list):
                raise InvalidEdit("ops phải là danh sách thao tác")
            if "summary" not in args or not isinstance(args["summary"], str):
                raise InvalidEdit("summary phải là chuỗi")
            unresolved = args.get("unresolved_feedback")
            if not isinstance(unresolved, list) or not all(isinstance(text, str) for text in unresolved):
                raise InvalidEdit("unresolved_feedback phải là danh sách chuỗi")
            draft, changed = apply_ops(base, args["ops"], set(seen))
            draft.summary = args["summary"]
            new = build_itinerary(trip, draft, seen, rain, hub, weather_forecasts=weather_forecasts)
            validate_candidate(new, trip.budget)
            candidate = itinerary_event(new, seen, rankings, trip, feedback)
            yield {"type": "group_review_candidate", "candidate": {
                "summary": draft.summary,
                "unresolved_feedback": unresolved,
                "changed": changed,
                "itinerary": candidate["itinerary"],
                "places": candidate["places"],
            }}
            return
    raise InvalidEdit("AI chưa xử lý xong góp ý nhóm")


def followup(db, client, model: str, trip: Trip, itin: Itinerary, places: dict[int, Place], message: str,
             rain: list[int | None] | None, hub: Hub | None, embed_fn, pending: dict | None = None,
             weather_forecasts: list[dict | None] | None = None) -> Iterator[dict]:
    seen = dict(places)  # Place đang có trong lịch + Place AI tìm thêm
    rankings = {p.id: p for p in seen.values() if p.rank_score is not None}
    tools = [PLAN_TOOLS[0], ANSWER_TOOL, EDIT_TOOL, CHANGE_TOOL] + ([CONFIRM_TOOL] if pending else [])
    waiting = (f"\n\nĐang chờ người dùng xác nhận: «{pending['text']}» (thay đổi {pending['changes']}). "
               "Tin nhắn mới là đồng ý (oke, ừ, được, tiếp tục…) → gọi confirm_replan; từ chối → answer."
               if pending else "")
    invalid = 0
    last = None  # (Itinerary, changed) hợp lệ gần nhất nhưng còn Conflict mới
    messages = [{"role": "system", "content": catalog.get("TRIP_FOLLOWUP").system_prompt},
                {"role": "user", "content": f"{trip_brief(trip, rain, hub)}\n\nDữ kiện lịch trình hiện tại:\n"
                                            f"{itinerary_facts(trip, itin, places)}{waiting}\n\nTin nhắn mới: {message}"}]
    for _ in range(MAX_STEPS):
        msg = client.chat.completions.create(model=model, messages=messages, tools=tools,
                                             tool_choice="required").choices[0].message
        messages.append(msg.model_dump(exclude_none=True))  # Gemini 3 cần thought_signature
        for c in msg.tool_calls or []:
            try:
                args = json.loads(c.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                result = "Lỗi: arguments không phải JSON object hợp lệ."
            elif c.function.name == "search_places":
                ev, result = run_search(db, trip, embed_fn, args, seen, rankings)
                yield ev
            elif c.function.name == "answer":
                yield {"type": "answer", "text": str(args.get("text", ""))}
                return
            elif c.function.name == "confirm_replan" and pending:
                yield {"type": "replan_confirmed"}
                return
            elif c.function.name == "change_trip":
                changes = {k: v for k, v in (args.get("changes") or {}).items() if k in CHANGEABLE}
                try:
                    if not changes:
                        raise ValueError("changes rỗng")
                    changed_trip(trip, changes)
                except (ValueError, ValidationError) as e:  # ValidationError là ValueError
                    result = f"Lỗi: {e}. Sửa changes rồi gọi lại."
                else:
                    yield {"type": "confirm_replan", "text": str(args.get("text", "")), "changes": changes,
                           "message": message}
                    return
            elif c.function.name == "edit_itinerary":
                try:
                    draft, changed = apply_ops(itin, args.get("ops") or [], set(seen))
                    draft.summary = str(args.get("summary") or itin.summary)
                    new = build_itinerary(trip, draft, seen, rain, hub,
                                          weather_forecasts=weather_forecasts)
                    pushed = [(d, i) for d in {d for d, _ in changed} for i in push_back(draft.days[d].stops, new.days[d])]
                    if pushed:
                        new = build_itinerary(trip, draft, seen, rain, hub, weather_forecasts=weather_forecasts)
                        changed = sorted({*changed, *pushed})
                    validate_candidate(new, trip.budget)
                except (InvalidEdit, InvalidDraft) as e:
                    invalid += 1
                    if invalid > MAX_INVALID:
                        error = str(e) if isinstance(e, InvalidDraft) else "AI chưa sửa được lịch trình, bạn nói rõ hơn nhé."
                        yield {"type": "error", "message": error}
                        return
                    result = f"Lỗi: {e}. Gọi lại edit_itinerary với thao tác đúng."
                else:
                    extra = [x for x in new.conflicts if (x.kind, x.day_index, x.place_id) not in _hard(itin)]
                    if not extra or last is not None:  # Conflict mới chỉ được gửi lại sửa 1 lần
                        yield {**itinerary_event(new, seen, rankings, trip, message), "changed": changed}
                        return
                    last = (new, changed)
                    result = ("Conflict mới: " + "; ".join(x.message for x in extra)
                              + ". Sửa bằng edit_itinerary (áp lên lịch hiện tại) nếu có thể, không thì gọi lại y nguyên.")
            else:
                result = f"Lỗi: không có tool {c.function.name}."
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
    if last:
        yield {**itinerary_event(last[0], seen, rankings, trip, message), "changed": last[1]}
    else:
        yield {"type": "error", "message": "AI chưa xử lý xong tin nhắn, bạn thử lại nhé."}
