"""Pydantic schema for the Yungang dictionary entry table."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceRef(StrictModel):
    book: str = "云冈石窟辞典"
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)

    @model_validator(mode="after")
    def validate_lines(self) -> "SourceRef":
        if self.line_end < self.line_start:
            raise ValueError("line_end must be greater than or equal to line_start")
        return self


class DetailRag(StrictModel):
    status: Literal["available", "planned"]
    name: str


class DictionaryEntry(StrictModel):
    entry_id: str
    category: str
    entry_title: str
    aliases: list[str] = Field(default_factory=list)
    hierarchy_path: list[str] = Field(min_length=3, max_length=3)
    cave_ids: list[str] = Field(default_factory=list)
    related_entries: list[str] = Field(default_factory=list)
    is_cave_entry: bool = False
    detail_rag: DetailRag | None = None
    text: str = Field(min_length=1)
    source: SourceRef

    @model_validator(mode="after")
    def validate_hierarchy_and_detail_rag(self) -> "DictionaryEntry":
        expected_path = ["云冈石窟辞典", self.category, self.entry_title]
        if self.hierarchy_path != expected_path:
            raise ValueError(f"hierarchy_path must equal {expected_path!r}")
        if self.is_cave_entry and not self.cave_ids:
            raise ValueError("cave entries must contain at least one cave_id")
        if self.detail_rag is not None and not self.is_cave_entry:
            raise ValueError("detail_rag is only valid for cave entries")
        return self
