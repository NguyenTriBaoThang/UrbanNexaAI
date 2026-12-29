"""The model strikes out places that miss the meaning of the request. It never adds one."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.prompts.registry import catalog
from app.services.assistant.brief import Brief, Plan
from app.services.assistant.compose import slot_clock
from app.services.assistant.llm import Model
from app.services.assistant.pool import Spot
from app.services.place_insights import LABELS

EFFORT = "low"  # picked with scripts/check_assistant.py
_ROLE_NAMES = {
    "an_sang": "quán ăn sáng", "an_trua": "quán ăn trưa", "an_toi": "quán ăn tối", "an_vat": "ăn vặt", "ca_phe": "cà phê", "nhau": "quán nhậu", "bar": "bar",
    "nhac": "nhạc sống, sân khấu", "karaoke": "karaoke", "bao_tang": "bảo tàng", "trien_lam": "triển lãm", "tam_linh": "chùa, nhà thờ, hội quán", "tham_quan": "tham quan",
    "cong_vien": "công viên, bờ sông", "cho": "chợ", "mua_sam": "mua sắm", "vui_choi": "vui chơi", "the_thao": "thể thao", "rap_phim": "rạp phim", "thu_gian": "spa, thư giãn",
}
_LEVELS = {"tien:binh_dan": "bình dân", "tien:vua": "vừa", "tien:thoai_mai": "cao"}
TOOL = {"type": "function", "function": {"name": "duyet_cho", "description": "Gửi kết quả duyệt cho máy ghép lịch.", "parameters": {"type": "object", "properties": {
    "chang": {"type": "array", "items": {"type": "object", "properties": {
        "ma": {"type": "string", "description": "Mã chặng, ví dụ A1"},
        "giu": {"type": "array", "items": {"type": "integer"}, "description": "Số thứ tự các chỗ giữ lại, hợp nhất đứng đầu"},
        "can_tim": {"type": "string", "description": "Chỉ ghi khi giu rỗng: cần loại chỗ gì"},
    }, "required": ["ma", "giu"]}}}, "required": ["chang"]}}}


@dataclass
class Sheet:
    """One day to judge: its skeleton and, for each slot, the places on offer."""

    plan: Plan
    offers: list[list[Spot]]
    only: set[int] | None = None  # slots to ask about; None asks about all
    kept: list[list[Spot]] = field(default_factory=list)

    @property
    def asked(self) -> list[int]:
        return [i for i, spots in enumerate(self.offers) if spots and (self.only is None or i in self.only)]


def _place(spot: Spot) -> str:
    kinds = ", ".join(dict.fromkeys([*spot.keywords[:4], *(_ROLE_NAMES[role] for role in spot.roles[:2] if role in _ROLE_NAMES)]))
    levels = [name for code, name in _LEVELS.items() if code in spot.labels]
    price = {"free": "vé miễn phí", "listed": f"{spot.price.per_person_vnd or 0:,}đ một người"}.get(spot.price.basis) or (f"giá {' tới '.join(levels)}" if levels else "chưa rõ giá")
    labels = []
    for code in spot.labels:
        group = code.split(":")[0]
        if group in ("tien", "khung") or code not in LABELS:
            continue
        name = LABELS[code]["vi"].lower()
        labels.append(f"hợp {name}" if group == "ai" else f"hay {name}" if group == "ngai" else name)
    return " | ".join([spot.name, kinds, price, ", ".join(labels)])


def _hour(minutes: int) -> str:
    return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"


def _message(said: list[str], brief: Brief, sheets: list[Sheet], again: bool) -> str:
    companions = LABELS[f"ai:{brief.companions}"]["vi"].lower()
    facts = [f"{brief.travelers} người", companions, f"{brief.budget_vnd:,}đ cho cả nhóm" if brief.budget_vnd else "", "ăn chay" if brief.vegetarian else "",
             "tránh: " + ", ".join(LABELS[code]["vi"].lower() for code in brief.avoid) if brief.avoid else "", "lưu ý: " + "; ".join(brief.notes) if brief.notes else ""]
    lines = [f"Khách nói: {' / '.join(said)}", f"Đã hiểu: {brief.understood} ({'; '.join(fact for fact in facts if fact)})"]
    for sheet, letter in zip(sheets, "ABCDE"):
        clock = slot_clock(sheet.plan)
        lines.append(f"\nLỊCH {letter}: {sheet.plan.title}. {sheet.plan.idea}")
        for i in sheet.asked:
            slot = sheet.plan.slots[i]
            lines.append(f"{letter}{i + 1} ({_hour(clock[i][0])}-{_hour(clock[i][1])}) {slot.what}{f', món {slot.dish}' if slot.dish else ''}")
            lines += [f"  {n}. {_place(spot)}" for n, spot in enumerate(sheet.offers[i], 1)]
    if again:
        lines.append("\nĐây là lần tìm thứ hai, chỉ gồm những chặng còn trống. Máy đã lọc theo khu và giờ, đừng gạch vì khu. Không còn danh sách nào rộng hơn: "
                     "giữ chỗ gần đúng nhất, trừ khi nó trái điều khách tránh hoặc sai hẳn loại.")
    return "\n".join(lines)


def vet(model: Model, said: list[str], brief: Brief, sheets: list[Sheet], *, again: bool = False, effort: str = EFFORT) -> None:
    """Fill `kept` of every sheet, best match first. A slot the model did not speak of counts as struck out."""
    _, answer = model.call(catalog.get("ASSISTANT_VETTER").system_prompt, _message(said, brief, sheets, again), [TOOL], "duyet_cho", effort=effort)
    verdicts = {}
    for row in answer.get("chang") if isinstance(answer.get("chang"), list) else []:
        if isinstance(row, dict) and isinstance(row.get("giu"), list):
            verdicts[str(row.get("ma")).strip().upper()] = [n for n in dict.fromkeys(row["giu"]) if isinstance(n, int) and not isinstance(n, bool)]
    for sheet, letter in zip(sheets, "ABCDE"):
        sheet.kept = [[spots[n - 1] for n in verdicts.get(f"{letter}{i + 1}", []) if 1 <= n <= len(spots)] if i in sheet.asked else []
                      for i, spots in enumerate(sheet.offers)]
