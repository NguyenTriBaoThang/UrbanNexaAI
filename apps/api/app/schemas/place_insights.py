"""Shape and content rules of an insight bundle (what visitors say about a place, already rewritten).

Messages name the rule only: a rejected sentence must never reach a log.
"""

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator

from app.services.place_insights import DIET_LABELS, DIET_NOTE, LABELS

AREAS = {
    "q1": "Quận 1", "q3": "Quận 3", "q4": "Quận 4", "cholon": "Quận 5", "q6": "Quận 6", "q7": "Quận 7", "q8": "Quận 8",
    "q10": "Quận 10", "q11": "Quận 11", "phunhuan": "Phú Nhuận", "binhthanh": "Bình Thạnh", "tanbinh": "Tân Bình",
    "tanphu": "Tân Phú", "govap": "Gò Vấp", "thaodien": "Thảo Điền", "thuthiem": "Thủ Thiêm", "thuduc": "Thủ Đức",
    "q12": "Quận 12", "binhtan": "Bình Tân", "cuchi": "Củ Chi", "cangio": "Cần Giờ", "namsg": "Nhà Bè",
}
_ROLE_CATEGORY = {
    "ca_phe": "cafe", "cong_vien": "nature", "thu_gian": "relaxation", "homestay": "cho-o",
    **dict.fromkeys(["bao_tang", "trien_lam", "tam_linh", "tham_quan"], "tham-quan"),
    **dict.fromkeys(["cho", "mua_sam"], "shopping"),
    **dict.fromkeys(["nhau", "bar", "nhac", "karaoke", "vui_choi", "rap_phim", "the_thao"], "giai-tri"),
}


def role_category(role: str) -> str | None:
    return "an-uong" if re.fullmatch(r"an_[a-z_]+", role) else _ROLE_CATEGORY.get(role)


# Phone numbers are searched after every separator is collapsed to one space.
_PHONE = re.compile(r"(?<!\d)(?:\+?84|0) ?0?[1-9](?: ?\d){7,9}(?!\d)|\b1[89]00 ?\d{2,}")
_LINK = re.compile(r"@|http|www\.|\.(com|vn|net|org)\b|\.(me|ly)/", re.I)
_STARS = re.compile(r"\d[.,]\d\s*(sao|điểm|\*)|\b[1-5]\s?sao\b|[★⭐]", re.I)
_PLATFORM = re.compile(
    r"(?<![^\W_])(google|facebook|tiktok|lemon8|traveloka|klook|riviu|foody|shopeefood|otofun|voz|threads|youtube|instagram|tripadvisor)(?![^\W_])",
    re.I,
)


def _no_nul(text: str) -> str:
    if "\x00" in text:  # PostgreSQL refuses it halfway through the import
        raise ValueError("có ký tự NUL")
    return text


def _no_contact(text: str) -> str:
    plain = unicodedata.normalize("NFKC", text)
    if _PHONE.search(re.sub(r"[^\w+]+|_+", " ", plain)):
        raise ValueError("có số điện thoại")
    if _LINK.search(plain):
        raise ValueError("có link, email hoặc tài khoản")
    return text


def _no_source(text: str) -> str:
    plain = unicodedata.normalize("NFKC", text)
    if _STARS.search(plain):
        raise ValueError("có số sao")
    if _PLATFORM.search(plain):
        raise ValueError("có tên nền tảng")
    return text


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_no_nul)]
Contactless = Annotated[Text, AfterValidator(_no_contact)]
Story = Annotated[Contactless, AfterValidator(_no_source)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, allow_inf_nan=False)


class InsightPosition(_Strict):
    source: Literal["osm", "overture"]
    ref: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9/_-]{1,200}$")]
    license: Literal["ODbL-1.0", "CDLA-Permissive-2.0"]


class InsightPoint(_Strict):
    # Length limits follow the database columns, so a long value stops here and not halfway through the import.
    # POI.stable_key holds "insight:" + key in 120 characters.
    key: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,112}$")]
    name: Annotated[Story, Field(max_length=180)]
    lat: float = Field(ge=10.3, le=11.2, strict=True)
    lng: float = Field(ge=106.3, le=107.1, strict=True)
    address: Annotated[Contactless, Field(max_length=300)] | None
    position: InsightPosition
    area: str
    roles: list[str] = Field(min_length=1)
    labels: dict[str, Literal["ke", "suy"]]
    summary: Story
    tips: list[Story] = Field(max_length=3)
    cautions: list[Story] = Field(max_length=3)
    people_count: int = Field(ge=1, le=1_000_000, strict=True)
    latest_month: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")]
    hours_osm: Annotated[Text, Field(max_length=200)] | None
    diet_note: str | None

    @field_validator("area")
    @classmethod
    def _known_area(cls, value: str) -> str:
        if value not in AREAS:
            raise ValueError("khu lạ")
        return value

    @field_validator("roles")
    @classmethod
    def _known_roles(cls, value: list[str]) -> list[str]:
        if not all(role_category(role) for role in value):
            raise ValueError("vai lạ")
        return value

    @field_validator("labels")
    @classmethod
    def _known_labels(cls, value: dict[str, str]) -> dict[str, str]:
        if not value.keys() <= LABELS.keys():
            raise ValueError("nhãn lạ")
        if any(value.get(label, "ke") != "ke" for label in DIET_LABELS):
            raise ValueError("nhãn ăn kiêng phải có người kể")
        return value

    @field_validator("diet_note")
    @classmethod
    def _diet_note(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value not in (None, DIET_NOTE):
            raise ValueError("câu lưu ý ăn kiêng không đúng mẫu")
        if value is None and DIET_LABELS & info.data.get("labels", {}).keys():
            raise ValueError("nhãn ăn kiêng thiếu câu lưu ý")
        return value


class InsightBundle(_Strict):
    format: Literal["saigon-insights-v1"]
    generated_at: AwareDatetime
    points: list[InsightPoint]

    @field_validator("points")
    @classmethod
    def _unique_keys(cls, value: list[InsightPoint]) -> list[InsightPoint]:
        keys = [point.key for point in value]
        if repeated := sorted({key for key in keys if keys.count(key) > 1}):
            raise ValueError(f"mã trùng: {', '.join(repeated)}")
        return value
