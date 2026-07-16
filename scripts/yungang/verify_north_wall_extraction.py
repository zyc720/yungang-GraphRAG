"""验证脚本：用宽松 prompt 对第38窟北壁 chunk 做实体抽取，确认限制是否过严。

用法：
    docker exec backend python /code/scripts/yungang/verify_north_wall_extraction.py
"""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any

# Neo4j
from neo4j import GraphDatabase
from neo4j.exceptions import Neo4jError

# LLM - 使用项目现有基础设施
from langchain_openai import ChatOpenAI
import httpx

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
NEO4J_URI = "bolt://yungang-neo4j:7687"
NEO4J_AUTH = ("neo4j", "YungangLocal-uc0MH0VkRFlWkQ8MtGHyVgt0")

LLM_MODEL_NAME = "DeepSeek-R1-Distill-Llama-70B"
LLM_BASE_URL = "https://10.131.0.199/dockerService/vllm-jhadmin-e7e341b2-21e0-4799-a18f-36e4872e228a/v1"
LLM_API_KEY = "2ec9b5890304428a96fc3f0e892cda76"

# 目标 28 个北壁对象
TARGET_28 = [
    "北壁上层", "北壁中层", "北壁下层",
    "北壁中层尖楣圆拱龛",
    "北壁上层供养像",
    "释迦佛、多宝佛",
    "龛楣禅定小坐佛",
    "主龛胁侍菩萨",
    "西侧倚坐佛",
    "西侧胡跪童子",
    "西侧立菩萨",
    "释迦涅槃主像",
    "涅槃上层五弟子",
    "涅槃中层举哀弟子",
    "须跋陀罗造像",
    "涅槃下层六身伎乐",
    "下层幢倒乐神",
    "幢倒乐神旁伴奏伎乐",
    "乘象投胎菩萨及持伞侍从",
    "踰城出家太子及持伞侍从",
    "下层男供养人、持香炉弟子、僮仆",
    "下层女供养人、托钵弟子、随侍",
    "释迦、多宝二佛并坐题材",
    "罗睺罗因缘故事",
    "释迦涅槃故事",
    "乘象投胎故事",
    "踰城出家故事",
    "幢倒乐神 / 百戏世俗供养题材",
]


# ---------------------------------------------------------------------------
# 宽松 Prompt（限制降到最低）
# ---------------------------------------------------------------------------
RELAXED_PROMPT = """你是云冈石窟知识图谱抽取助手。请从下面的文本中抽取**所有可作为独立对象**的实体和它们之间的关系。

你需要识别的对象类型包括但不限于：
- 空间/区域：壁面、上层、中层、下层、东侧、西侧、正中、龛下部
- 佛龛：圆拱龛、尖楣圆拱龛、盝形龛、屋形龛、佛传龛等
- 造像/人物：佛、菩萨、弟子、童子、供养人、伎乐、侍从、幢倒乐神等个体或组合
- 故事/题材：佛传、因缘、涅槃、乘象投胎、踰城出家、供养等
- 乐器：琵琶、横笛、筚篥、排箫等

抽取规则：
1. 文本中提到的每个独立对象都可以抽取为实体。
2. 只要文本有证据就抽取，不要因为类型限制而跳过。
3. 实体名称要包含空间上下文（如"北壁上层"而不是"上层"）。
4. 造像、人物可以细分为独立实体（如"西侧倚坐佛"独立于"北壁中层"）。
5. 故事/题材要单独抽取，不要合并到造像实体中。

关系类型：
- 属于、位于、包含、雕刻有、表现题材、题材包含对象、相邻、对称、手持、伴奏、依据文献

请输出 JSON 数组，每个元素包含 head, head_type, relation, tail, tail_type 五个字段。
head_type 和 tail_type 可以是任意合理的类型名称。

只输出 JSON，不要输出其他内容。"""

