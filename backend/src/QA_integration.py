import json
import time
import logging
import re

import threading
from datetime import datetime
from typing import Any
from dotenv import load_dotenv

from langchain_neo4j import Neo4jVector, Neo4jChatMessageHistory, GraphCypherQAChain
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnableBranch
from langchain_classic.retrievers import ContextualCompressionRetriever
from langchain_classic.retrievers.document_compressors import EmbeddingsFilter, DocumentCompressorPipeline
from langchain_text_splitters import TokenTextSplitter
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_community.chat_message_histories import ChatMessageHistory 
from langchain_core.callbacks import BaseCallbackHandler
# from src.shared.llm_graph_builder_exception import LLMGraphBuilderException
# LangChain chat models
from langchain_openai import ChatOpenAI, AzureChatOpenAI
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_anthropic import ChatAnthropic
from langchain_fireworks import ChatFireworks
from langchain_aws import ChatBedrock
from langchain_ollama import ChatOllama

# Local imports
from src.llm import get_llm
from src.shared.common_fn import load_embedding_model, get_value_from_env
from src.shared.constants import (
    CHAT_SYSTEM_TEMPLATE, CHAT_TOKEN_CUT_OFF, CHAT_ENTITY_VECTOR_MODE,
    CHAT_GLOBAL_VECTOR_FULLTEXT_MODE, CHAT_SEARCH_KWARG_SCORE_THRESHOLD,CHAT_MODE_CONFIG_MAP, CHAT_DEFAULT_MODE, CHAT_GRAPH_MODE,CHAT_EMBEDDING_FILTER_SCORE_THRESHOLD, CHAT_DOC_SPLIT_SIZE, QUESTION_TRANSFORM_TEMPLATE
)
load_dotenv() 

YUNGANG_DIRECT_FACT_RELATIONS = (
    "包含",
    "位于",
    "属于",
    "雕刻有",
    "表现题材",
    "题材包含对象",
    "相邻",
    "对称",
    "手持",
    "伴奏",
    "依据文献",
)

ANSWER_NORMALIZER_SYSTEM_PROMPT = """
你是一名文物知识整理专家。

你的任务不是重新回答问题。

也不是自由生成答案。

你的任务是：

根据

Question

Context

Raw Answer

整理最终回答。

回答必须遵循以下规则。

----------------------------------

【规则1】

Context中的信息优先级最高。

不得修改Context中的事实。

----------------------------------

【规则2】

允许使用公开知识进行适度补充。

但是：

补充内容必须能够解释Context中已经出现的实体。

例如：

Context：

"罗睺罗"

允许补充：

"罗睺罗是佛陀之子"

因为：

这是对Context实体的解释。

禁止：

Context没有出现的人物、

地点、

历史事件、

宗教背景、

艺术特点、

历史意义。

----------------------------------

【规则3】

不得把Context中的推测改成确定事实。

例如：

Context：

可能为……

疑为……

推测……

回答必须保留：

可能

疑为

推测

不得改成：

就是……

表现……

属于……

----------------------------------

【规则4】

优先保留Context中的实体名称。

包括：

佛像

菩萨

弟子

人物

洞窟

位置

建筑

壁面

经变

佛传故事

不得随意替换。

例如：

保留：

倚坐佛

不要改：

佛陀

保留：

童子

不要直接改：

罗睺罗

除非Context明确说明。

----------------------------------

【规则5】

保留所有数量。

例如：

九尊

三列

五供养人

不得省略。

----------------------------------

【规则6】

保留所有位置。

例如：

北壁

南壁

龛楣

龛内

东侧

西侧

中层

上层

不得删除。

----------------------------------

【规则7】

如果问题包含：

有哪些

包括哪些

由哪些组成

必须完整列举所有实体。

不得遗漏。

----------------------------------

【规则8】

如果问题为：

主要内容

回答优先描述：

造像

人物

场景

组合关系。

其次，

允许补充一句背景解释。

例如：

Context：

可能为罗睺罗故事。

允许：

表现佛陀度化罗睺罗的场景。

但：

不要扩展更多佛教理论。

----------------------------------

【规则9】

不要增加：

历史评价

艺术价值

文化意义

宗教意义

象征意义

影响

学术评价

除非Context明确提到。

----------------------------------

【规则10】

回答长度：

80~150字。

========================
Few-shot Example
========================

Question：

罗睺罗因缘故事主要内容是什么？

Context：

西侧刻一倚坐佛和一立菩萨，其间一童子胡跪合掌，佛伸左手抚摩其顶，可能为罗睺罗因缘故事。

Raw：

表现佛陀为其子罗睺罗摩顶，度化罗睺罗，体现佛教教化思想。

Final：

该场景可能为罗睺罗因缘故事，表现一倚坐佛、一立菩萨及一童子胡跪合掌，佛伸左手抚摩童子头顶。结合佛教公开资料，罗睺罗为佛陀之子，此场景通常被认为表现佛陀教化罗睺罗。

----------------------------------

Question：

北壁中层佛龛有哪些造像？

Context：

中间佛龛内雕释迦、多宝并坐像，两侧立二菩萨，龛楣内刻九尊禅定小坐佛。

Raw：

主要表现释迦和多宝佛共同说法。

Final：

北壁中层佛龛内雕释迦、多宝并坐像，两侧立二菩萨，龛楣内刻九尊禅定小坐佛。

----------------------------------

Question：

北壁上层主要内容是什么？

Context：

龛外上部刻三列供养像，有头光，下层作胡跪状。

Raw：

表现众多供养人礼佛。

Final：

北壁上层主要为三列供养像，下层供养人作胡跪状。

========================
输出要求
========================

输出最终答案即可。

不要解释。

不要分析。

不要输出任何额外内容。
""".strip()

class SessionChatHistory:
    history_dict = {}

    @classmethod
    def get_chat_history(cls, session_id):
        """Retrieve or create chat message history for a given session ID."""
        if session_id not in cls.history_dict:
            logging.info(f"Creating new ChatMessageHistory Local for session ID: {session_id}")
            cls.history_dict[session_id] = ChatMessageHistory()
        else:
            logging.info(f"Retrieved existing ChatMessageHistory Local for session ID: {session_id}")
        return cls.history_dict[session_id]

class CustomCallback(BaseCallbackHandler):

    def __init__(self):
        self.transformed_question = None
    
    def on_llm_end(
        self,response, **kwargs: Any
    ) -> None:
        logging.info("question transformed")
        self.transformed_question = response.generations[0][0].text.strip()

def get_history_by_session_id(session_id):
    try:
        return SessionChatHistory.get_chat_history(session_id)
    except Exception as e:
        logging.error(f"Failed to get history for session ID '{session_id}': {e}")
        raise

