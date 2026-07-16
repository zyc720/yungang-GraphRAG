"""Persistent index builder for the dictionary-wide RAG system."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from .config import RAGConfig
from .embedding import BGEM3Embedder, Embedder
from .models import IndexDocument
from .text import split_long_text


INDEX_SCHEMA_VERSION = "1.0.0"


def read_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: JSON格式错误") from exc


def search_text(document: IndexDocument) -> str:
    if document.kind == "category":
        return document.text
    aliases = "、".join(document.aliases)
    cave_ids = "、".join(document.cave_ids)
    related = "、".join(document.related_entries)
    return (
        f"分类：{document.category}\n"
        f"词条：{document.entry_title or ''}\n"
        f"别名：{aliases}\n"
        f"相关洞窟：{cave_ids}\n"
        f"关联词条：{related}\n"
        f"正文：{document.text}"
    )


def build_documents(entries: list[dict[str, Any]], config: RAGConfig) -> list[IndexDocument]:
    by_category: dict[str, list[str]] = defaultdict(list)
    documents: list[IndexDocument] = []

    for entry in entries:
        required = {"entry_id", "category", "entry_title", "hierarchy_path", "text", "source"}
        missing = required - entry.keys()
        if missing:
            raise ValueError(f"词条{entry.get('entry_id', '<unknown>')}缺少字段：{sorted(missing)}")
        by_category[entry["category"]].append(entry["entry_title"])
        chunks = split_long_text(entry["text"], config.chunk_chars, config.chunk_overlap_chars)
        for chunk_index, chunk in enumerate(chunks):
            document_id = entry["entry_id"] if len(chunks) == 1 else f"{entry['entry_id']}#chunk-{chunk_index}"
            documents.append(
                IndexDocument(
                    document_id=document_id,
                    kind="entry",
                    text=chunk,
                    category=entry["category"],
                    entry_id=entry["entry_id"],
                    entry_title=entry["entry_title"],
                    hierarchy_path=entry["hierarchy_path"],
                    aliases=entry.get("aliases", []),
                    cave_ids=entry.get("cave_ids", []),
                    related_entries=entry.get("related_entries", []),
                    is_cave_entry=entry.get("is_cave_entry", False),
                    detail_rag=entry.get("detail_rag"),
                    source=entry["source"],
                    chunk_index=chunk_index if len(chunks) > 1 else None,
                )
            )

    category_documents = [
        IndexDocument(
            document_id=f"YGD-CATEGORY-{index:02d}",
            kind="category",
            category=category,
            text=f"云冈石窟辞典分类：{category}。主要词条：{'、'.join(titles[:120])}",
            hierarchy_path=["云冈石窟辞典", category],
        )
        for index, (category, titles) in enumerate(by_category.items(), 1)
    ]
    return category_documents + documents


def write_documents(path: Path, documents: list[IndexDocument]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for document in documents:
            handle.write(json.dumps(document.to_dict(), ensure_ascii=False, separators=(",", ":")) + "\n")


class DictionaryIndexBuilder:
    def __init__(self, config: RAGConfig, embedder: Embedder | None = None):
        config.validate()
        self.config = config
        self.embedder = embedder or BGEM3Embedder(
            config.embedding_model,
            device=config.embedding_device,
            max_seq_length=config.embedding_max_seq_length,
        )

    def build(self, show_progress: bool = True) -> dict[str, Any]:
        if not self.config.entries_path.exists():
            raise FileNotFoundError(f"词条表不存在：{self.config.entries_path}")

        entries = list(read_jsonl(self.config.entries_path))
        documents = build_documents(entries, self.config)
        vectors = self.embedder.encode(
            [search_text(document) for document in documents],
            batch_size=self.config.embedding_batch_size,
            show_progress=show_progress,
        )
        if vectors.ndim != 2 or vectors.shape[0] != len(documents):
            raise ValueError("嵌入模型返回的向量数量或维度不正确")

        self.config.index_dir.mkdir(parents=True, exist_ok=True)
        write_documents(self.config.index_dir / "documents.jsonl", documents)
        np.save(self.config.index_dir / "embeddings.npy", np.asarray(vectors, dtype=np.float32))

        source_hash = hashlib.sha256(self.config.entries_path.read_bytes()).hexdigest()
        metadata = {
            "schema_version": INDEX_SCHEMA_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "source": str(self.config.entries_path),
            "source_sha256": source_hash,
            "embedding_model": self.embedder.model_name,
            "embedding_dimension": int(vectors.shape[1]),
            "entries": len(entries),
            "documents": len(documents),
            "category_documents": sum(document.kind == "category" for document in documents),
            "entry_documents": sum(document.kind == "entry" for document in documents),
            "chunk_chars": self.config.chunk_chars,
            "chunk_overlap_chars": self.config.chunk_overlap_chars,
        }
        (self.config.index_dir / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return metadata
