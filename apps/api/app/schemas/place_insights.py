"""Shape and content rules of an insight bundle (what visitors say about a place, already rewritten).

Messages name the rule only: a rejected sentence must never reach a log.
"""

import re
import unicodedata
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, ValidationInfo, field_validator, model_validator

from app.db.types import to_local_datetime
from app.services.place_insights import DIET_LABELS, DIET_NOTE, LABELS

AREAS = {
    "q1": "Quận 1", "q3": "Quận 3", "q4": "Quận 4", "cholon": "Quận 5", "q6": "Quận 6", "q7": "Quận 7", "q8": "Quận 8",
    "q10": "Quận 10", "q11": "Quận 11", "phunhuan": "Phú Nhuận", "binhthanh": "Bình Thạnh", "tanbinh": "Tân Bình",
    "tanphu": "Tân Phú", "govap": "Gò Vấp", "thaodien": "Thảo Điền", "thuthiem": "Thủ Thiêm", "thuduc": "Thủ Đức",
    "q12": "Quận 12", "binhtan": "Bình Tân", "cuchi": "Củ Chi", "cangio": "Cần Giờ", "namsg": "Nhà Bè",
}
# The first role of a point decides the category of the place it creates.
ROLE_CATEGORY = {
    "ca_phe": "cafe", "cong_vien": "nature", "thu_gian": "relaxation", "homestay": "cho-o",
    **dict.fromkeys(["an_sang", "an_trua", "an_toi", "an_vat"], "an-uong"),
    **dict.fromkeys(["bao_tang", "trien_lam", "tam_linh", "tham_quan"], "tham-quan"),
    **dict.fromkeys(["cho", "mua_sam"], "shopping"),
    **dict.fromkeys(["nhau", "bar", "nhac", "karaoke", "vui_choi", "rap_phim", "the_thao"], "giai-tri"),
}

# Shapes of Vietnamese numbers. Commas, colons and slashes do not join digits, so hours, bus lists and alleys pass.
_GAP = r"[\s.()_·–-]{0,3}"
_PHONE = re.compile(
    rf"""
    (?<!\d)
    (?<!\d[.,](?=\d{{3}}(?!\d)))                                  # inside a price: 120.090.000
    (?<!\b\d\d[.-](?=\d\d[.-]))                                  # inside a date: 02-09-2026
    (?!\d\d[.-]\d\d[.-](?:19|20)\d\d(?!\d)(?![\s.-]?\d{{3}}(?!\d)))  # a date
    (?:(?:\+|00)?84{_GAP}(?:0{_GAP})?|0{_GAP})[1-9](?:{_GAP}\d){{8,9}}(?!\d)
    | (?<!\d)0[1-9]\d\d[,/]\s?\d{{3}}[,/]\s?\d{{3}}(?!\d)
    | (?<!\d)(?<!\d[.,])1[89]00(?!0+(?!\d))(?!-(?:1[89]|20)\d\d(?!\d))(?:[\s.-]?\d){{4}}(?:(?:[\s.-]?\d){{2}})?(?!\d)
    """,
    re.X,
)
_LINK = re.compile(
    r"@|http|www\."
    r"|[^\W_]\.(?:com|vn|net|org|info|edu|gov|biz|shop|store|page|site|online|website|link|app|io|gl|ee|asia|xyz)(?![^\W_])"
    r"|[^\W_]\.(?!hcm/)[a-z]{2,}/",
    re.I,
)
_STARS = re.compile(
    r"\d[.,]\d\s*(?:sao|điểm|\*)|\b[1-5]\s?sao\b|[★⭐]|(?<![\d.,])\d[.,]\d\s*(?:/|trên)\s*(?:5|10)(?!\d)|\b[1-5]\s*(?:/|trên)\s*5\s*điểm",
    re.I,
)
_GLUE = r"[\W_]{0,3}"  # "Tik Tok", "You-Tube"
_PLATFORM = re.compile(
    rf"google|face{_GLUE}book|tik{_GLUE}tok|lemon{_GLUE}8|traveloka|klook|shopee{_GLUE}food|oto{_GLUE}fun|you{_GLUE}tube|instagram|trip{_GLUE}advisor"
    r"|(?<![^\W_])(?:riviu|foody|voz|threads|fb)(?![^\W_])",
    re.I,
)