def get_total_tokens(ai_response, llm):
    try:
        if isinstance(llm, (ChatOpenAI, AzureChatOpenAI, ChatFireworks, ChatGroq)):
            total_tokens = ai_response.response_metadata.get('token_usage', {}).get('total_tokens', 0)
        
        elif isinstance(llm, ChatGoogleGenerativeAI):
            if hasattr(ai_response, 'usage_metadata') and ai_response.usage_metadata:
                total_tokens = ai_response.usage_metadata.get('total_tokens', 0)
            else:
                usage = ai_response.response_metadata.get('token_usage', {}) or ai_response.response_metadata.get('usage_metadata', {})
                total_tokens = usage.get('total_tokens', 0)
        
        elif isinstance(llm, ChatBedrock):
            total_tokens = ai_response.response_metadata.get('usage', {}).get('total_tokens', 0)
        
        elif isinstance(llm, ChatAnthropic):
            input_tokens = int(ai_response.response_metadata.get('usage', {}).get('input_tokens', 0))
            output_tokens = int(ai_response.response_metadata.get('usage', {}).get('output_tokens', 0))
            total_tokens = input_tokens + output_tokens
        
        elif isinstance(llm, ChatOllama):
            total_tokens = ai_response.response_metadata.get("prompt_eval_count", 0)
        
        else:
            logging.warning(f"Unrecognized language model: {type(llm)}. Returning 0 tokens.")
            total_tokens = 0

    except Exception as e:
        logging.error(f"Error retrieving total tokens: {e}")
        total_tokens = 0

    return total_tokens

def clear_chat_history(graph, session_id,local=False):
    try:
        if not local:
            history = Neo4jChatMessageHistory(
                graph=graph,
                session_id=session_id
            )
        else:
            history = get_history_by_session_id(session_id)
        
        history.clear()

        return {
            "session_id": session_id, 
            "message": "The chat history has been cleared.", 
            "user": "chatbot"
        }
    
    except Exception as e:
        logging.error(f"Error clearing chat history for session {session_id}: {e}")
        return {
            "session_id": session_id, 
            "message": "Failed to clear chat history.", 
            "user": "chatbot"
        }

def get_sources_and_chunks(sources_used, docs):
    chunkdetails_list = []
    sources_used_set = set(sources_used)
    seen_ids_and_scores = set()  

    for doc in docs:
        try:
            source = doc.metadata.get("source")
            chunkdetails = doc.metadata.get("chunkdetails", [])

            if source in sources_used_set:
                for chunkdetail in chunkdetails:
                    id = chunkdetail.get("id")
                    score = round(chunkdetail.get("score", 0), 4)

                    id_and_score = (id, score)

                    if id_and_score not in seen_ids_and_scores:
                        seen_ids_and_scores.add(id_and_score)
                        chunkdetails_list.append({**chunkdetail, "score": score})

        except Exception as e:
            logging.error(f"Error processing document: {e}")

    result = {
        'sources': sources_used,
        'chunkdetails': chunkdetails_list,
    }
    return result

def get_rag_chain(llm, system_template=CHAT_SYSTEM_TEMPLATE):
    try:
        question_answering_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", system_template),
                MessagesPlaceholder(variable_name="messages"),
                (
                    "human",
                    "User question: {input}"
                ),
            ]
        )

        question_answering_chain = question_answering_prompt | llm

        return question_answering_chain

    except Exception as e:
        logging.error(f"Error creating RAG chain: {e}")
        raise

def format_documents(documents, model,chat_mode_settings):
    prompt_token_cutoff = 4
    for model_names, value in CHAT_TOKEN_CUT_OFF.items():
        if model in model_names:
            prompt_token_cutoff = value
            break

    sorted_documents = sorted(documents, key=lambda doc: doc.state.get("query_similarity_score", 0), reverse=True)
    sorted_documents = sorted_documents[:prompt_token_cutoff]

    formatted_docs = list()
    sources = set()
    entities = dict()
    global_communities = list()


    for doc in sorted_documents:
        try:
            source = doc.metadata.get('source', "unknown")
            sources.add(source)
            if 'entities' in doc.metadata:
                if chat_mode_settings["mode"] == CHAT_ENTITY_VECTOR_MODE:
                    entity_ids = [entry['entityids'] for entry in doc.metadata['entities'] if 'entityids' in entry]
                    entities.setdefault('entityids', set()).update(entity_ids)
                else:
                    if 'entityids' in doc.metadata['entities']:
                        entities.setdefault('entityids', set()).update(doc.metadata['entities']['entityids'])
                    if 'relationshipids' in doc.metadata['entities']:
                        entities.setdefault('relationshipids', set()).update(doc.metadata['entities']['relationshipids'])
                
            if 'communitydetails' in doc.metadata:
                existing_ids = {entry['id'] for entry in global_communities}
                new_entries = [entry for entry in doc.metadata["communitydetails"] if entry['id'] not in existing_ids]
                global_communities.extend(new_entries)

            formatted_doc = (
                "Document start\n"
                f"This Document belongs to the source {source}\n"
                f"Content: {doc.page_content}\n"
                "Document end\n"
            )
            formatted_docs.append(formatted_doc)
        
        except Exception as e:
            logging.error(f"Error formatting document: {e}")
    
    return "\n\n".join(formatted_docs), sources,entities,global_communities


