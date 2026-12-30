"""Read the visitor's message: one model call picks what to do and, for an itinerary, writes the brief."""

from __future__ import annotations

import datetime as dt
from collections.abc import Collection

from app.prompts.registry import catalog
from app.schemas.place_insights import AREAS
from app.services.assistant.brief import _GUESSED_COUNT, AVOIDS, MUSTS, ROLES, TRANSPORT, WANTS, Brief
from app.services.assistant.llm import Model
from app.services.place_insights import LABELS

EFFORT = "low"  # picked with scripts/check_assistant.py
_WEEKDAYS = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")
_GU = sorted(code[3:] for code in LABELS if code.startswith("gu:"))
_QUOTED = ["so_nguoi", "di_voi", "ngay", "so_ngay", "bat_dau", "ket_thuc", "tien_vnd", "tien_cho", "muc_gia", "di_bang", "khu", "la", "an_chay", "tranh", "tranh_vai", "cho_o", "khu_o", "hang_phong"]


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


def _one(codes) -> dict:
    return {"type": "string", "enum": list(codes)}


def _many(codes, description: str = "") -> dict:
    return {"type": "array", "items": _one(codes), **({"description": description} if description else {})}


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": properties, "required": required}}}


_STOP = {"type": "object", "properties": {
    "vai": _many(sorted(ROLES)), "phut": {"type": "integer"}, "can": _many(sorted(MUSTS)), "mon": _text("Món khách nêu"),
    "tim": {"type": "array", "maxItems": 3, "items": {"type": "string"}, "description": "Chữ tiếng Việt phải có trong tên hoặc loại chỗ, chỉ khi khách đòi đúng thứ đó"},
    "lam_gi": _text("Làm gì ở chặng này, dưới 12 chữ"),
}, "required": ["vai", "phut", "lam_gi"]}

PLAN = _tool("lap_lich", "Gửi đề bài cho máy tìm địa điểm thật và xếp giờ.", {
    "hieu": _text("Một câu nói lại mình hiểu khách muốn gì."),
    "bang_chung": {"type": "array", "items": {"type": "object", "properties": {
        "truong": _one(_QUOTED), "chu": _text("Chép nguyên văn từ câu của khách")}, "required": ["truong", "chu"]}},
    "ngon_ngu": _one(["vi", "en"]), "so_nguoi": {"type": "integer"}, "di_voi": _one(_GUESSED_COUNT), "ngay": _text("YYYY-MM-DD, ngày đầu"),
    "so_ngay": {"type": "integer"}, "bat_dau": _text("HH:MM"), "ket_thuc": _text("HH:MM"), "tien_vnd": {"type": "integer"},
    "tien_cho": _one(["moi_nguoi", "ca_nhom"]), "muc_gia": _one(["binh_dan", "vua", "thoai_mai"]), "di_bang": _one([*TRANSPORT, "metro"]),
    "khu": _many(AREAS), "la": _one(["lan_dau", "moi_toi", "o_lau"]), "an_chay": {"type": "boolean"},
    "cho_o": _one(["can", "co_roi"]), "khu_o": _many(AREAS, "Khu khách muốn ngủ lại"), "hang_phong": _one(["binh_dan", "vua", "thoai_mai"]), "gu": _many(_GU),
    "uu_tien": _many(sorted(WANTS)), "tranh": _many(sorted(AVOIDS)), "tranh_vai": _many(sorted(ROLES), "Loại chỗ khách nói không muốn"),
    "luu_y": {"type": "array", "items": {"type": "string"}},
    "phuong_an": {"type": "array", "minItems": 1, "maxItems": 3, "description": "Hai phương án cho một ngày, hoặc từng ngày của chuyến nhiều ngày", "items": {
        "type": "object", "properties": {"ten": _text("Tên ngắn"), "y": _text("Một câu về ý tưởng"), "bat_dau": _text("HH:MM"), "khe": {"type": "array", "items": _STOP}},
        "required": ["ten", "y", "bat_dau", "khe"]}},
}, ["hieu", "ngon_ngu", "gu", "uu_tien", "tranh", "tranh_vai", "luu_y", "di_voi", "ngay", "phuong_an", "bang_chung"])

