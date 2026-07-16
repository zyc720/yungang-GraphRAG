"""Standalone FastAPI application for the dictionary-wide RAG system."""

from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import RAGConfig
from .service import DictionaryRAG


app = FastAPI(
    title="云冈石窟辞典多层混合RAG",
    description="独立于单窟空间级RAG的云冈石窟全局辞典问答服务",
    version="1.0.0",
)


class QueryRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)
    category: str | None = None


@lru_cache(maxsize=1)
def get_service() -> DictionaryRAG:
    return DictionaryRAG.from_config(RAGConfig.from_env())


@app.get("/health")
def health() -> dict:
    config = RAGConfig.from_env()
    return {
        "status": "ok" if (config.index_dir / "metadata.json").exists() else "index_missing",
        "system": "yungang_dictionary_rag",
        "embedding_model": config.embedding_model,
        "index_dir": str(config.index_dir),
    }


@app.post("/retrieve")
def retrieve(request: QueryRequest) -> dict:
    try:
        return asdict(get_service().retrieve(request.query, request.top_k, request.category))
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/ask")
def ask(request: QueryRequest) -> dict:
    try:
        return asdict(get_service().ask(request.query, request.top_k, request.category))
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