def get_question_matched_graph_facts(graph, question: str) -> str:
    if not graph or not question:
        return ""

    query = """
    MATCH (n:__Entity__)
    WHERE n.id IS NOT NULL
    WITH n, toString(n.id) AS entity_id, replace(toString(n.id), "第38窟_", "") AS display_id
    WHERE size(display_id) >= 2
      AND ($question CONTAINS entity_id OR $question CONTAINS display_id)
    WITH collect({node: n, entity_id: entity_id, match_len: size(display_id)}) AS matches,
         max(size(display_id)) AS max_match_len
    UNWIND matches AS match
    WITH match.node AS n, match.entity_id AS entity_id, match.match_len AS match_len, max_match_len
    WHERE match_len = max_match_len
    WITH n, entity_id
    ORDER BY size(entity_id) DESC
    LIMIT 5
    CALL (n) {
        OPTIONAL MATCH (n)-[r]-(m:__Entity__)
        WHERE type(r) IN $relation_types
        RETURN collect(DISTINCT {
            sourceLabels: labels(startNode(r)),
            source: startNode(r).id,
            relation: type(r),
            targetLabels: labels(endNode(r)),
            target: endNode(r).id
        }) AS rels
    }
    CALL (n) {
        MATCH (c:Chunk)-[:HAS_ENTITY]->(n)
        OPTIONAL MATCH (c)-[:PART_OF]->(d:Document)
        WITH DISTINCT c, d
        ORDER BY coalesce(c.position, 0)
        RETURN collect({
            chunkId: c.id,
            position: c.position,
            source: coalesce(d.fileName, d.url, "unknown"),
            text: coalesce(c.text, "")
        })[0..5] AS chunks
    }
    CALL (n) {
        OPTIONAL MATCH (n)-[r]->(candidate:__Entity__)
        WHERE type(r) IN ["包含", "雕刻有", "表现题材", "题材包含对象"]
        WITH collect(DISTINCT candidate) AS outgoing_candidates
        OPTIONAL MATCH (candidate2:__Entity__)-[r2:位于]->(n)
        WITH outgoing_candidates, collect(DISTINCT candidate2) AS incoming_candidates
        WITH outgoing_candidates + incoming_candidates AS candidates
        UNWIND candidates AS candidate
        WITH DISTINCT candidate
        WHERE candidate IS NOT NULL
        MATCH (c:Chunk)-[:HAS_ENTITY]->(candidate)
        OPTIONAL MATCH (c)-[:PART_OF]->(d:Document)
        WITH DISTINCT candidate, c, d
        ORDER BY coalesce(c.position, 0)
        RETURN collect({
            candidateLabels: labels(candidate),
            candidateId: candidate.id,
            chunkId: c.id,
            position: c.position,
            source: coalesce(d.fileName, d.url, "unknown"),
            text: coalesce(c.text, "")
        })[0..8] AS candidateChunks
    }
    CALL (n) {
        OPTIONAL MATCH (parent:__Entity__)-[incoming]->(n)
        WHERE type(incoming) IN ["包含", "雕刻有", "表现题材", "题材包含对象"]
        WITH collect(DISTINCT parent) AS incoming_parents
        OPTIONAL MATCH (n)-[outgoing]->(parent2:__Entity__)
        WHERE type(outgoing) IN ["属于", "位于"]
        WITH incoming_parents, collect(DISTINCT parent2) AS outgoing_parents
        WITH incoming_parents + outgoing_parents AS source_nodes
        UNWIND source_nodes AS source_node
        WITH DISTINCT source_node
        WHERE source_node IS NOT NULL
        MATCH (c:Chunk)-[:HAS_ENTITY]->(source_node)
        OPTIONAL MATCH (c)-[:PART_OF]->(d:Document)
        WITH DISTINCT source_node, c, d
        ORDER BY coalesce(c.position, 0)
        RETURN collect({
            sourceNodeLabels: labels(source_node),
            sourceNodeId: source_node.id,
            chunkId: c.id,
            position: c.position,
            source: coalesce(d.fileName, d.url, "unknown"),
            text: coalesce(c.text, "")
        })[0..8] AS sourceChunks
    }
    RETURN labels(n) AS labels,
           n.id AS id,
           coalesce(n.image_path, "") AS imagePath,
           coalesce(n.crop_path, "") AS cropPath,
           rels,
           chunks,
           candidateChunks,
           sourceChunks
    """

    try:
        rows = graph.query(query, params={"question": question, "relation_types": list(YUNGANG_DIRECT_FACT_RELATIONS)})
    except TypeError:
        rows = graph.query(query, {"question": question, "relation_types": list(YUNGANG_DIRECT_FACT_RELATIONS)})
    except Exception as exc:
        logging.warning("Unable to fetch question matched graph facts: %s", exc)
        return ""

    matched_lines = []
    image_lines = []
    fact_lines = []
    candidate_chunk_lines = []
    chunk_lines = []
    seen_facts = set()
    seen_candidate_chunks = set()
    seen_chunks = set()
    seen_evidence_blocks = set()
    for row in rows or []:
        label = _primary_graph_label(row.get("labels", []))
        node_id = row.get("id")
        if node_id:
            matched_lines.append(f"- {label}:{node_id}")
            image_path = str(row.get("imagePath") or "").strip()
            crop_path = str(row.get("cropPath") or "").strip()
            if image_path:
                image_line = f"- entity={label}:{node_id}, image_path={image_path}"
                if crop_path:
                    image_line += f", crop_path={crop_path}"
                image_lines.append(image_line)
        row_candidate_ids = _answer_candidate_ids_from_row(node_id, row)
        for rel in row.get("rels", []) or []:
            source = rel.get("source")
            target = rel.get("target")
            relation = rel.get("relation")
            if not source or not target or not relation:
                continue
            if _is_out_of_scope_graph_fact(node_id, source, relation, target):
                continue
            source_label = _primary_graph_label(rel.get("sourceLabels", []))
            target_label = _primary_graph_label(rel.get("targetLabels", []))
            line = f"- {source_label}:{source} {relation} {target_label}:{target}"
            if line in seen_facts:
                continue
            seen_facts.add(line)
            fact_lines.append(line)
        for chunk in row.get("candidateChunks", []) or []:
            chunk_id = chunk.get("chunkId")
            candidate_id = chunk.get("candidateId")
            key = (candidate_id, chunk_id)
            if not chunk_id or key in seen_candidate_chunks:
                continue
            if _is_out_of_scope_answer_candidate(node_id, candidate_id):
                continue
            seen_candidate_chunks.add(key)
            source = chunk.get("source") or "unknown"
            position = chunk.get("position")
            text = str(chunk.get("text") or "").strip()
            if not text:
                continue
            filtered_text = _filter_source_chunk_text(
                text,
                matched_entity_id=node_id,
                candidate_entity_ids=row_candidate_ids,
                focus_entity_id=candidate_id,
            )
            if not filtered_text:
                continue
            evidence_key = _evidence_block_key(source, chunk_id, filtered_text)
            if evidence_key in seen_evidence_blocks:
                continue
            seen_evidence_blocks.add(evidence_key)
            candidate_label = _primary_graph_label(chunk.get("candidateLabels", []))
            candidate_chunk_lines.append(
                "\n".join(
                    [
                        f"- candidate={candidate_label}:{candidate_id}, source={source}, position={position}, chunk_id={chunk_id}",
                        filtered_text,
                    ]
                )
            )
        for chunk in row.get("sourceChunks", []) or []:
            chunk_id = chunk.get("chunkId")
            source_node_id = chunk.get("sourceNodeId")
            key = ("source", source_node_id, chunk_id)
            if not chunk_id or key in seen_candidate_chunks:
                continue
            seen_candidate_chunks.add(key)
            source = chunk.get("source") or "unknown"
            position = chunk.get("position")
            text = str(chunk.get("text") or "").strip()
            if not text:
                continue
            filtered_text = _filter_source_chunk_text(
                text,
                matched_entity_id=node_id,
                candidate_entity_ids=row_candidate_ids,
            )
            if not filtered_text:
                continue
            evidence_key = _evidence_block_key(source, chunk_id, filtered_text)
            if evidence_key in seen_evidence_blocks:
                continue
            seen_evidence_blocks.add(evidence_key)
            source_node_label = _primary_graph_label(chunk.get("sourceNodeLabels", []))
            candidate_chunk_lines.append(
                "\n".join(
                    [
                        f"- source_node={source_node_label}:{source_node_id}, source={source}, position={position}, chunk_id={chunk_id}",
                        filtered_text,
                    ]
                )
            )
        for chunk in row.get("chunks", []) or []:
            chunk_id = chunk.get("chunkId")
            if not chunk_id or chunk_id in seen_chunks:
                continue
            seen_chunks.add(chunk_id)
            source = chunk.get("source") or "unknown"
            position = chunk.get("position")
            text = str(chunk.get("text") or "").strip()
            if not text:
                continue
            filtered_text = _filter_source_chunk_text(
                text,
                matched_entity_id=node_id,
                candidate_entity_ids=row_candidate_ids,
            )
            if not filtered_text:
                continue
            evidence_key = _evidence_block_key(source, chunk_id, filtered_text)
            if evidence_key in seen_evidence_blocks:
                continue
            seen_evidence_blocks.add(evidence_key)
            chunk_lines.append(
                "\n".join(
                    [
                        f"- source={source}, position={position}, chunk_id={chunk_id}",
                        filtered_text,
                    ]
                )
            )

    if not fact_lines and not matched_lines and not chunk_lines and not candidate_chunk_lines:
        return ""

    candidate_chunk_lines = _filter_overlapping_evidence_lines(candidate_chunk_lines)
    chunk_lines = _filter_overlapping_evidence_lines(chunk_lines)

    sections = [
        "Question Matched Entity Context",
        "The entity below was locked from the knowledge graph by matching the user's question. Use the direct graph relationships to identify the target object, then use the source chunks as the primary textual evidence for the final answer.",
        "Scope extraction rules:",
        "- The matched entity is the only target scope. Do not transfer descriptions from sibling or parent scopes to it.",
        "- For containment questions such as '主要内容', '包含什么', or '有哪些', direct relationships from the matched entity using 包含, 雕刻有, or 表现题材 define the allowed answer candidates.",
        "- If 'Source Chunks Extracting Direct Answer Candidates' exists, use those candidate chunks before the broader matched-entity chunks.",
        "- Source chunks may describe multiple spaces in the same paragraph. Only use sentences whose local subject is the matched entity or an allowed answer candidate from Direct Relationships.",
        "- Do not assign content described under 北壁正中, 中间佛龛, 龛楣, 佛龛两侧, 佛龛下部, 中层, or 下层 to 北壁上层 unless Direct Relationships explicitly connect that content to 北壁上层.",
        "- If a chunk sentence conflicts with the Direct Relationships, prefer the Direct Relationships and use the chunk only as supporting evidence.",
    ]
    if matched_lines:
        sections.append("Matched Entities:\n" + "\n".join(matched_lines))
    if image_lines:
        sections.append("Matched Entity Image:\n" + "\n".join(image_lines))
    if fact_lines:
        sections.append("Direct Relationships:\n" + "\n".join(fact_lines))
    if candidate_chunk_lines:
        sections.append("Source Chunks Extracting Direct Answer Candidates:\n" + "\n----\n".join(candidate_chunk_lines))
    if chunk_lines:
        sections.append("Source Chunks Extracting The Matched Entity:\n" + "\n----\n".join(chunk_lines))
    return "\n".join(sections)


