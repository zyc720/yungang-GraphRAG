"""Verify North Wall entity extraction: relaxed vs strict prompt.

Usage: docker exec backend python /code/scripts/yungang/verify_north_wall_extraction.py
"""
from __future__ import annotations
import json, logging, os, re, sys
from collections import defaultdict
from neo4j import GraphDatabase
from langchain_openai import ChatOpenAI
import httpx

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ---- Config ----
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://yungang-neo4j:7687")
NEO4J_PWD = os.getenv("NEO4J_PASSWORD", "YungangLocal-uc0MH0VkRFlWkQ8MtGHyVgt0")
_cfg = os.getenv("LLM_MODEL_CONFIG_DEEPSEEK_CHAT", "")
if _cfg:
    _p = [x.strip() for x in _cfg.split(",")]
    LLM_MODEL, LLM_URL, LLM_KEY = _p[0], _p[1], _p[2]
else:
    LLM_MODEL = "DeepSeek-R1-Distill-Llama-70B"
    LLM_URL = "https://10.131.0.199/dockerService/vllm-jhadmin-e7e341b2-21e0-4799-a18f-36e4872e228a/v1"
    LLM_KEY = "2ec9b5890304428a96fc3f0e892cda76"

ALLOWED_TYPES = {"洞窟", "壁面", "窟顶", "区域层级", "佛龛", "造像对象", "题材故事", "乐器", "历史人物", "时代", "文献来源"}

TARGET_28 = [
    "北壁上层", "北壁中层", "北壁下层",
    "北壁中层尖楣圆拱龛", "北壁上层供养像",
    "释迦佛、多宝佛", "龛楣禅定小坐佛", "主龛胁侍菩萨",
    "西侧倚坐佛", "西侧胡跪童子", "西侧立菩萨",
    "释迦涅槃主像", "涅槃上层五弟子", "涅槃中层举哀弟子",
    "须跋陀罗造像", "涅槃下层六身伎乐",
    "下层幢倒乐神", "幢倒乐神旁伴奏伎乐",
    "乘象投胎菩萨及持伞侍从", "踰城出家太子及持伞侍从",
    "下层男供养人、持香炉弟子、僮仆", "下层女供养人、托钵弟子、随侍",
    "释迦、多宝二佛并坐题材", "罗睺罗因缘故事",
    "释迦涅槃故事", "乘象投胎故事", "踰城出家故事",
    "幢倒乐神 / 百戏世俗供养题材",
]

RELAXED_PROMPT = """从文本中抽取所有可独立存在的实体和关系。
对象类型可自由命名（如空间/区域、佛龛、造像/人物、故事/题材、乐器等）。
规则：每个独立对象都抽；实体名必须包含空间上下文（如"北壁上层"而非"上层"）；造像人物可细分为独立实体。
关系：属于、位于、包含、雕刻有、表现题材、题材包含对象、相邻、对称、手持、伴奏
直接输出 JSON 数组 [{"head":"..","head_type":"..","relation":"..","tail":"..","tail_type":"..}]，不要输出思考过程或 Markdown。"""

STRICT_PROMPT = """你是云冈石窟第38窟知识图谱抽取助手。
允许节点类型：洞窟、壁面、窟顶、区域层级、佛龛、造像对象、题材故事、乐器、历史人物、时代、文献来源
允许关系：属于、位于、包含、雕刻有、表现题材、题材包含对象、相邻、对称、手持、伴奏、依据文献
直接输出 JSON 数组 [{"head":"..","head_type":"..","relation":"..","tail":"..","tail_type":"..}]，不要输出思考过程或 Markdown。"""


# ---- Parse utilities ----

def parse_llm_response(text: str) -> tuple[list[dict], str]:
    """Parse LLM response. Returns (triples, method_used)."""
    original = text
    # Step 1: remove R1 think tags
    text = re.sub(r'<think>[\s\S]*?</think>', '', text, flags=re.DOTALL)
    # Step 2: remove markdown code fences
    text = re.sub(r'```\w*\n?', '', text)
    # Step 3: try JSON array
    json_match = re.search(r'\[[\s\S]*\]', text)
    if json_match:
        try:
            data = json.loads(json_match.group(0))
            if isinstance(data, list) and all(isinstance(i, dict) and "head" in i for i in data):
                return data, "json_array"
        except json.JSONDecodeError:
            pass
    # Step 4: fallback - regex extract head/tail
    pattern = r'"head"\s*:\s*"([^"]+)"\s*,\s*"head_type"\s*:\s*"([^"]+)"\s*,\s*"relation"\s*:\s*"([^"]+)"\s*,\s*"tail"\s*:\s*"([^"]+)"\s*,\s*"tail_type"\s*:\s*"([^"]+)"'
    matches = re.findall(pattern, text)
    if matches:
        triples = [{"head": m[0], "head_type": m[1], "relation": m[2], "tail": m[3], "tail_type": m[4]} for m in matches]
        return triples, "regex_fallback"
    return [], "parse_failed"


def collect_by_type(triples: list[dict]) -> dict[str, set[str]]:
    """Group entities by their type."""
    entities: dict[str, set[str]] = defaultdict(set)
    for t in triples:
        for prefix in ("head", "tail"):
            name = (t.get(prefix) or "").strip()
            etype = (t.get(f"{prefix}_type") or "").strip()
            if name:
                entities[etype].add(name)
    return dict(entities)


