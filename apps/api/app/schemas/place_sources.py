"""Source claims are proposals. A source URL or imported flag never verifies a POI."""

import ipaddress
import json
import math
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SOURCE_FIELDS = {
    "name": 180, "address": 300, "category": 40, "latitude": 0, "longitude": 0,
    "opening_hours": 200, "ticket_info": 200, "description": 4000,
}


def public_https_url(value: str) -> str:
    value = value.strip()
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Nguồn phải là URL HTTPS, không chứa tài khoản hoặc cổng tùy ý.")
    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in {"localhost", "localhost.localdomain"} or hostname.endswith((".local", ".internal")) or "." not in hostname:
        raise ValueError("Nguồn phải là địa chỉ công khai.")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Nguồn phải là địa chỉ công khai.")
    # These URLs are stored as citations, never fetched by the server.
    return value


class SourceClaim(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source_uri: str = Field(min_length=8, max_length=1000)
    source_type: Literal["official_website", "provider_confirmation", "government_dataset", "osm", "field_visit", "document", "other"]
    source_label: str = Field(min_length=2, max_length=180)
    license: str | None = Field(default=None, min_length=2, max_length=120)
    usage_policy: Literal["unknown", "reference_only", "redistributable"] = "unknown"
    field_values: dict[str, str | float] = Field(min_length=1, max_length=8)
    excerpt: str = Field(default="", max_length=8000)
    raw_snapshot: dict = Field(default_factory=dict)
    observed_at: datetime
    expires_at: datetime | None = None

    _source_url = field_validator("source_uri")(public_https_url)

    @field_validator("field_values", mode="before")
    @classmethod
    def validate_fields(cls, values):
        if not isinstance(values, dict) or set(values) - SOURCE_FIELDS.keys():
            raise ValueError("Chỉ nhận các trường POI được hỗ trợ.")
        result = {}
        for name, value in values.items():
            if name in {"latitude", "longitude"}:
                if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
                    raise ValueError("Tọa độ phải là số hữu hạn.")
                bound = 90 if name == "latitude" else 180
                if not -bound <= value <= bound:
                    raise ValueError("Tọa độ ngoài phạm vi WGS84.")
                result[name] = float(value)
            else:
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > SOURCE_FIELDS[name]:
                    raise ValueError(f"Giá trị {name} trống hoặc vượt giới hạn.")
                result[name] = value.strip()
        return result

    @field_validator("raw_snapshot")
    @classmethod
    def limit_snapshot(cls, value):
        if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 32000:
            raise ValueError("Bản chụp nguồn vượt 32 KB.")
        return value

    @field_validator("source_label", "excerpt", "license", mode="before")
    @classmethod
    def strip_text(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("observed_at", "expires_at")
    @classmethod
    def aware_time(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("Thời điểm phải có múi giờ.")
        return value

    @model_validator(mode="after")
    def validity(self):
        if self.observed_at > datetime.now(timezone.utc):
            raise ValueError("Ngày quan sát không được ở tương lai.")
        if self.expires_at is not None and self.expires_at <= self.observed_at:
            raise ValueError("Hạn kiểm tra lại phải sau ngày quan sát.")
        if self.usage_policy == "redistributable" and not self.license:
            raise ValueError("Nguồn cho phép phân phối phải ghi giấy phép.")
        return self


class SourceRecord(SourceClaim):
    provider: Literal["osm", "dataset", "manual"] = "dataset"
    external_id: str = Field(min_length=1, max_length=128, pattern=r"^[^\s]+$")


class SourceIntake(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str = Field(min_length=2, max_length=255)
    records: list[SourceRecord] = Field(min_length=1, max_length=100)
    dry_run: bool = False


class SourceSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    query: str = Field(min_length=2, max_length=100)
    south: float = Field(default=10.75, ge=-90, le=90)
    west: float = Field(default=106.67, ge=-180, le=180)
    north: float = Field(default=10.81, ge=-90, le=90)
    east: float = Field(default=106.73, ge=-180, le=180)
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def bounded_search(self):
        if not (0 < self.north - self.south <= 0.15 and 0 < self.east - self.west <= 0.15):
            raise ValueError("Khung tìm kiếm phải hợp lệ và tối đa 0,15 độ mỗi chiều.")
        if not self.query.strip():
            raise ValueError("Nhập tên địa điểm cần tìm.")
        return self


class AddSourceEvidence(SourceClaim):
    expected_version: int = Field(ge=1)


class SourceReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    action: Literal["approve", "reject"]
    note: str = Field(min_length=3, max_length=2000)
    checked_source: bool = False


class SourceSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    selected_evidence: dict[str, str] = Field(default_factory=dict, max_length=8)