FIND = _tool("tim_cho", "Tìm vài chỗ đúng ý khách, không xếp giờ.", {
    "ngon_ngu": _one(["vi", "en"]), "vai": _many([*sorted(ROLES), "cho_o"]), "khu": _many(AREAS), "muc_gia": _one(["binh_dan", "vua", "thoai_mai"]), "can": _many(sorted(MUSTS)),
    "tim": {"type": "array", "maxItems": 3, "items": {"type": "string"}, "description": "Chữ tiếng Việt có trong tên, món hoặc loại chỗ"},
}, ["ngon_ngu", "vai"])
WEATHER = _tool("xem_thoi_tiet", "Xem dự báo thời tiết ở Sài Gòn.", {
    "ngon_ngu": _one(["vi", "en"]), "ngay": _text("YYYY-MM-DD"), "so_ngay": {"type": "integer"}}, ["ngon_ngu"])
SAY = _tool("tra_loi", "Trả lời khách một câu ngắn, không lên lịch.", {"ngon_ngu": _one(["vi", "en"]), "tra_loi": _text("1 tới 3 câu")}, ["tra_loi"])
ASK = _tool("hoi_lai", "Hỏi lại khi không viết nổi khung nào.", {"ngon_ngu": _one(["vi", "en"]), "cau_hoi": {
    "type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object", "properties": {
        "hoi": _text("Câu hỏi ngắn"), "goi_y": {"type": "array", "maxItems": 4, "items": {"type": "string"}}}, "required": ["hoi", "goi_y"]}}}, ["cau_hoi"])


def _now(now: dt.datetime) -> str:
    def named(day: dt.date) -> str:
        return f"{_WEEKDAYS[day.weekday()]} {day.isoformat()}"
    coming = ", ".join(named(now.date() + dt.timedelta(days=i)) for i in range(1, 8))
    return f"Bây giờ là {now:%H:%M} {named(now.date())}, giờ Sài Gòn. Các ngày tới: {coming}."


def known(brief: Brief) -> str:
    """What the visitor already settled, so a later message changes only what it speaks of."""
    names = {"travelers": "số người", "companions": "đi với", "date": "ngày đầu", "days": "số ngày", "start": "giờ bắt đầu", "end": "giờ về", "budget_vnd": "tiền cho cả nhóm",
             "price_level": "mức giá", "transport": "đi bằng", "areas": "khu", "identity": "là", "vegetarian": "ăn chay", "stay": "chỗ ở"}
    values = brief.model_dump(mode="json")
    values["stay"] = {"have": "đã có", "need": "cần tìm"}.get(values["stay"])
    for name in ("start", "end"):
        if values[name] is not None:
            values[name] = f"{values[name] // 60 % 24:02d}:{values[name] % 60:02d}"
    return "; ".join(f"{names[name]}: {values[name]}" for name in brief.said if name in names and values[name] is not None)


def read(model: Model, history: list[str], message: str, now: dt.datetime, before: Brief | None, *, plan_only: bool = False, note: str = "", effort: str = EFFORT) -> tuple[str, dict]:
    if model.local_qwen:
        from app.services.assistant import qwen

        return qwen.read(model, history, message, now, before, plan_only)
    system = catalog.get("ASSISTANT_READER").system_prompt.replace("{{NOW}}", _now(now))
    lines = []
    if history:
        lines.append("Khách đã nói trước đó, theo thứ tự, câu sau thắng câu trước:")
        lines += [f'- "{text}"' for text in history]
    if before and (settled := known(before)):
        lines.append(f"Đã chốt với khách: {settled}. Giữ nguyên, trừ điều câu mới đổi.")
    lines.append(f'Câu mới: "{message}"' if lines else message)
    if note:
        lines.append(f"({note})")
    if plan_only:
        return model.call(system, "\n".join(lines), [PLAN], "lap_lich", effort=effort)
    return model.call(system, "\n".join(lines), [PLAN, FIND, WEATHER, SAY, ASK], effort=effort)


def keep_settled(brief: Brief, before: Brief | None, dropped: Collection[str] = ()) -> Brief:
    """Facts settled earlier, on screen or in words, outlive a new reading that did not hear them again. `dropped` are areas just turned down."""
    if any(area in dropped for area in brief.areas):  # the model may still hear them in an earlier message
        left = [area for area in brief.areas if area not in dropped]
        brief = brief.model_copy(update={"areas": left, "said": [name for name in brief.said if left or name != "areas"]})
    if before is None:
        return brief
    kept = {name: getattr(before, name) for name in before.said if name not in brief.said and name not in ("days", "start", "end")}
    if brief.moved or kept.get("date", brief.date) < brief.date and "date" not in before.said:
        kept.pop("date", None)
    if dropped and (areas := kept.pop("areas", None)) and (left := [area for area in areas if area not in dropped]):
        kept["areas"] = left
    return brief.model_copy(update={**kept, "said": list(dict.fromkeys([*brief.said, *kept]))})