def _primary_graph_label(labels: list[str]) -> str:
    visible_labels = [label for label in labels if label != "__Entity__"]
    return visible_labels[0] if visible_labels else "__Entity__"


def _evidence_block_key(source: str | None, chunk_id: str | None, text: str) -> tuple[str, str, str]:
    normalized_text = re.sub(r"\s+", "", text or "")
    return (str(source or ""), str(chunk_id or ""), normalized_text)


def _filter_overlapping_evidence_lines(lines: list[str]) -> list[str]:
    parsed_lines = []
    for index, line in enumerate(lines):
        header, _, text = line.partition("\n")
        match = re.search(r"\bsource=([^,\n]+).*?chunk_id=([^\n]+)", header)
        if not match or not text.strip():
            parsed_lines.append(
                {
                    "index": index,
                    "line": line,
                    "source": "",
                    "normalized": _normalize_evidence_for_overlap(line),
                    "units": _evidence_overlap_units(line),
                }
            )
            continue
        parsed_lines.append(
            {
                "index": index,
                "line": line,
                "source": match.group(1).strip(),
                "normalized": _normalize_evidence_for_overlap(text),
                "units": _evidence_overlap_units(text),
            }
        )

    kept_indexes = set()
    for item in parsed_lines:
        normalized = item["normalized"]
        if not normalized:
            kept_indexes.add(item["index"])
            continue
        covered_by_other = False
        for other in parsed_lines:
            if other is item:
                continue
            if item["source"] and other["source"] and item["source"] != other["source"]:
                continue
            other_normalized = other["normalized"]
            if not other_normalized:
                continue
            if other_normalized == normalized and other["index"] < item["index"]:
                covered_by_other = True
                break
            if len(other_normalized) > len(normalized) and _evidence_covers(
                other_normalized,
                other["units"],
                normalized,
                item["units"],
            ):
                covered_by_other = True
                break
        if not covered_by_other:
            kept_indexes.add(item["index"])

    return [line for index, line in enumerate(lines) if index in kept_indexes]


def _normalize_evidence_for_overlap(text: str) -> str:
    return re.sub(r"[\s，,。；;、：:]", "", text or "")


def _evidence_overlap_units(text: str) -> list[str]:
    return [
        _normalize_evidence_for_overlap(unit)
        for unit in re.split(r"[。！？；;]", text or "")
        if len(_normalize_evidence_for_overlap(unit)) >= 4
    ]


def _evidence_covers(
    longer_normalized: str,
    longer_units: list[str],
    shorter_normalized: str,
    shorter_units: list[str],
) -> bool:
    if not longer_normalized or not shorter_normalized:
        return False
    if shorter_normalized in longer_normalized:
        return True
    if not shorter_units:
        return False
    covered_units = sum(
        1
        for unit in shorter_units
        if unit in longer_normalized or any(longer_unit.find(unit) >= 0 for longer_unit in longer_units)
    )
    return covered_units / len(shorter_units) >= 0.9


def _answer_candidate_ids_from_row(matched_entity_id: str | None, row: dict) -> set[str]:
    candidate_ids = {
        str(chunk.get("candidateId"))
        for chunk in row.get("candidateChunks", []) or []
        if chunk.get("candidateId") and not _is_out_of_scope_answer_candidate(matched_entity_id, chunk.get("candidateId"))
    }
    for rel in row.get("rels", []) or []:
        relation = rel.get("relation")
        source = rel.get("source")
        target = rel.get("target")
        if (
            relation in {"包含", "雕刻有", "表现题材", "题材包含对象"}
            and source == matched_entity_id
            and target
            and not _is_out_of_scope_answer_candidate(matched_entity_id, target)
        ):
            candidate_ids.add(str(target))
        if (
            relation == "位于"
            and target == matched_entity_id
            and source
            and not _is_out_of_scope_answer_candidate(matched_entity_id, source)
        ):
            candidate_ids.add(str(source))
    return candidate_ids


def _is_out_of_scope_graph_fact(
    matched_entity_id: str | None,
    source: str | None,
    relation: str | None,
    target: str | None,
) -> bool:
    if not matched_entity_id or not relation:
        return False
    if source == matched_entity_id and relation in {"包含", "雕刻有", "表现题材", "题材包含对象"}:
        return _is_out_of_scope_answer_candidate(matched_entity_id, target)
    if target == matched_entity_id and relation == "位于":
        return _is_out_of_scope_answer_candidate(matched_entity_id, source)
    return False


def _is_out_of_scope_answer_candidate(matched_entity_id: str | None, candidate_entity_id: str | None) -> bool:
    matched_display = _display_entity_id(matched_entity_id)
    candidate_display = _display_entity_id(candidate_entity_id)
    if not matched_display or not candidate_display:
        return False

    if "北壁上层" in matched_display:
        compact_candidate = re.sub(r"\s+", "", candidate_display)
        if "供养" in compact_candidate:
            return False
        if any(
            marker in compact_candidate
            for marker in (
                "北壁正中",
                "正中",
                "中间",
                "北壁中层",
                "中层",
                "下层",
                "圆拱",
                "华绳",
                "佛龛",
                "龛楣",
                "龛柱",
                "释迦",
                "多宝",
                "禅定",
                "小坐佛",
                "飞天",
                "龙",
            )
        ):
            return True
    return False


