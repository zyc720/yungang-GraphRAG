"""Data models shared by indexing, retrieval and API layers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class IndexDocument:
    document_id: str
    kind: Literal["category", "entry"]
    text: str
    category: str
    entry_id: str | None = None
    entry_title: str | None = None
    hierarchy_path: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    cave_ids: list[str] = field(default_factory=list)
    related_entries: list[str] = field(default_factory=list)
    is_cave_entry: bool = False
    detail_rag: dict[str, str] | None = None
    source: dict[str, Any] | None = None
    chunk_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "IndexDocument":
        return cls(**value)


@dataclass(frozen=True)
class CategoryMatch:
    category: str
    score: float


@dataclass(frozen=True)
class SearchHit:
    entry_id: str
    entry_title: str
    category: str
    text: str
    score: float
    hierarchy_path: list[str]
    cave_ids: list[str]
    related_entries: list[str]
    source: dict[str, Any]
    chunk_index: int | None = None


@dataclass(frozen=True)
class DetailRagHandoff:
    cave_id: str
    status: Literal["available", "planned"]
    system_name: str
    message: str


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    category_matches: list[CategoryMatch]
    hits: list[SearchHit]
    handoffs: list[DetailRagHandoff]


@dataclass(frozen=True)
class AnswerResult:
    query: str
    answer: str
    retrieval: RetrievalResult
    generated: bool