def _plain(text: str) -> str:
    """Text as a reader sees it: compatibility forms folded, invisible characters gone."""
    return "".join(char for char in unicodedata.normalize("NFKC", text) if unicodedata.category(char) != "Cf")


def _no_nul(text: str) -> str:
    if "\x00" in text:  # PostgreSQL refuses it halfway through the import
        raise ValueError("có ký tự NUL")
    return text


def _no_contact(text: str) -> str:
    plain = _plain(text)
    if _PHONE.search(plain):
        raise ValueError("có số điện thoại")
    if _LINK.search(plain):
        raise ValueError("có link, email hoặc tài khoản")
    return text


def _no_source(text: str) -> str:
    plain = _plain(text)
    if _STARS.search(plain):
        raise ValueError("có số sao")
    if _PLATFORM.search(plain):
        raise ValueError("có tên nền tảng")
    return text


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1), AfterValidator(_no_nul)]
Contactless = Annotated[Text, AfterValidator(_no_contact)]
Story = Annotated[Contactless, AfterValidator(_no_source)]
_HOURS = (
    r"(?i)^(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|week|easter|days?|sunrise|sunset|dawn|dusk"
    r"|open|closed|off|unknown|[0-9 :;,+/|()\[\]-])+$"
)
_REF = {"osm": r"(?:node|way|relation)/[0-9]{1,20}", "overture": r"[0-9a-f-]{32,36}"}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, allow_inf_nan=False)


class InsightPosition(StrictModel):
    source: Literal["osm", "overture"]
    ref: str
    license: Literal["ODbL-1.0", "CDLA-Permissive-2.0"]

    @field_validator("ref")
    @classmethod
    def _ref_of_source(cls, value: str, info: ValidationInfo) -> str:
        source = info.data.get("source")  # missing when the source itself was refused
        if source and not re.fullmatch(_REF[source], value):
            raise ValueError("mã vị trí không đúng dạng của nguồn")
        return value


class PlaceInsightRead(BaseModel):
    """What travelers see of a stored insight. Import bookkeeping stays out."""

    model_config = ConfigDict(from_attributes=True)

    summary: str | None  # None until somebody has written the place up; its labels and position still stand
    tips: list[str]
    cautions: list[str]
    labels: dict[str, Literal["ke", "suy"]]
    people_count: int
    latest_month: str | None
    diet_note: str | None
    position: InsightPosition


class InsightPoint(StrictModel):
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
    summary: Story | None
    tips: list[Story] = Field(max_length=3)
    cautions: list[Story] = Field(max_length=3)
    people_count: int = Field(ge=0, le=1_000_000, strict=True)
    latest_month: Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")] | None
    keywords: list[Annotated[Story, Field(max_length=60)]] = Field(default=[], max_length=12)  # dishes and things to do there
    outdoor: bool | None = None
    hours_osm: Annotated[Story, StringConstraints(pattern=_HOURS, max_length=200)] | None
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
        if not set(value) <= ROLE_CATEGORY.keys():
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

    @model_validator(mode="after")
    def _told_by_somebody(self):
        if not self.people_count and (self.summary or self.tips or self.cautions or "ke" in self.labels.values()):
            raise ValueError("có lời kể mà không có người kể")
        if (self.people_count == 0) != (self.latest_month is None):
            raise ValueError("tháng gần nhất phải đi cùng người kể")
        return self


class InsightBundle(StrictModel):
    format: Literal["saigon-insights-v1"]
    generated_at: AwareDatetime
    points: list[InsightPoint]

    @field_validator("points")
    @classmethod
    def _check_points(cls, value: list[InsightPoint], info: ValidationInfo) -> list[InsightPoint]:
        keys = [point.key for point in value]
        if repeated := sorted({key for key in keys if keys.count(key) > 1}):
            raise ValueError(f"mã trùng: {', '.join(repeated)}")
        if generated_at := info.data.get("generated_at"):
            month = to_local_datetime(generated_at).strftime("%Y-%m")
            if late := [point.key for point in value if point.latest_month and point.latest_month > month]:
                raise ValueError(f"latest_month sau tháng tạo gói: {', '.join(late)}")
        return value