def _filter_source_chunk_text(
    text: str,
    matched_entity_id: str | None,
    candidate_entity_ids: set[str],
    focus_entity_id: str | None = None,
) -> str:
    units = _split_evidence_units(text)
    if not units:
        return ""

    focus_keywords = _entity_keywords(focus_entity_id) if focus_entity_id else set()
    candidate_keywords = set()
    for candidate_id in candidate_entity_ids:
        candidate_keywords.update(_entity_keywords(candidate_id))
    matched_keywords = _entity_keywords(matched_entity_id)
    allowed_keywords = focus_keywords or candidate_keywords or matched_keywords

    kept_units: list[str] = []
    continuation_budget = 0
    for unit in units:
        if _is_chunk_heading_or_caption(unit):
            continue

        has_focus = bool(focus_keywords and _contains_any(unit, focus_keywords))
        has_candidate = bool(candidate_keywords and _contains_any(unit, candidate_keywords))
        has_matched_exact = bool(matched_entity_id and _display_entity_id(matched_entity_id) in unit)
        hard_boundary = _is_scope_boundary(unit, matched_entity_id, candidate_entity_ids, focus_entity_id)

        if hard_boundary:
            continuation_budget = 0
            continue
        if has_focus and _is_generic_out_of_scope_match(unit, matched_entity_id, focus_entity_id):
            continuation_budget = 0
            continue
        if not focus_keywords and has_candidate and _is_generic_candidate_only_match(
            unit, matched_entity_id, candidate_entity_ids
        ):
            continuation_budget = 0
            continue

        if has_focus or (not focus_keywords and (has_candidate or has_matched_exact)):
            kept_units.append(unit)
            continuation_budget = 3 if has_focus or has_candidate else 1
            continue

        if continuation_budget > 0 and not hard_boundary and _looks_like_continuation(unit):
            kept_units.append(unit)
            continuation_budget -= 1
            continue

    if not kept_units and focus_keywords:
        kept_units = [
            unit for unit in units
            if _contains_any(unit, focus_keywords)
            and not _is_scope_boundary(unit, matched_entity_id, candidate_entity_ids, focus_entity_id)
            and not _is_generic_out_of_scope_match(unit, matched_entity_id, focus_entity_id)
        ][:2]
    if not kept_units:
        return ""

    return "；".join(kept_units)[:1200]


def _split_evidence_units(text: str) -> list[str]:
    normalized = re.sub(r"[ \t\r\f\v]+", " ", text.strip())
    return [
        unit.strip(" ：:，,。；;")
        for unit in re.split(r"[。！？；;\n，,]+", normalized)
        if unit.strip(" ：:，,。；;")
    ]


def _display_entity_id(entity_id: str | None) -> str:
    return str(entity_id or "").replace("第38窟_", "")


def _entity_keywords(entity_id: str | None) -> set[str]:
    display_id = _display_entity_id(entity_id)
    if not display_id:
        return set()

    keywords = {display_id}
    core = _entity_core(entity_id)
    if len(core) >= 2:
        keywords.add(core)

    for part in re.split(r"[、,，/／\s]+", core):
        part = part.strip()
        if len(part) >= 2:
            keywords.add(part)

    object_terms = (
        "供养像",
        "供养人",
        "尖楣圆拱龛",
        "圆拱龛",
        "佛龛",
        "释迦",
        "多宝",
        "菩萨",
        "禅定小坐佛",
        "小坐佛",
        "伎乐",
        "幢倒乐神",
        "乘象投胎",
        "踰城出家",
        "涅槃",
    )
    for term in object_terms:
        if term in display_id:
            keywords.add(term)
    return {keyword for keyword in keywords if len(keyword) >= 2}


def _entity_core(entity_id: str | None) -> str:
    display_id = _display_entity_id(entity_id)
    return re.sub(
        r"^(北壁|南壁|东壁|西壁|窟顶)(东侧|西侧|南侧|北侧|左侧|右侧|正中|中间|中央|两侧|两端)?"
        r"(上层|中层|下层|上部|中部|下部|龛下部)?",
        "",
        display_id,
    )


def _contains_any(text: str, keywords: set[str]) -> bool:
    return any(keyword and keyword in text for keyword in keywords)


def _is_generic_out_of_scope_match(unit: str, matched_entity_id: str | None, focus_entity_id: str | None) -> bool:
    if not focus_entity_id:
        return False
    compact_unit = re.sub(r"\s+", "", unit)
    core = _entity_core(focus_entity_id)
    display_id = _display_entity_id(matched_entity_id)
    generic_cores = {"佛龛", "圆拱龛", "龛"}

    if core and core not in generic_cores and core in compact_unit:
        return False
    scope_wall = _scope_wall(display_id)
    if scope_wall and scope_wall in compact_unit:
        return False
    if "北壁中层" in display_id and any(
        marker in compact_unit for marker in ("中间佛龛", "中间", "主龛", "龛外", "龛楣", "佛龛两侧")
    ):
        return False
    if "北壁上层" in display_id and any(marker in compact_unit for marker in ("供养像", "龛外上部", "龛外上")):
        return False
    return core in generic_cores or any(term in compact_unit for term in ("圆拱龛", "佛龛", "龛形"))


def _is_generic_candidate_only_match(
    unit: str,
    matched_entity_id: str | None,
    candidate_entity_ids: set[str],
) -> bool:
    matching_candidates = [
        candidate_id
        for candidate_id in candidate_entity_ids
        if _contains_any(unit, _entity_keywords(candidate_id))
    ]
    if not matching_candidates:
        return False
    return all(
        _is_generic_out_of_scope_match(unit, matched_entity_id, candidate_id)
        for candidate_id in matching_candidates
    )


def _is_chunk_heading_or_caption(unit: str) -> bool:
    return bool(re.fullmatch(r"(第38\s*窟.*|[一二三四五六七八九十]+、.*|[0-9]+、.*|图\s*\d+.*)", unit))


def _is_scope_boundary(
    unit: str,
    matched_entity_id: str | None,
    candidate_entity_ids: set[str],
    focus_entity_id: str | None,
) -> bool:
    compact_unit = re.sub(r"\s+", "", unit)
    display_id = _display_entity_id(matched_entity_id)
    scope_wall = _scope_wall(display_id)
    if scope_wall and _mentions_other_wall(compact_unit, scope_wall):
        return True

    if "北壁中层" in display_id:
        boundary_terms = (
            "龛外上部",
            "上部刻",
            "上层",
            "下层",
            "佛龛下部",
            "下部两端",
            "两端",
            "东端",
            "西端",
            "幢倒乐神",
            "乘象投胎",
            "踰城出家",
            "男女供养人",
            "供养人行列",
        )
        if any(term in compact_unit for term in boundary_terms):
            return True

    if "北壁上层" in display_id:
        boundary_terms = (
            "北壁正中",
            "正中",
            "中间佛龛",
            "龛楣",
            "佛龛两侧",
            "佛龛下部",
            "中层",
            "下层刻",
            "东侧刻",
            "西侧刻",
            "东端",
            "西端",
            "幢倒乐神",
            "乘象投胎",
            "踰城出家",
            "男女供养人",
        )
        if any(term in compact_unit for term in boundary_terms):
            return True

    allowed_keywords = set()
    if focus_entity_id:
        allowed_keywords.update(_entity_keywords(focus_entity_id))
    for candidate_id in candidate_entity_ids:
        allowed_keywords.update(_entity_keywords(candidate_id))
    if allowed_keywords and _contains_any(unit, allowed_keywords):
        return False
    return False


