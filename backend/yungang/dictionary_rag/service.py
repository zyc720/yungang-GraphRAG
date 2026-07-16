"""High-level dictionary RAG service."""

from __future__ import annotations

from .config import RAGConfig
from .embedding import Embedder
from .generation import (
    AnswerGenerator,
    OpenAICompatibleGenerator,
    build_context,
    extractive_fallback,
)
from .models import AnswerResult, RetrievalResult
from .retriever import DictionaryHybridRetriever


class DictionaryRAG:
    def __init__(self, retriever: DictionaryHybridRetriever, generator: AnswerGenerator | None = None):
        self.retriever = retriever
        self.generator = generator

    @classmethod
    def from_config(cls, config: RAGConfig, embedder: Embedder | None = None) -> "DictionaryRAG":
        retriever = DictionaryHybridRetriever(config, embedder=embedder)
        generator = None
        if config.llm_model:
            generator = OpenAICompatibleGenerator(
                model=config.llm_model,
                base_url=config.llm_base_url,
                api_key=config.llm_api_key,
            )
        return cls(retriever=retriever, generator=generator)

    def retrieve(self, query: str, top_k: int = 5, category: str | None = None) -> RetrievalResult:
        return self.retriever.retrieve(query=query, top_k=top_k, category=category)

    def ask(self, query: str, top_k: int = 5, category: str | None = None) -> AnswerResult:
        retrieval = self.retrieve(query=query, top_k=top_k, category=category)
        if self.generator:
            answer = self.generator.generate(query, build_context(retrieval))
            generated = True
        else:
            answer = extractive_fallback(retrieval)
            generated = False

        handoff_messages = [handoff.message for handoff in retrieval.handoffs]
        if handoff_messages:
            answer = answer.rstrip() + "\n\n" + "\n".join(handoff_messages)
        return AnswerResult(query=query, answer=answer, retrieval=retrieval, generated=generated)
