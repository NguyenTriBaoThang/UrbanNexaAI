"""M3-05: Targeted, non-repetitive clarification generator with interactive chips/form specs."""

from __future__ import annotations

from app.schemas.m3_chat import ClarificationChip, ExtractedSlots


def _day_chips(en: bool) -> list[ClarificationChip]:
    return [
        ClarificationChip(field="trip_date", label=label, value=label.lower(), input_type="date")
        for label in (("Tomorrow", "This weekend") if en else ("Ngày mai", "Cuối tuần này"))
    ]


def _time_chips(en: bool) -> list[ClarificationChip]:
    return [
        ClarificationChip(
            field="time_window", label=f"{start} – {end}", input_type="time_range",
            value=f"from {start} to {end}" if en else f"từ {start} đến {end}",
        )
        for start, end in (("09:00", "15:00"), ("18:00", "22:00"))
    ]


def budget_chips(group_size: int, *, language: str = "vi") -> list[ClarificationChip]:
    """Ways to replace the budget the chat assumed."""
    en = language == "en"
    totals = [per_person * group_size for per_person in (150_000, 500_000, 1_000_000)]
    return [
        ClarificationChip(
            field="budget_vnd", input_type="money", value=f"{'budget' if en else 'ngân sách'} {total} vnd",
            label=f"{total:,} VND for the group" if en else f"{total:,}đ cả nhóm".replace(",", "."),
        )
        for total in totals
    ]


# What to type when an answer could not be read.
_EXAMPLES = {
    "trip_date": ("“ngày mai” hoặc “27/12”", '"tomorrow" or "27/12"'),
    "time_window": ("“từ 18h đến 22h”", '"from 18:00 to 22:00"'),
    "group_size": ("“4 người”", '"4 people"'),
    "budget_vnd": ("“ngân sách 1 triệu”", '"budget 1000000 vnd"'),
}


def asked_field(chips: list[ClarificationChip]) -> str:
    return chips[0].field if chips else "budget_vnd"


def ask_again(question: str, chips: list[ClarificationChip], *, language: str = "vi") -> str:
    vi, en = _EXAMPLES[asked_field(chips)]
    return f"{question} For example: {en}." if language == "en" else f"{question} Ví dụ: {vi}."


def build_targeted_clarification(
    slots: ExtractedSlots,
    *,
    language: str = "vi",
) -> tuple[str | None, list[ClarificationChip]]:
    """Ask ONE question about the first thing a plan still needs; never re-ask confirmed slots."""
    en = language == "en"
    if "NEGATIVE_BUDGET" in slots.contradictions:  # no chips: nobody knows the total but the visitor
        return ("Budget cannot be negative. What is the total for the group?" if en
                else "Ngân sách không thể âm. Tổng ngân sách cả nhóm là bao nhiêu?"), []
    if "DATE_INVALID" in slots.contradictions:
        return ("That day is not in the calendar. Which day would you like to go?" if en
                else "Ngày đó không có trong lịch. Bạn muốn đi ngày nào?"), _day_chips(en)
    if "DATE_PASSED" in slots.contradictions:
        return ("That day has passed. Which other day suits you?" if en
                else "Ngày đó đã qua. Bạn muốn đi ngày nào khác?"), _day_chips(en)
    if "TIME_WINDOW_PASSED" in slots.contradictions:
        return ("There is not enough time left today for those hours. Which other day suits you?" if en
                else "Hôm nay không còn đủ thời gian cho khung giờ đó. Bạn muốn đi ngày nào khác?"), _day_chips(en)
    if "trip_date" in slots.missing_required:
        return "Which day would you like to go?" if en else "Bạn muốn đi ngày nào?", _day_chips(en)
    if "END_TIME_NOT_AFTER_START_TIME" in slots.contradictions:
        return (
            f"End time ({slots.end_time}) must be after start time ({slots.start_time}). What time window would you like?"
            if en
            else f"Giờ kết thúc ({slots.end_time}) phải sau giờ bắt đầu ({slots.start_time}). Bạn muốn đi từ mấy giờ đến mấy giờ?"
        ), _time_chips(en)
    if "TIME_WINDOW_UNCLEAR" in slots.contradictions:
        return ("I could not fit those hours, and a trip ends by 23:59. What time will you start and finish?" if en
                else "Mình chưa xếp được khung giờ đó, lịch trình kết thúc muộn nhất lúc 23:59. Bạn muốn đi từ mấy giờ đến mấy giờ?"), _time_chips(en)
    if "TIME_WINDOW_TOO_SHORT" in slots.contradictions:
        return (
            f"{slots.start_time} to {slots.end_time} is too short for a trip. What time will you start and finish?" if en
            else f"Từ {slots.start_time} đến {slots.end_time} quá ngắn để xếp lịch. Bạn muốn đi từ mấy giờ đến mấy giờ?"
        ), _time_chips(en)
    if "time_window" in slots.missing_required:
        return ("What time will you start and finish?" if en else "Bạn muốn đi từ mấy giờ đến mấy giờ?"), _time_chips(en)
    if "group_size" in slots.missing_required:
        return ("How many people are going?" if en else "Nhóm bạn có mấy người?"), [
            ClarificationChip(field="group_size", label=label, value=label, input_type="number")
            for label in (f"{count} {'people' if en else 'người'}" for count in (2, 4))
        ]
    if "BUDGET_PER_PERSON_NEEDS_GROUP_CONFIRMATION" in slots.contradictions and slots.group_size:
        per_person = slots.budget_per_person_value or 0
        total = per_person * slots.group_size
        return (
            f"You mentioned {per_person:,} VND/person for {slots.group_size} people — confirm total group budget {total:,} VND?"
            if en
            else f"Bạn nêu {per_person:,} ₫/người cho {slots.group_size} người — xác nhận tổng ngân sách cả nhóm là {total:,} ₫ nhé?"
        ), [ClarificationChip(
            field="budget_vnd", input_type="money", value=f"{'total budget' if en else 'tổng ngân sách'} {total} vnd",
            label=f"Confirm group total {total:,} VND" if en else f"Xác nhận tổng nhóm {total:,} ₫",
        )]
    return None, []