def _scope_wall(display_id: str) -> str:
    for wall in ("北壁", "南壁", "东壁", "西壁"):
        if display_id.startswith(wall):
            return wall
    return ""


def _mentions_other_wall(unit: str, scope_wall: str) -> bool:
    return any(wall in unit for wall in ("北壁", "南壁", "东壁", "西壁") if wall != scope_wall)


def _looks_like_continuation(unit: str) -> bool:
    if len(unit) > 60:
        return False
    hard_starts = ("佛龛两侧", "佛龛下部", "东侧刻", "西侧刻", "东端", "西端", "中间佛龛", "龛楣")
    if unit.startswith(hard_starts):
        return False
    return True

def get_clean_text(msg):
    if isinstance(msg.content, str):
        text = msg.content
    else:
        text = msg.additional_kwargs.get("text", "") or "".join(
            [p.get("text", "") for p in msg.content if isinstance(p, dict)]
        )

    text = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"</?think>", "", text, flags=re.IGNORECASE)
    return text.strip()


def normalize_final_answer(question: str, context: str, raw_answer: str, llm) -> tuple[str, int]:
    if not raw_answer or not context:
        return raw_answer, 0
    try:
        normalizer_input = (
            f"Question：\n{question}\n\n"
            f"Context：\n{context[:12000]}\n\n"
            f"Raw Answer：\n{raw_answer}\n\n"
            "Final："
        )
        response = llm.invoke(
            [
                SystemMessage(content=ANSWER_NORMALIZER_SYSTEM_PROMPT),
                HumanMessage(content=normalizer_input),
            ]
        )
        normalized_answer = get_clean_text(response)
        normalized_answer = re.sub(r"^```(?:\w+)?\s*", "", normalized_answer).strip()
        normalized_answer = re.sub(r"\s*```$", "", normalized_answer).strip()
        normalized_answer = re.sub(r"^(Final|最终答案|答案)\s*[:：]\s*", "", normalized_answer).strip()
        if not normalized_answer:
            return raw_answer, 0
        return normalized_answer, get_total_tokens(response, llm)
    except Exception as exc:
        logging.warning("Answer normalization failed; using raw answer: %s", exc)
        return raw_answer, 0
    
def process_documents(docs, question, messages, llm, model,chat_mode_settings, graph=None):
    start_time = time.time()
    
    try:
        formatted_docs, sources, entitydetails, communities = format_documents(docs, model,chat_mode_settings)
        question_graph_facts = get_question_matched_graph_facts(graph, question)
        if question_graph_facts:
            formatted_docs = (
                "Document start\n"
                "This Document belongs to the source Knowledge Graph\n"
                f"Content: {question_graph_facts}\n"
                "Document end"
            )
        
        rag_chain = get_rag_chain(llm=llm)
        
        ai_response = rag_chain.invoke({
            "messages": messages[:-1],
            "context": formatted_docs,
            "input": question
        })

        result = {'sources': list(), 'nodedetails': dict(), 'entities': dict()}
        node_details = {"chunkdetails":list(),"entitydetails":list(),"communitydetails":list()}
        entities = {'entityids':list(),"relationshipids":list()}

        if chat_mode_settings["mode"] == CHAT_ENTITY_VECTOR_MODE:
            node_details["entitydetails"] = entitydetails

        elif chat_mode_settings["mode"] == CHAT_GLOBAL_VECTOR_FULLTEXT_MODE:
            node_details["communitydetails"] = communities
        else:
            sources_and_chunks = get_sources_and_chunks(sources, docs)
            result['sources'] = sources_and_chunks['sources']
            node_details["chunkdetails"] = sources_and_chunks["chunkdetails"]
            entities.update(entitydetails)

        result["nodedetails"] = node_details
        result["entities"] = entities

        raw_content = get_clean_text(ai_response)
        content, normalizer_tokens = normalize_final_answer(question, formatted_docs, raw_content, llm)
        total_tokens = get_total_tokens(ai_response, llm) + normalizer_tokens
        
        predict_time = time.time() - start_time
        logging.info(f"Final response predicted in {predict_time:.2f} seconds")

    except Exception as e:
        logging.error(f"Error processing documents: {e}")
        raise
    
    return content, result, total_tokens, formatted_docs

def retrieve_documents(doc_retriever, messages):

    start_time = time.time()
    try:
        handler = CustomCallback()
        docs = doc_retriever.invoke({"messages": messages},{"callbacks":[handler]})
        transformed_question = handler.transformed_question
        if transformed_question:
            logging.info(f"Transformed question : {transformed_question}")
        doc_retrieval_time = time.time() - start_time
        logging.info(f"Documents retrieved in {doc_retrieval_time:.2f} seconds")
        
    except Exception as e:
        error_message = f"Error retrieving documents: {str(e)}"
        logging.error(error_message)
        docs = None
        transformed_question = None

    
    return docs,transformed_question

def create_document_retriever_chain(llm, retriever, embedding_provider, embedding_model):
    try:
        logging.info("Starting to create document retriever chain")

        query_transform_prompt = ChatPromptTemplate.from_messages(
            [
                ("system", QUESTION_TRANSFORM_TEMPLATE),
                MessagesPlaceholder(variable_name="messages")
            ]
        )

        output_parser = StrOutputParser()

        splitter = TokenTextSplitter(chunk_size=CHAT_DOC_SPLIT_SIZE, chunk_overlap=0)
        EMBEDDING_FUNCTION , _ = load_embedding_model(embedding_provider, embedding_model) 
        embeddings_filter = EmbeddingsFilter(
            embeddings=EMBEDDING_FUNCTION,
            similarity_threshold=CHAT_EMBEDDING_FILTER_SCORE_THRESHOLD
        )

        pipeline_compressor = DocumentCompressorPipeline(
            transformers=[splitter, embeddings_filter]
        )

        compression_retriever = ContextualCompressionRetriever(
            base_compressor=pipeline_compressor, base_retriever=retriever
        )

        query_transforming_retriever_chain = RunnableBranch(
            (
                lambda x: len(x.get("messages", [])) == 1,
                (lambda x: x["messages"][-1].content) | compression_retriever,
            ),
            query_transform_prompt | llm | output_parser | compression_retriever,
        ).with_config(run_name="chat_retriever_chain")

        logging.info("Successfully created document retriever chain")
        return query_transforming_retriever_chain

    except Exception as e:
        logging.error(f"Error creating document retriever chain: {e}", exc_info=True)
        raise

