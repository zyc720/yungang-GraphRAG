"""Category-aware dense and lexical hybrid retrieval."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from .config import RAGConfig
from .embedding import BGEM3Embedder, Embedder
from .index import INDEX_SCHEMA_VERSION, read_jsonl, search_text
from .models import CategoryMatch, DetailRagHandoff, IndexDocument, RetrievalResult, SearchHit
from .text import cave_ids_in, tokenize


class BM25Index:
    def __init__(self, documents: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.documents = documents
        self.k1 = k1
        self.b = b
        self.lengths = np.asarray([len(document) for document in documents], dtype=np.float32)
        self.average_length = float(self.lengths.mean()) if len(self.lengths) else 0.0
        self.term_frequencies = [Counter(document) for document in documents]
        document_frequencies: Counter[str] = Counter()
        for document in documents:
            document_frequencies.update(set(document))
        count = max(len(documents), 1)
        self.idf = {
            term: math.log(1 + (count - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequencies.items()
        }

    def score(self, query_tokens: list[str]) -> np.ndarray:
        scores = np.zeros(len(self.documents), dtype=np.float32)
        if not query_tokens or not self.average_length:
            return scores
        for index, frequencies in enumerate(self.term_frequencies):
            length_normalization = self.k1 * (
                1 - self.b + self.b * float(self.lengths[index]) / self.average_length
            )
            score = 0.0
            for term in set(query_tokens):
                frequency = frequencies.get(term, 0)
                if frequency:
                    score += self.idf.get(term, 0.0) * (
                        frequency * (self.k1 + 1) / (frequency + length_normalization)
                    )
            scores[index] = score
        return scores


def normalize_scores(scores: np.ndarray) -> np.ndarray:
    if not len(scores):
        return scores
    minimum = float(scores.min())
    maximum = float(scores.max())
    if maximum <= minimum:
        return np.zeros_like(scores)
    return (scores - minimum) / (maximum - minimum)


class DictionaryHybridRetriever:
    def __init__(self, config: RAGConfig, embedder: Embedder | None = None):
        config.validate()
        self.config = config
        self.metadata = self._load_metadata(config.index_dir / "metadata.json")
        self.documents = [
            IndexDocument.from_dict(value) for value in read_jsonl(config.index_dir / "documents.jsonl")
        ]
        self.embeddings = np.load(config.index_dir / "embeddings.npy", mmap_mode="r")
        if len(self.documents) != self.embeddings.shape[0]:
            raise ValueError("索引文档数量与嵌入向量数量不一致，请重新构建索引")
        self.embedder = embedder or BGEM3Embedder(
            config.embedding_model,
            device=config.embedding_device,
            max_seq_length=config.embedding_max_seq_length,
        )
        self.bm25 = BM25Index([tokenize(search_text(document)) for document in self.documents])
        self.categories = list(dict.fromkeys(document.category for document in self.documents if document.kind == "category"))
        self.cave_entries = {
            document.entry_title: document
            for document in self.documents
            if document.kind == "entry" and document.is_cave_entry and document.detail_rag
        }

    def _load_metadata(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"索引不存在：{path.parent}，请先运行build-index")
        metadata = json.loads(path.read_text(encoding="utf-8"))
        if metadata.get("schema_version") != INDEX_SCHEMA_VERSION:
            raise ValueError("索引版本不兼容，请重新构建索引")
        if self.config.entries_path.exists():
            current_hash = hashlib.sha256(self.config.entries_path.read_bytes()).hexdigest()
            if current_hash != metadata.get("source_sha256"):
                raise ValueError("词条表已变化，请重新构建索引")
        if metadata.get("embedding_model") != self.config.embedding_model:
            raise ValueError("嵌入模型配置与现有索引不一致，请重新构建索引")
        return metadata

    def retrieve(self, query: str, top_k: int = 5, category: str | None = None) -> RetrievalResult:
        query = query.strip()
        if not query:
            raise ValueError("查询内容不能为空")
        if top_k < 1 or top_k > 50:
            raise ValueError("top_k必须在1到50之间")
        if category and category not in self.categories:
            raise ValueError(f"未知分类：{category}")

        query_vector = self.embedder.encode([query], batch_size=1, show_progress=False)[0]
        dense_scores = normalize_scores(np.asarray(self.embeddings @ query_vector, dtype=np.float32))
        lexical_scores = normalize_scores(self.bm25.score(tokenize(query)))
        weight_sum = self.config.dense_weight + self.config.lexical_weight
        combined = (
            dense_scores * (self.config.dense_weight / weight_sum)
            + lexical_scores * (self.config.lexical_weight / weight_sum)
        )

        category_matches = self._category_matches(combined)
        query_caves = set(cave_ids_in(query))
        compact_query = "".join(query.lower().split())
        ranked_indices = np.argsort(combined)[::-1]
        if category:
            candidate_indices = [
                int(index)
                for index in ranked_indices
                if self.documents[int(index)].kind == "entry"
                and self.documents[int(index)].category == category
            ][: max(self.config.candidate_pool, top_k)]
        else:
            candidate_set = set(int(index) for index in ranked_indices[: max(self.config.candidate_pool, top_k)])
            for index, document in enumerate(self.documents):
                if document.kind != "entry":
                    continue
                normalized_names = {
                    "".join((document.entry_title or "").lower().split()),
                    *("".join(alias.lower().split()) for alias in document.aliases),
                }
                if compact_query in normalized_names or query_caves.intersection(document.cave_ids):
                    candidate_set.add(index)
            candidate_indices = sorted(candidate_set, key=lambda index: combined[index], reverse=True)
        best_by_entry: dict[str, tuple[float, IndexDocument]] = {}

        category_boosts = {
            match.category: 0.08 * match.score / (rank + 1)
            for rank, match in enumerate(category_matches)
        }
        for index in candidate_indices:
            document = self.documents[int(index)]
            if document.kind != "entry" or not document.entry_id or not document.entry_title:
                continue
            if category and document.category != category:
                continue
            score = float(combined[int(index)]) + category_boosts.get(document.category, 0.0)
            normalized_names = {
                "".join(document.entry_title.lower().split()),
                *("".join(alias.lower().split()) for alias in document.aliases),
            }
            if compact_query in normalized_names:
                score += 0.4
            elif any(name and name in compact_query for name in normalized_names):
                score += 0.15
            document_caves = set(document.cave_ids)
            if query_caves & document_caves:
                score += 0.12
            if document.entry_title in query_caves:
                score += 0.4
            if document.category in query:
                score += 0.2

            previous = best_by_entry.get(document.entry_id)
            if previous is None or score > previous[0]:
                best_by_entry[document.entry_id] = (score, document)

        ranked = sorted(best_by_entry.values(), key=lambda item: item[0], reverse=True)[:top_k]
        hits = [self._search_hit(score, document) for score, document in ranked]
        return RetrievalResult(
            query=query,
            category_matches=category_matches[:3],
            hits=hits,
            handoffs=self._handoffs(query_caves),
        )

    def _category_matches(self, scores: np.ndarray) -> list[CategoryMatch]:
        matches = [
            CategoryMatch(category=document.category, score=float(scores[index]))
            for index, document in enumerate(self.documents)
            if document.kind == "category"
        ]
        return sorted(matches, key=lambda match: match.score, reverse=True)

    def _search_hit(self, score: float, document: IndexDocument) -> SearchHit:
        return SearchHit(
            entry_id=document.entry_id or "",
            entry_title=document.entry_title or "",
            category=document.category,
            text=document.text,
            score=round(score, 6),
            hierarchy_path=document.hierarchy_path,
            cave_ids=document.cave_ids,
            related_entries=document.related_entries,
            source=document.source or {},
            chunk_index=document.chunk_index,
        )

    def _handoffs(self, cave_ids: set[str]) -> list[DetailRagHandoff]:
        handoffs: list[DetailRagHandoff] = []
        seen_systems: set[str] = set()
        for cave_id in sorted(cave_ids):
            document = self.cave_entries.get(cave_id)
            if not document or not document.detail_rag:
                continue
            system_name = document.detail_rag["name"]
            if system_name in seen_systems:
                continue
            seen_systems.add(system_name)
            status = document.detail_rag["status"]
            if status == "available":
                message = f"更详细的空间结构、造像位置与图文信息，请参见{system_name}。"
            else:
                message = f"当前提供《云冈石窟辞典》概览；{system_name}尚待建设。"
            handoffs.append(
                DetailRagHandoff(
                    cave_id=cave_id,
                    status=status,
                    system_name=system_name,
                    message=message,
                )
            )
        return handoffs
