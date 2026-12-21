"""Pydantic schemas for cross-border POI deduplication, review queue, evaluation, and index plans (M1-44..47)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DedupScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search_radius_m: float = Field(default=250.0, gt=0.0, le=2000.0)
    duplicate_threshold: float = Field(default=0.72, ge=0.1, le=1.0)
    review_threshold: float = Field(default=0.50, ge=0.05, le=1.0)
    persist_to_queue: bool = True
    include_non_duplicates: bool = False


class DedupReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["merge", "split_distinct", "dismiss"]
    keep_poi_id: str | None = Field(default=None, min_length=1, max_length=36)
    note: str = Field(min_length=2, max_length=1000)


class LabeledPairInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    poi_a_id: str = Field(min_length=1, max_length=36)
    poi_b_id: str = Field(min_length=1, max_length=36)
    is_duplicate: bool


class DedupEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pairs: list[LabeledPairInput] = Field(min_length=1, max_length=1000)
    search_radius_m: float = Field(default=250.0, gt=0.0, le=2000.0)
    duplicate_threshold: float = Field(default=0.72, ge=0.1, le=1.0)
    review_threshold: float = Field(default=0.50, ge=0.05, le=1.0)
