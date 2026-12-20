"""M3-05: Targeted, non-repetitive clarification generator with interactive chips/form specs."""

from __future__ import annotations

from app.schemas.m3_chat import ClarificationChip, ExtractedSlots


def build_targeted_clarification(
    slots: ExtractedSlots,
    *,
    language: str = "vi",
) -> tuple[str | None, list[ClarificationChip]]:
    """Ask ONLY for missing required fields or contradictions; never re-ask confirmed slots."""
    en = language == "en"
    chips: list[ClarificationChip] = []
    prompts: list[str] = []

    if "END_TIME_NOT_AFTER_START_TIME" in slots.contradictions:
        prompts.append(
            f"Giờ kết thúc ({slots.end_time}) phải sau giờ bắt đầu ({slots.start_time}). Bạn muốn điều chỉnh khung giờ thành mấy giờ?"
            if not en
            else f"End time ({slots.end_time}) must be after start time ({slots.start_time}). What time window would you like?"
        )
        chips.extend([
            ClarificationChip(field="time_window", label="09:00 – 15:00", value={"start": "09:00", "end": "15:00"}, input_type="time_range"),
            ClarificationChip(field="time_window", label="09:00 – 17:00", value={"start": "09:00", "end": "17:00"}, input_type="time_range"),
        ])

    if "BUDGET_PER_PERSON_NEEDS_GROUP_CONFIRMATION" in slots.contradictions:
        pp = slots.budget_per_person_value or 0
        if slots.group_size:
            total_est = pp * slots.group_size
            prompts.append(
                f"Bạn nêu {pp:,} ₫/người cho {slots.group_size} người — xác nhận tổng ngân sách cả nhóm là {total_est:,} ₫ nhé?"
                if not en
                else f"You mentioned {pp:,} VND/person for {slots.group_size} people — confirm total group budget {total_est:,} VND?"
            )
            chips.append(
                ClarificationChip(
                    field="budget_vnd",
                    label=f"Xác nhận tổng nhóm {total_est:,} ₫" if not en else f"Confirm group total {total_est:,} VND",
                    value=f"tổng ngân sách {total_est} vnd",
                    input_type="money",
                )
            )
        else:
            prompts.append(
                f"Bạn nêu {pp:,} ₫/người. Nhóm bạn có mấy người và tổng ngân sách cả nhóm là bao nhiêu?"
                if not en
                else f"You mentioned {pp:,} VND/person. How many people and what is the total group budget?"
            )

    if "NEGATIVE_BUDGET" in slots.contradictions:
        prompts.append("Ngân sách không thể âm. Vui lòng nhập tổng ngân sách cả nhóm (>= 0 ₫)." if not en else "Budget cannot be negative.")

    if not prompts:
        missing = slots.missing_required
        if not missing:
            return None, []
        labels_vi = {
            "trip_date": "ngày đi",
            "group_size": "số người",
            "time_window": "khung giờ (bắt đầu – kết thúc)",
            "budget_vnd": "tổng ngân sách cả nhóm",
        }
        labels_en = {
            "trip_date": "trip date",
            "group_size": "group size",
            "time_window": "time window (start – end)",
            "budget_vnd": "total group budget",
        }
        names = [labels_en[f] if en else labels_vi[f] for f in missing if f in labels_vi]
        prompts.append(
            f"Để lập Top 5 lịch trình khả thi, mình cần thêm: {', '.join(names)}."
            if not en
            else f"To build your Top 5 feasible plans, please share: {', '.join(names)}."
        )
        if "trip_date" in missing:
            chips.extend([
                ClarificationChip(field="trip_date", label="Ngày mai" if not en else "Tomorrow", value="ngày mai", input_type="date"),
                ClarificationChip(field="trip_date", label="Cuối tuần này" if not en else "This weekend", value="cuối tuần này", input_type="date"),
            ])
        if "group_size" in missing:
            chips.extend([
                ClarificationChip(field="group_size", label="2 người" if not en else "2 people", value="2 người", input_type="number"),
                ClarificationChip(field="group_size", label="4 người" if not en else "4 people", value="4 người", input_type="number"),
            ])
        if "time_window" in missing:
            chips.extend([
                ClarificationChip(field="time_window", label="09:00 – 15:00", value="từ 9h đến 15h", input_type="time_range"),
                ClarificationChip(field="time_window", label="08:30 – 17:00", value="từ 8h30 đến 17h", input_type="time_range"),
            ])
        if "budget_vnd" in missing:
            chips.extend([
                ClarificationChip(field="budget_vnd", label="500k cả nhóm", value="ngân sách 500k", input_type="money"),
                ClarificationChip(field="budget_vnd", label="1 triệu cả nhóm", value="ngân sách 1 triệu", input_type="money"),
                ClarificationChip(field="budget_vnd", label="Miễn phí (0 ₫)", value="ngân sách 0đ miễn phí", input_type="money"),
            ])

    return " ".join(prompts), chips