# ---------------------------------------------------------------------------
# 与当前 schema 一致的严格 Prompt（对照用）
# ---------------------------------------------------------------------------
STRICT_PROMPT = """你是云冈石窟第38窟知识图谱抽取助手。

允许节点类型：
- 洞窟：第38窟整体。
- 壁面：北壁、南壁、东壁、西壁。
- 窟顶：窟顶空间。
- 区域层级：壁面或窟顶中的上层、中层、下层、东西侧、中心区等可定位局部区域。
- 佛龛：圆拱龛、屋形龛、盝形龛、尖楣圆拱龛、佛传龛等。
- 造像对象：可与截图区域绑定的单体造像或稳定造像组合。
- 题材故事：佛传、因缘、本生、涅槃、供养、百戏等。
- 乐器：图像或文献中描述的乐器。
- 历史人物、时代、文献来源。

允许关系类型：属于、位于、包含、雕刻有、表现题材、题材包含对象、相邻、对称、手持、伴奏、依据文献。

关系方向规则：
- 壁面/窟顶/区域层级/佛龛 属于 洞窟或上位空间。
- 造像对象 位于 壁面/区域层级/佛龛。
- 壁面/区域层级/佛龛 包含 区域层级/佛龛/造像对象。
- 壁面/区域层级/佛龛 雕刻有 造像对象/乐器。
- 壁面/区域层级/佛龛/造像对象 表现题材 题材故事。
- 题材故事 题材包含对象 造像对象。

输出格式：JSON 数组，每个对象的字段为 head, head_type, relation, tail, tail_type。
只输出 JSON，不要输出其他内容。"""


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

def get_north_wall_chunk(driver) -> str:
    """从 Neo4j 获取北壁原文 chunk。"""
    query = """
    MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:HAS_ENTITY]-(chunk)
    WHERE chunk.text CONTAINS "中间佛龛内雕释迦"
    RETURN chunk.text AS text
    LIMIT 1
    """
    with driver.session(database="neo4j") as session:
        result = session.run(query)
        record = result.single()
        return record["text"] if record else ""


def get_current_graph_entities(driver) -> dict[str, set[str]]:
    """获取当前图谱中所有北壁相关实体。"""
    query_semantic = """
    MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:包含]->(region:__Entity__)
    MATCH (region)-[:包含|雕刻有|表现题材|题材包含对象|位于*1..2]->(entity:__Entity__)
    WHERE entity.id <> "第38窟"
    RETURN DISTINCT labels(entity)[1] AS node_type, entity.id AS id
    ORDER BY node_type, id
    """
    query_chunk = """
    MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:HAS_ENTITY]-(chunk)-[:HAS_ENTITY]-(entity:__Entity__)
    WHERE entity.id CONTAINS "北壁"
       OR entity.id IN [
         "释迦涅槃主像", "涅槃下层六身伎乐", "乘象投胎菩萨及持伞侍从",
         "幢倒乐神", "释迦佛、多宝佛", "释迦、多宝二佛并坐题材",
         "乘象投胎故事", "踰城出家故事", "释迦涅槃故事",
         "幢倒乐神/百戏世俗供养题材"
       ]
    RETURN DISTINCT labels(entity)[1] AS node_type, entity.id AS id
    ORDER BY node_type, id
    """

    entities: dict[str, set[str]] = {}
    with driver.session(database="neo4j") as session:
        for query in [query_semantic, query_chunk]:
            for record in session.run(query):
                node_type = record["node_type"]
                entity_id = record["id"]
                entities.setdefault(node_type, set()).add(entity_id)
    return entities


def call_llm(prompt: str, chunk_text: str) -> str:
    """调用 LLM 进行抽取。"""
    llm = ChatOpenAI(
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL,
        model=LLM_MODEL_NAME,
        temperature=0,
        http_client=httpx.Client(verify=False),
        http_async_client=httpx.AsyncClient(verify=False),
    )

    full_prompt = f"{prompt}\n\n文本内容：\n\n{chunk_text}"
    response = llm.invoke(full_prompt)
    return response.content if hasattr(response, "content") else str(response)


def parse_entities_from_response(response_text: str) -> set[str]:
    """从 LLM 响应中提取所有实体名。"""
    # 尝试提取 JSON
    text = response_text.strip()

    # 去掉可能的 markdown 代码块标记
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:]) if lines[0].startswith("```") else text
        if text.endswith("```"):
            text = text[:-3]

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # 尝试用正则修复
        import re
        # 提取所有 head 和 tail 值
        heads = set(re.findall(r'"head"\s*:\s*"([^"]+)"', text))
        tails = set(re.findall(r'"tail"\s*:\s*"([^"]+)"', text))
        return heads | tails

    if isinstance(data, list):
        entities: set[str] = set()
        for item in data:
            if isinstance(item, dict):
                if "head" in item:
                    entities.add(item["head"])
                if "tail" in item:
                    entities.add(item["tail"])
        return entities
    return set()


