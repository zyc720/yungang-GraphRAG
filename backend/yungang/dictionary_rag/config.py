"""Configuration for the Yungang dictionary-wide RAG system."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RAGConfig:
    entries_path: Path = BACKEND_DIR / "Knowledge_lib" / "output" / "dictionary_entries.jsonl"
    index_dir: Path = BACKEND_DIR / "vector_store" / "yungang_dictionary"
    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str | None = None
    embedding_batch_size: int = 16
    embedding_max_seq_length: int = 1024
    chunk_chars: int = 900
    chunk_overlap_chars: int = 120
    dense_weight: float = 0.6
    lexical_weight: float = 0.4
    candidate_pool: int = 80
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str | None = None

    @classmethod
    def from_env(cls) -> "RAGConfig":
        return cls(
            entries_path=Path(os.getenv("YUNGANG_DICTIONARY_ENTRIES", cls.entries_path)),
            index_dir=Path(os.getenv("YUNGANG_DICTIONARY_INDEX", cls.index_dir)),
            embedding_model=os.getenv("YUNGANG_DICTIONARY_EMBEDDING_MODEL", "BAAI/bge-m3"),
            embedding_device=os.getenv("YUNGANG_DICTIONARY_EMBEDDING_DEVICE") or None,
            embedding_batch_size=int(os.getenv("YUNGANG_DICTIONARY_EMBEDDING_BATCH_SIZE", "16")),
            embedding_max_seq_length=int(os.getenv("YUNGANG_DICTIONARY_EMBEDDING_MAX_LENGTH", "1024")),
            chunk_chars=int(os.getenv("YUNGANG_DICTIONARY_CHUNK_CHARS", "900")),
            chunk_overlap_chars=int(os.getenv("YUNGANG_DICTIONARY_CHUNK_OVERLAP", "120")),
            dense_weight=float(os.getenv("YUNGANG_DICTIONARY_DENSE_WEIGHT", "0.6")),
            lexical_weight=float(os.getenv("YUNGANG_DICTIONARY_LEXICAL_WEIGHT", "0.4")),
            candidate_pool=int(os.getenv("YUNGANG_DICTIONARY_CANDIDATE_POOL", "80")),
            llm_base_url=os.getenv("YUNGANG_DICTIONARY_LLM_BASE_URL") or None,
            llm_api_key=os.getenv("YUNGANG_DICTIONARY_LLM_API_KEY") or None,
            llm_model=os.getenv("YUNGANG_DICTIONARY_LLM_MODEL") or None,
        )

    def validate(self) -> None:
        if self.chunk_chars < 200:
            raise ValueError("chunk_chars不能小于200")
        if not 0 <= self.chunk_overlap_chars < self.chunk_chars:
            raise ValueError("chunk_overlap_chars必须大于等于0且小于chunk_chars")
        if self.dense_weight < 0 or self.lexical_weight < 0:
            raise ValueError("检索权重不能为负数")
        if self.dense_weight + self.lexical_weight <= 0:
            raise ValueError("至少需要启用一种检索方式")