# ---- Neo4j queries ----

def get_north_wall_chunk(driver) -> str:
    query = """
    MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:HAS_ENTITY]-(chunk)
    WHERE chunk.text CONTAINS "中间佛龛内雕释迦"
    RETURN chunk.text AS text LIMIT 1
    """
    with driver.session(database="neo4j") as s:
        rec = s.run(query).single()
        return rec["text"] if rec else ""


def get_current_entities(driver) -> dict[str, set[str]]:
    queries = [
        """MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:包含]->(r:__Entity__)
           MATCH (r)-[:包含|雕刻有|表现题材|题材包含对象|位于*1..2]->(e:__Entity__)
           WHERE e.id <> "第38窟"
           RETURN DISTINCT labels(e)[1] AS t, e.id AS id ORDER BY t, id""",
        """MATCH (wall:__Entity__ {id: "第38窟_北壁"})-[:HAS_ENTITY]-(c)-[:HAS_ENTITY]-(e:__Entity__)
           WHERE e.id CONTAINS "北壁" OR e.id IN [
             "释迦涅槃主像","涅槃下层六身伎乐","乘象投胎菩萨及持伞侍从",
             "幢倒乐神","释迦佛、多宝佛","释迦、多宝二佛并坐题材",
             "乘象投胎故事","踰城出家故事","释迦涅槃故事",
             "幢倒乐神/百戏世俗供养题材"]
           RETURN DISTINCT labels(e)[1] AS t, e.id AS id ORDER BY t, id""",
    ]
    entities: dict[str, set[str]] = defaultdict(set)
    with driver.session(database="neo4j") as s:
        for q in queries:
            for rec in s.run(q):
                entities[rec["t"]].add(rec["id"])
    return dict(entities)


# ---- LLM ----

def call_llm(prompt: str, chunk_text: str) -> str:
    llm = ChatOpenAI(
        api_key=LLM_KEY, base_url=LLM_URL, model=LLM_MODEL, temperature=0,
        http_client=httpx.Client(verify=False),
        http_async_client=httpx.AsyncClient(verify=False),
    )
    full = f"{prompt}\n\n文本内容：\n\n{chunk_text}"
    resp = llm.invoke(full)
    return resp.content if hasattr(resp, "content") else str(resp)


# ---- Main ----

def main():
    driver = GraphDatabase.driver(NEO4J_URI, auth=("neo4j", NEO4J_PWD))
    try:
        # 1. Get chunk
        chunk = get_north_wall_chunk(driver)
        if not chunk:
            logger.error("No North Wall chunk found")
            sys.exit(1)
        logger.info("Chunk: %d chars", len(chunk))

        # 2. Current graph
        cur = get_current_entities(driver)
        cur_all = {eid for ids in cur.values() for eid in ids}
        print("=" * 70)
        print("当前图谱北壁实体 (按类型):")
        for t in sorted(cur):
            ids = sorted(cur[t])
            print(f"  [{t}] ({len(ids)}): {', '.join(ids)}")
        print(f"  总计: {len(cur_all)}, 缺失28目标: {sum(1 for e in TARGET_28 if e not in cur_all)}/{len(TARGET_28)}")

        # 3. Test both prompts
        for label, prompt in [("宽松 Prompt", RELAXED_PROMPT), ("严格 Prompt", STRICT_PROMPT)]:
            print(f"\n{'=' * 70}")
            print(f"调用 {label} ...")
            logger.info("Calling %s ...", label)
            resp = call_llm(prompt, chunk)
            triples, method = parse_llm_response(resp)
            entities = collect_by_type(triples)
            all_names = {n for names in entities.values() for n in names}

            print(f"解析方式: {method}, 三元组: {len(triples)}, 实体: {len(all_names)}")
            print(f"\n按类型分组:")
            for etype in sorted(entities):
                names = sorted(entities[etype])
                in_allowed = "✅" if etype in ALLOWED_TYPES else "❌ 不在Schema中"
                print(f"\n  [{etype}] {in_allowed} ({len(names)}个):")
                for n in names:
                    marker = "✅" if n in cur_all else "🆕"
                    print(f"    {marker} {n}")

            # Type mismatch analysis
            llm_types = set(entities.keys())
            matching = llm_types & ALLOWED_TYPES
            mismatching = llm_types - ALLOWED_TYPES
            if mismatching:
                lost_count = sum(len(entities[t]) for t in mismatching)
                print(f"\n  ⚠️ 类型不匹配: LLM 使用了 {sorted(mismatching)}，共 {lost_count} 个实体会被 strict_mode 丢弃!")

            hits = all_names & set(TARGET_28)
            print(f"\n  命中28目标: {len(hits)}/{len(TARGET_28)}")
            if hits:
                print(f"  命中: {', '.join(sorted(hits))}")

            # Print raw response excerpt
            print(f"\n  LLM 原始响应 (前800字符):")
            clean = re.sub(r'<think>[\s\S]*?</think>', '...<think omitted>...', resp, flags=re.DOTALL)
            print(f"  {clean[:800]}")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