def main() -> None:
    logger.info("连接 Neo4j...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)

    try:
        # 1. 获取北壁 chunk
        logger.info("获取北壁 chunk 文本...")
        chunk_text = get_north_wall_chunk(driver)
        if not chunk_text:
            logger.error("未找到北壁 chunk")
            sys.exit(1)
        logger.info("Chunk 长度: %d 字符", len(chunk_text))
        print("\n" + "=" * 70)
        print("北壁原文 Chunk:")
        print("=" * 70)
        print(chunk_text[:500] + "..." if len(chunk_text) > 500 else chunk_text)

        # 2. 获取当前图谱中的北壁实体
        logger.info("\n获取当前图谱北壁实体...")
        current_entities = get_current_graph_entities(driver)
        current_all = {eid for ids in current_entities.values() for eid in ids}

        print("\n" + "=" * 70)
        print("当前图谱中已有的北壁实体 (按类型):")
        print("=" * 70)
        for node_type in sorted(current_entities):
            ids = sorted(current_entities[node_type])
            print(f"  [{node_type}] ({len(ids)}个): {', '.join(ids)}")
        print(f"\n  总计: {len(current_all)} 个实体")

        # 3. 对照 28 目标
        missing_in_graph = [e for e in TARGET_28 if e not in current_all]
        print("\n" + "=" * 70)
        print("对照28目标，图谱缺失的实体:")
        print("=" * 70)
        for e in missing_in_graph:
            print(f"  ❌ {e}")
        print(f"\n  缺失: {len(missing_in_graph)}/{len(TARGET_28)}")

        # 4. 宽松 Prompt 抽取
        logger.info("\n" + "=" * 70)
        logger.info("用【宽松 Prompt】调用 LLM 抽取...")
        logger.info("=" * 70)

        relaxed_response = call_llm(RELAXED_PROMPT, chunk_text)
        relaxed_entities = parse_entities_from_response(relaxed_response)

        print("\n宽松 Prompt 抽取到的实体 (%d 个):" % len(relaxed_entities))
        for e in sorted(relaxed_entities):
            in_graph = "✅" if e in current_all else "🆕"
            print(f"  {in_graph} {e}")

        relaxed_hits = relaxed_entities & set(TARGET_28)
        relaxed_misses = set(TARGET_28) - relaxed_entities
        print(f"\n宽松 Prompt 命中28目标: {len(relaxed_hits)}/{len(TARGET_28)}")
        if relaxed_hits:
            print(f"  命中: {', '.join(sorted(relaxed_hits))}")
        if relaxed_misses:
            print(f"  仍缺失: {', '.join(sorted(relaxed_misses))}")

        # 5. 严格 Prompt 抽取（对照）
        logger.info("\n" + "=" * 70)
        logger.info("用【严格 Prompt】调用 LLM 抽取（对照）...")
        logger.info("=" * 70)

        strict_response = call_llm(STRICT_PROMPT, chunk_text)
        strict_entities = parse_entities_from_response(strict_response)

        print("\n严格 Prompt 抽取到的实体 (%d 个):" % len(strict_entities))
        for e in sorted(strict_entities):
            in_graph = "✅" if e in current_all else "🆕"
            print(f"  {in_graph} {e}")

        strict_hits = strict_entities & set(TARGET_28)
        strict_misses = set(TARGET_28) - strict_entities
        print(f"\n严格 Prompt 命中28目标: {len(strict_hits)}/{len(TARGET_28)}")
        if strict_hits:
            print(f"  命中: {', '.join(sorted(strict_hits))}")
        if strict_misses:
            print(f"  仍缺失: {', '.join(sorted(strict_misses))}")

        # 6. 对比总结
        print("\n" + "=" * 70)
        print("对比总结:")
        print("=" * 70)
        print(f"  当前图谱实体数:     {len(current_all)}")
        print(f"  宽松 Prompt 实体数: {len(relaxed_entities)}")
        print(f"  严格 Prompt 实体数: {len(strict_entities)}")
        print(f"  宽松命中28目标:     {len(relaxed_hits)}/{len(TARGET_28)}")
        print(f"  严格命中28目标:     {len(strict_hits)}/{len(TARGET_28)}")

        # LLM 原始响应
        print("\n" + "=" * 70)
        print("宽松 Prompt LLM 原始响应 (前3000字符):")
        print("=" * 70)
        print(relaxed_response[:3000])

        print("\n" + "=" * 70)
        print("严格 Prompt LLM 原始响应 (前3000字符):")
        print("=" * 70)
        print(strict_response[:3000])

    finally:
        driver.close()


if __name__ == "__main__":
    main()
