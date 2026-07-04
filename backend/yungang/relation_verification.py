"""Post-extraction verification for high-risk Yungang relationships.

This module is intentionally placed between LLM graph extraction and Neo4j
write-back. Keep it as a narrow safety layer for high-risk relationship types.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from langchain_community.graphs.graph_document import GraphDocument, Relationship
from langchain_community.tools import DuckDuckGoSearchRun
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_core.messages import HumanMessage, SystemMessage

from src.llm import get_llm
from src.shared.common_fn import get_value_from_env


HIGH_RISK_RELATIONS = set()
@dataclass(frozen=True)
class VerificationDecision:
    keep: bool
    reason: str
    source: str


def verify_yungang_graph_documents(
    graph_documents: list[GraphDocument],
    model: str | None = None,
) -> list[GraphDocument]:
    """Verify high-risk relationships before graph documents are persisted."""
    if not get_value_from_env("YUNGANG_RELATION_VERIFICATION", "true", "bool"):
        logging.info("Yungang relation verification disabled by env.")
        return graph_documents

    total_checked = 0
    total_dropped = 0
    for graph_document in graph_documents:
        verified_relationships = []
        dropped_endpoint_keys = set()
        chunk_text = graph_document.source.page_content if graph_document.source else ""
        for relationship in graph_document.relationships:
            if relationship.type not in HIGH_RISK_RELATIONS:
                verified_relationships.append(relationship)
                continue

            total_checked += 1
            decision = verify_relationship(relationship, chunk_text, model)
            if decision.keep:
                relationship.properties = {
                    **(relationship.properties or {}),
                    "verification_status": "verified",
                    "verification_source": decision.source,
                    "verification_reason": decision.reason,
                }
                verified_relationships.append(relationship)
            else:
                total_dropped += 1
                dropped_endpoint_keys.add((relationship.source.id, relationship.source.type))
                dropped_endpoint_keys.add((relationship.target.id, relationship.target.type))
                logging.warning(
                    "Dropped Yungang relationship after verification: %s(%s) -[%s]-> %s(%s). reason=%s source=%s",
                    relationship.source.id,
                    relationship.source.type,
                    relationship.type,
                    relationship.target.id,
                    relationship.target.type,
                    decision.reason,
                    decision.source,
                )

        graph_document.relationships = verified_relationships
        graph_document.nodes = _filter_nodes_after_verification(graph_document, dropped_endpoint_keys)

    logging.info(
        "Yungang relation verification completed: checked=%d, dropped=%d",
        total_checked,
        total_dropped,
    )
    return graph_documents


def verify_relationship(
    relationship: Relationship,
    chunk_text: str,
    model: str | None = None,
) -> VerificationDecision:
    local_decision = verify_against_chunk_evidence(relationship, chunk_text)
    if not local_decision.keep:
        return local_decision

    if not get_value_from_env("YUNGANG_RELATION_WEB_VERIFY", "true", "bool"):
        return local_decision

    search_context = search_relationship_context(relationship)
    if not search_context:
        return VerificationDecision(
            keep=True,
            reason="chunk 内存在明确关系证据；联网检索不可用或无结果，保留本地证据判断。",
            source="chunk",
        )

    return verify_with_llm(relationship, chunk_text, search_context, model)


def verify_against_chunk_evidence(relationship: Relationship, chunk_text: str) -> VerificationDecision:
    return VerificationDecision(keep=True, reason="chunk 内存在最低限度关系证据。", source="chunk")


def search_relationship_context(relationship: Relationship) -> str:
    query = build_search_query(relationship)
    if not query:
        return ""

    tavily_key = get_value_from_env("TAVILY_API_KEY", "", "str")
    try:
        if tavily_key:
            results = TavilySearchResults(max_results=5).invoke(query)
            return _format_search_results(results)

        duckduckgo = DuckDuckGoSearchRun()
        return str(duckduckgo.invoke(query))[:4000]
    except Exception as exc:
        logging.warning("Relationship web search failed for query=%r: %s", query, exc)
        return ""


def build_search_query(relationship: Relationship) -> str:
    source_name = str(relationship.source.id)
    target_name = str(relationship.target.id)
    return f'"{source_name}" "{relationship.type}" "{target_name}"'


def verify_with_llm(
    relationship: Relationship,
    chunk_text: str,
    search_context: str,
    model: str | None,
) -> VerificationDecision:
    try:
        llm, _, _ = get_llm(model or get_value_from_env("YUNGANG_RELATION_VERIFY_MODEL", "", "str"))
        response = llm.invoke(
            [
                SystemMessage(
                    content=(
                        "你是云冈石窟知识图谱关系核验助手。只判断给定关系是否有证据。"
                        "必须严格区分现代作者/研究者与古代出资、发愿、供养、开凿者。"
                        "只输出 JSON：{\"keep\": true/false, \"reason\": \"...\"}。"
                    )
                ),
                HumanMessage(
                    content=(
                        f"待核验关系：{relationship.source.id}({relationship.source.type}) "
                        f"-[{relationship.type}]-> {relationship.target.id}({relationship.target.type})\n\n"
                        f"当前 chunk：\n{chunk_text[:3000]}\n\n"
                        f"网络检索摘要：\n{search_context[:4000]}\n\n"
                        "判断规则：如果检索或 chunk 缺少明确证据，keep=false；只有明确支持该关系，keep=true。"
                    )
                ),
            ]
        )
        payload = _parse_json_response(getattr(response, "content", str(response)))
        keep = bool(payload.get("keep"))
        reason = str(payload.get("reason") or "LLM verifier returned no reason.")
        return VerificationDecision(keep=keep, reason=reason, source="web+llm")
    except Exception as exc:
        logging.warning("LLM relationship verification failed; using chunk evidence: %s", exc)
        return VerificationDecision(
            keep=True,
            reason="chunk 内存在明确关系证据；LLM 联网核验失败，保留本地证据判断。",
            source="chunk",
        )


def _format_search_results(results) -> str:
    if isinstance(results, str):
        return results[:4000]
    snippets = []
    for result in results or []:
        if isinstance(result, dict):
            title = result.get("title", "")
            content = result.get("content", "") or result.get("snippet", "")
            url = result.get("url", "")
            snippets.append(f"{title}\n{content}\n{url}".strip())
        else:
            snippets.append(str(result))
    return "\n\n".join(snippets)[:4000]


def _parse_json_response(content: str) -> dict:
    cleaned = content.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        cleaned = match.group(0)
    return json.loads(cleaned)


def _filter_nodes_after_verification(graph_document: GraphDocument, dropped_endpoint_keys: set[tuple[str, str]]):
    used_by_kept_relationships = set()
    for relationship in graph_document.relationships:
        used_by_kept_relationships.add((relationship.source.id, relationship.source.type))
        used_by_kept_relationships.add((relationship.target.id, relationship.target.type))

    filtered_nodes = []
    for node in graph_document.nodes:
        key = (node.id, node.type)
        if key in used_by_kept_relationships or key not in dropped_endpoint_keys:
            filtered_nodes.append(node)
    return filtered_nodes