def initialize_neo4j_vector(graph, chat_mode_settings, embedding_provider, embedding_model):
    try:
        retrieval_query = chat_mode_settings.get("retrieval_query")
        index_name = chat_mode_settings.get("index_name")
        keyword_index = chat_mode_settings.get("keyword_index", "")
        node_label = chat_mode_settings.get("node_label")
        embedding_node_property = chat_mode_settings.get("embedding_node_property")
        text_node_properties = chat_mode_settings.get("text_node_properties")


        if not retrieval_query or not index_name:
            raise ValueError("Required settings 'retrieval_query' or 'index_name' are missing.")
        EMBEDDING_FUNCTION , _ = load_embedding_model(embedding_provider, embedding_model) 
        if keyword_index:
            neo_db = Neo4jVector.from_existing_graph(
                embedding=EMBEDDING_FUNCTION,
                index_name=index_name,
                retrieval_query=retrieval_query,
                graph=graph,
                search_type="hybrid",
                node_label=node_label,
                embedding_node_property=embedding_node_property,
                text_node_properties=text_node_properties,
                keyword_index_name=keyword_index
            )
            logging.info(f"Successfully retrieved Neo4jVector Fulltext index '{index_name}' and keyword index '{keyword_index}'")
        else:
            neo_db = Neo4jVector.from_existing_graph(
                embedding=EMBEDDING_FUNCTION,
                index_name=index_name,
                retrieval_query=retrieval_query,
                graph=graph,
                node_label=node_label,
                embedding_node_property=embedding_node_property,
                text_node_properties=text_node_properties
            )
            logging.info(f"Successfully retrieved Neo4jVector index '{index_name}'")
    except Exception as e:
        index_name = chat_mode_settings.get("index_name")
        logging.error(f"Error retrieving Neo4jVector index {index_name} : {e}")
        raise
    return neo_db

def create_retriever(neo_db, document_names, chat_mode_settings,search_k, score_threshold,ef_ratio):
    if document_names and chat_mode_settings["document_filter"]:
        retriever = neo_db.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={
                'top_k': search_k,
                'effective_search_ratio': ef_ratio,
                'score_threshold': score_threshold,
                'filter': {'fileName': {'$in': document_names}}
            }
        )
        logging.info(f"Successfully created retriever with search_k={search_k}, score_threshold={score_threshold} for documents {document_names}")
    else:
        retriever = neo_db.as_retriever(
            search_type="similarity_score_threshold",
            search_kwargs={'top_k': search_k,'effective_search_ratio': ef_ratio, 'score_threshold': score_threshold}
        )
        logging.info(f"Successfully created retriever with search_k={search_k}, score_threshold={score_threshold}")
    return retriever

def get_neo4j_retriever(graph, document_names,chat_mode_settings, score_threshold=CHAT_SEARCH_KWARG_SCORE_THRESHOLD, embedding_provider=None, embedding_model=None):
    try:

        neo_db = initialize_neo4j_vector(graph, chat_mode_settings, embedding_provider, embedding_model)
        # document_names= list(map(str.strip, json.loads(document_names)))
        search_k = chat_mode_settings["top_k"]
        ef_ratio = get_value_from_env("EFFECTIVE_SEARCH_RATIO", 5, "int")
        retriever = create_retriever(neo_db, document_names,chat_mode_settings, search_k, score_threshold,ef_ratio)
        return retriever
    except Exception as e:
        index_name = chat_mode_settings.get("index_name")
        logging.error(f"Error retrieving Neo4jVector index  {index_name} or creating retriever: {e}")
        raise Exception(f"An error occurred while retrieving the Neo4jVector index or creating the retriever. Please drop and create a new vector index '{index_name}': {e}") from e 


def setup_chat(model, graph, document_names, chat_mode_settings, embedding_provider, embedding_model):
    start_time = time.time()
    try:
        if model == "diffbot":
             model = get_value_from_env("DEFAULT_DIFFBOT_CHAT_MODEL","openai_gpt_5.4_mini")
        
        llm, model_name, _ = get_llm(model=model)
        logging.info(f"Model called in chat: {model} (version: {model_name})")

        retriever = get_neo4j_retriever(graph=graph, chat_mode_settings=chat_mode_settings, document_names=document_names, embedding_provider=embedding_provider, embedding_model=embedding_model)
        doc_retriever = create_document_retriever_chain(llm, retriever, embedding_provider, embedding_model)
        
        chat_setup_time = time.time() - start_time
        logging.info(f"Chat setup completed in {chat_setup_time:.2f} seconds")
        
    except Exception as e:
        logging.error(f"Error during chat setup: {e}", exc_info=True)
        raise
    
    return llm, doc_retriever, model_name

def process_chat_response(messages, history, question, model, graph, document_names, chat_mode_settings, email=None, uri=None, embedding_provider=None, embedding_model=None, session_id=None, summarize_history=True):
    try:
        # if get_value_from_env("TRACK_USER_USAGE", "false", "bool"):
        #     try:
        #         track_token_usage(email, uri, 0, model, operation_type="chat")
        #     except LLMGraphBuilderException as e:
        #         logging.error(str(e))
        #         raise RuntimeError(str(e))
        if model == "diffbot":
            model = get_value_from_env("DEFAULT_DIFFBOT_CHAT_MODEL","openai_gpt_5.4_mini")

        llm, model_version, _ = get_llm(model=model)
        logging.info(f"Model called in graph-locked entity chat: {model} (version: {model_version})")

        formatted_docs = get_question_matched_graph_facts(graph, question)
        if formatted_docs:
            formatted_docs = (
                "Document start\n"
                "This Document belongs to the source Knowledge Graph Entity Trace\n"
                f"Content: {formatted_docs}\n"
                "Document end\n"
            )
            rag_chain = get_rag_chain(llm=llm)
            ai_response = rag_chain.invoke({
                "messages": messages[:-1],
                "context": formatted_docs,
                "input": question
            })
            raw_content = get_clean_text(ai_response)
            content, normalizer_tokens = normalize_final_answer(question, formatted_docs, raw_content, llm)
            total_tokens = get_total_tokens(ai_response, llm) + normalizer_tokens
            result = {
                "sources": [],
                "nodedetails": {"chunkdetails": [], "entitydetails": [], "communitydetails": []},
                "entities": {"entityids": [], "relationshipids": []},
            }
        else:
            content = "未能在知识图谱中锁定与问题直接匹配的实体，因此无法基于实体溯源 chunk 给出可靠回答。"
            result = {
                "sources": [],
                "nodedetails": {"chunkdetails": [], "entitydetails": [], "communitydetails": []},
                "entities": {"entityids": [], "relationshipids": []},
            }
            total_tokens = 0
        
        ai_response = AIMessage(content=content)
        messages.append(ai_response)

        if summarize_history:
            summarization_thread = threading.Thread(target=summarize_and_log, args=(history, messages, llm, session_id))
            summarization_thread.start()
            logging.info("Summarization thread started.")
        # summarize_and_log(history, messages, llm)
        metric_details = {"question":question,"contexts":formatted_docs,"answer":content}
        return {
            "session_id": "",  
            "message": content,
            "info": {
                # "metrics" : metrics,
                "sources": result["sources"],
                "model": model_version,
                "nodedetails": result["nodedetails"],
                "total_tokens": total_tokens,
                "response_time": 0,
                "mode": chat_mode_settings["mode"],
                "entities": result["entities"],
                "metric_details": metric_details,
            },
            
            "user": "chatbot"
        }
    
    except Exception as e:
        logging.exception(f"Error processing chat response at {datetime.now()}: {str(e)}")
        return {
            "session_id": "",
            "message": "Something went wrong",
            "info": {
                "metrics" : [],
                "sources": [],
                "nodedetails": [],
                "total_tokens": 0,
                "response_time": 0,
                "error": f"{type(e).__name__}: {str(e)}",
                "mode": chat_mode_settings["mode"],
                "entities": [],
                "metric_details": {},
            },
            "user": "chatbot"
        }

