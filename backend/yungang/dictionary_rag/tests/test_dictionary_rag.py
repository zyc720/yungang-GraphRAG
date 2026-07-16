from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from yungang.dictionary_rag.config import RAGConfig
from yungang.dictionary_rag.index import DictionaryIndexBuilder
from yungang.dictionary_rag.retriever import DictionaryHybridRetriever
from yungang.dictionary_rag.service import DictionaryRAG
from yungang.dictionary_rag.text import cave_ids_in, split_long_text, tokenize


class FakeEmbedder:
    model_name = "fake-bge-m3"

    def encode(self, texts, *, batch_size, show_progress):
        vectors = []
        for text in texts:
            vector = np.asarray(
                [
                    text.count("38"),
                    text.count("音乐") + text.count("乐器"),
                    text.count("历史"),
                    max(len(text), 1) / 1000,
                ],
                dtype=np.float32,
            )
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)
        return np.asarray(vectors, dtype=np.float32)


def write_entries(path: Path) -> None:
    rows = [
        {
            "entry_id": "ENTRY-38",
            "category": "寺院洞窟",
            "entry_title": "第38窟",
            "aliases": ["38窟", "第三十八窟"],
            "hierarchy_path": ["云冈石窟辞典", "寺院洞窟", "第38窟"],
            "cave_ids": ["第38窟"],
            "related_entries": ["音乐树"],
            "is_cave_entry": True,
            "detail_rag": {"status": "available", "name": "第38窟空间级RAG系统"},
            "text": "第38窟保存了丰富的佛教故事画面和音乐树。",
            "source": {"book": "云冈石窟辞典", "line_start": 10, "line_end": 12},
        },
        {
            "entry_id": "ENTRY-MUSIC",
            "category": "音乐舞蹈",
            "entry_title": "音乐树",
            "aliases": [],
            "hierarchy_path": ["云冈石窟辞典", "音乐舞蹈", "音乐树"],
            "cave_ids": ["第38窟"],
            "related_entries": [],
            "is_cave_entry": False,
            "text": "音乐树上雕刻演奏不同乐器的伎乐形象。",
            "source": {"book": "云冈石窟辞典", "line_start": 20, "line_end": 22},
        },
        {
            "entry_id": "ENTRY-HISTORY",
            "category": "历史",
            "entry_title": "云冈开凿历史",
            "aliases": [],
            "hierarchy_path": ["云冈石窟辞典", "历史", "云冈开凿历史"],
            "cave_ids": [],
            "related_entries": [],
            "is_cave_entry": False,
            "text": "本词条介绍云冈石窟的开凿历史。",
            "source": {"book": "云冈石窟辞典", "line_start": 30, "line_end": 31},
        },
    ]
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


class DictionaryRAGTest(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        entries_path = root / "dictionary_entries.jsonl"
        write_entries(entries_path)
        self.config = RAGConfig(
            entries_path=entries_path,
            index_dir=root / "index",
            embedding_model="fake-bge-m3",
            chunk_chars=200,
            chunk_overlap_chars=30,
            candidate_pool=20,
        )
        self.embedder = FakeEmbedder()
        DictionaryIndexBuilder(self.config, embedder=self.embedder).build(show_progress=False)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_chinese_tokenizer_and_long_text_chunking(self):
        self.assertIn("音乐", tokenize("音乐树"))
        self.assertEqual(cave_ids_in("38窟和第三十八窟"), ["第38窟"])
        chunks = split_long_text("第一句。" * 80, max_chars=200, overlap_chars=30)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 230 for chunk in chunks))

    def test_hybrid_retrieval_returns_cave_and_handoff(self):
        retriever = DictionaryHybridRetriever(self.config, embedder=self.embedder)
        result = retriever.retrieve("第38窟有什么特点", top_k=2)
        self.assertEqual(result.hits[0].entry_title, "第38窟")
        self.assertEqual(result.handoffs[0].status, "available")
        self.assertEqual(result.handoffs[0].system_name, "第38窟空间级RAG系统")

    def test_category_filter_and_extractive_answer(self):
        rag = DictionaryRAG.from_config(self.config, embedder=self.embedder)
        result = rag.ask("有哪些音乐内容", top_k=2, category="音乐舞蹈")
        self.assertEqual([hit.category for hit in result.retrieval.hits], ["音乐舞蹈"])
        self.assertIn("[词条：音乐树]", result.answer)
        self.assertFalse(result.generated)

    def test_changed_source_requires_reindex(self):
        self.config.entries_path.write_text(
            self.config.entries_path.read_text(encoding="utf-8") + "\n",
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "重新构建索引"):
            DictionaryHybridRetriever(self.config, embedder=self.embedder)


if __name__ == "__main__":
    unittest.main()
