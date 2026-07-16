"""Command-line entry point for indexing and querying the dictionary RAG."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json

from .config import RAGConfig
from .index import DictionaryIndexBuilder
from .service import DictionaryRAG


def print_json(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build-index", help="使用BGE-M3构建本地混合检索索引")
    build_parser.add_argument("--no-progress", action="store_true")

    for command in ("retrieve", "ask"):
        query_parser = subparsers.add_parser(command)
        query_parser.add_argument("query")
        query_parser.add_argument("--top-k", type=int, default=5)
        query_parser.add_argument("--category")

    serve_parser = subparsers.add_parser("serve", help="启动独立FastAPI服务")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8010)

    args = parser.parse_args()
    config = RAGConfig.from_env()
    if args.command == "build-index":
        print_json(DictionaryIndexBuilder(config).build(show_progress=not args.no_progress))
        return
    if args.command == "serve":
        import uvicorn

        uvicorn.run("yungang.dictionary_rag.api:app", host=args.host, port=args.port)
        return

    service = DictionaryRAG.from_config(config)
    if args.command == "retrieve":
        print_json(asdict(service.retrieve(args.query, args.top_k, args.category)))
    else:
        print_json(asdict(service.ask(args.query, args.top_k, args.category)))


if __name__ == "__main__":
    main()