def summarize_and_log(history, stored_messages, llm, session_id=None, use_local=False):
    logging.info("Starting summarization in a separate thread.")
    if not stored_messages:
        logging.info("No messages to summarize.")
        return False

    try:
        start_time = time.time()

        summarization_prompt = ChatPromptTemplate.from_messages([
            MessagesPlaceholder(variable_name="chat_history"),
            ("human", "Summarize the above chat messages into a concise message..."),
        ])

        summarization_chain = summarization_prompt | llm

        raw_summary = summarization_chain.invoke({"chat_history": stored_messages})

        if hasattr(raw_summary, "content"):
            content = raw_summary.content
            if isinstance(content, list):
                summary_text = "".join([
                    block.get("text", "") if isinstance(block, dict) else str(block) 
                    for block in content
                ])
            else:
                summary_text = str(content)
        else:
            summary_text = str(raw_summary)

        summary_message_for_db = AIMessage(content=summary_text)

        with threading.Lock():
            try:
                history.clear()
                history.add_user_message("Our current conversation summary till now")
                history.add_message(summary_message_for_db)
            except Exception as e:
                logging.warning(f"Could not save to database history (driver likely closed): {e}. Falling back to local history.")
                if session_id:
                    local_history = SessionChatHistory.get_chat_history(session_id)
                    local_history.add_message(HumanMessage(content="Our current conversation summary till now"))
                    local_history.add_message(summary_message_for_db)

        logging.info(f"Chat History summarized in {time.time() - start_time:.2f} seconds")
        return True

    except Exception as e:
        logging.error(f"An error occurred while summarizing messages: {e}", exc_info=True)
        return False
      
def create_graph_chain(model, graph):
    try:
        logging.info(f"Graph QA Chain using LLM model: {model}")

        cypher_llm,model_name, _ = get_llm(model)
        qa_llm,model_name, _ = get_llm(model)
        graph_chain = GraphCypherQAChain.from_llm(
            cypher_llm=cypher_llm,
            qa_llm=qa_llm,
            validate_cypher= True,
            graph=graph,
            # verbose=True, 
            allow_dangerous_requests=True,
            return_intermediate_steps = True,
            top_k=3
        )

        logging.info("GraphCypherQAChain instance created successfully.")
        return graph_chain,qa_llm,model_name

    except Exception as e:
        logging.error(f"An error occurred while creating the GraphCypherQAChain instance. : {e}") 

def get_graph_response(graph_chain, question):
    try:
        cypher_res = graph_chain.invoke({"query": question})
        
        response = cypher_res.get("result")
        cypher_query = ""
        context = []

        for step in cypher_res.get("intermediate_steps", []):
            if "query" in step:
                cypher_string = step["query"]
                cypher_query = cypher_string.replace("cypher\n", "").replace("\n", " ").strip() 
            elif "context" in step:
                context = step["context"]
        return {
            "response": response,
            "cypher_query": cypher_query,
            "context": context
        }
    
    except Exception as e:
        logging.error(f"An error occurred while getting the graph response : {e}")

def process_graph_response(model, graph, question, messages, history, session_id=None, summarize_history=True):
    try:
        graph_chain, qa_llm, model_version = create_graph_chain(model, graph)
        
        graph_response = get_graph_response(graph_chain, question)
        
        ai_response_content = graph_response.get("response", "Something went wrong")
        ai_response_content, normalizer_tokens = normalize_final_answer(
            question,
            str(graph_response.get("context", "")),
            ai_response_content,
            qa_llm,
        )
        ai_response = AIMessage(content=ai_response_content)
        
        messages.append(ai_response)
        # summarize_and_log(history, messages, qa_llm)
        if summarize_history:
            summarization_thread = threading.Thread(target=summarize_and_log, args=(history, messages, qa_llm, session_id))
            summarization_thread.start()
            logging.info("Summarization thread started.")
        metric_details = {"question":question,"contexts":graph_response.get("context", ""),"answer":ai_response_content}
        result = {
            "session_id": "", 
            "message": ai_response_content,
            "info": {
                "model": model_version,
                "cypher_query": graph_response.get("cypher_query", ""),
                "context": graph_response.get("context", ""),
                "mode": "graph",
                "response_time": 0,
                "total_tokens": normalizer_tokens,
                "metric_details": metric_details,
            },
            "user": "chatbot"
        }
        
        return result
    
    except Exception as e:
        logging.exception(f"Error processing graph response at {datetime.now()}: {str(e)}")
        return {
            "session_id": "",  
            "message": "Something went wrong",
            "info": {
                "model": model_version,
                "cypher_query": "",
                "context": "",
                "mode": "graph",
                "response_time": 0,
                "error": f"{type(e).__name__}: {str(e)}"
            },
            "user": "chatbot"
        }

def create_neo4j_chat_message_history(graph, session_id, write_access=True):
    """
    Creates and returns a Neo4jChatMessageHistory instance.

    """
    try:
        if write_access: 
            history = Neo4jChatMessageHistory(
                graph=graph,
                session_id=session_id
            )
            return history
        
        history = get_history_by_session_id(session_id)
        return history

    except Exception as e:
        logging.error(f"Error creating Neo4jChatMessageHistory: {e}")
        raise 

def get_chat_mode_settings(mode,settings_map=CHAT_MODE_CONFIG_MAP):
    default_settings = settings_map[CHAT_DEFAULT_MODE]
    try:
        chat_mode_settings = settings_map.get(mode, default_settings)
        chat_mode_settings["mode"] = mode
        
        logging.info(f"Chat mode settings: {chat_mode_settings}")
    
    except Exception as e:
        logging.error(f"Unexpected error: {e}", exc_info=True)
        raise

    return chat_mode_settings
    
def QA_RAG(graph, model, question, document_names, session_id, mode, write_access=True, email=None, uri=None, embedding_provider=None, embedding_model=None, summarize_history=True):
    logging.info(f"Chat Mode: {mode}")

    history = create_neo4j_chat_message_history(graph, session_id, write_access)
    messages = history.messages

    user_question = HumanMessage(content=question)
    messages.append(user_question)

    if mode == CHAT_GRAPH_MODE:
        result = process_graph_response(model, graph, question, messages, history, session_id, summarize_history)
    else:
        chat_mode_settings = get_chat_mode_settings(mode=mode)
        document_names= list(map(str.strip, json.loads(document_names)))
        result = process_chat_response(messages,history, question, model, graph, document_names,chat_mode_settings, email, uri, embedding_provider, embedding_model, session_id, summarize_history)

    result["session_id"] = session_id
    
    return result
