"""Trace Layer 1 filtering: what does strict_mode drop?

Usage: docker exec backend python /code/scripts/yungang/trace_layer1_filter.py
"""
from __future__ import annotations
import logging, os, sys
from langchain_openai import ChatOpenAI
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain_core.documents import Document
import httpx

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

ALLOWED_NODES = ["洞窟", "壁面", "窟顶", "区域层级", "佛龛", "造像对象", "题材故事", "乐器", "历史人物", "时代", "文献来源"]
ALLOWED_RELS = ["属于", "位于", "包含", "雕刻有", "表现题材", "题材包含对象", "相邻", "对称", "手持", "伴奏", "依据文献"]

_cfg = os.getenv("LLM_MODEL_CONFIG_DEEPSEEK_CHAT", "")
if _cfg:
    _p = [x.strip() for x in _cfg.split(",")]
    LLM_MODEL, LLM_URL, LLM_KEY = _p[0], _p[1], _p[2]
else:
    LLM_MODEL = "DeepSeek-R1-Distill-Llama-70B"
    LLM_URL = "https://10.131.0.199/dockerService/vllm-jhadmin-e7e341b2-21e0-4799-a18f-36e4872e228a/v1"
    LLM_KEY = "2ec9b5890304428a96fc3f0e892cda76"

# North wall chunk text
CHUNK_TEXT = """二、造像题材

1、北壁（图1）

中间佛龛内雕释迦、多宝并坐像，龛外雕二菩萨立像。龛楣内刻九尊禅定小坐佛，龛外上 部刻三列供养像，有头光，双手合十，下层作胡跪状。佛着褒衣博带式佛衣，内着僧祇 支，大衣右襟甩至左臂处垂下。菩萨戴花冠，佩交叉式帔帛，双足有地神托持。

佛龛两侧刻佛传龛。西侧刻一倚坐佛和一立菩萨，其间一童子胡跪合掌，佛伸左手抚摩其 顶，可能为罗睺罗因缘故事③。东侧刻释迦涅槃像，分作三层，上层刻五弟子；中层刻涅 槃像，一弟子扶持佛头，一弟子托脚，佛身后刻五弟子举哀，作悲泣、懊丧、闷绝状；下
层刻六身伎乐，手持琵琶、横笛、筚篥、细腰鼓、圆腰鼓、排箫等乐器，作吹弹状④。佛 龛下部，正中原刻铭记，铭刻两侧对称刻出幢倒乐神、乘象投胎、踰城出家以及男女供养 人像等。幢倒乐神，东侧作一人双手持竿，一人在竿顶倒立状，其旁有持筚篥、横笛、细 腰鼓、排箫等乐器作伴奏的六伎乐；西侧作一人顶竿，一人缘竿爬至竿中腰，一人在竿顶 仰卧，其旁有持横笛、筚篥、排箫、琵琶等乐器伴奏的六伎乐⑤。幢倒乐神东侧，刻一菩 萨骑象，一人持伞盖随侍，西侧刻一菩萨乘马，亦随一人持伞盖，当为能仁菩萨乘象投胎 与悉达太子骑马踰城出家，这种题材多见于云冈等北朝石窟⑥。佛龛下部两端，分别浮雕 男女供养人行列。东端为一弟子持长柄香炉作前导，后有二男供养人持花礼佛，众僮仆持 伞盖、圆扇随侍。西端为一弟子托钵作前导，后有二女供养人，随侍持伞盖，像旁刻题 名。"""


def main():
    llm = ChatOpenAI(
        api_key=LLM_KEY, base_url=LLM_URL, model=LLM_MODEL, temperature=0,
        http_client=httpx.Client(verify=False),
        http_async_client=httpx.AsyncClient(verify=False),
    )

    # Build transformer WITHOUT additional_instructions (bare LangChain prompt)
    transformer_no_extra = LLMGraphTransformer(
        llm=llm, allowed_nodes=ALLOWED_NODES, allowed_relationships=ALLOWED_RELS,
        strict_mode=False,  # <-- turn OFF filtering so we see everything
        ignore_tool_usage=True,
    )

    # Monkey-patch process_response to intercept raw LLM output
    original_process = transformer_no_extra.process_response
    raw_llm_outputs = []

    def patched_process(document, config=None):
        text = document.page_content
        raw = transformer_no_extra.chain.invoke({"input": text}, config=config)
        if not isinstance(raw, str):
            raw = raw.content
        raw_llm_outputs.append(raw)
        return original_process(document, config)

    transformer_no_extra.process_response = patched_process

    doc = Document(page_content=CHUNK_TEXT)
    result_no_filter = transformer_no_extra.process_response(doc)

    # Now count
    all_node_types = set(n.type for n in result_no_filter.nodes)
    all_rel_types = set(r.type for r in result_no_filter.relationships)

    # What would strict_mode drop?
    lower_allowed = [t.lower() for t in ALLOWED_NODES]
    kept_nodes = [n for n in result_no_filter.nodes if n.type.lower() in lower_allowed]
    dropped_nodes = [n for n in result_no_filter.nodes if n.type.lower() not in lower_allowed]

    lower_rels = [r.lower() for r in ALLOWED_RELS]
    kept_rels = [r for r in result_no_filter.relationships if r.type.lower() in lower_rels]
    dropped_rels = [r for r in result_no_filter.relationships if r.type.lower() not in lower_rels]

    # Also relationships dropped because source/target node type is wrong
    extra_dropped_rels = [
        r for r in kept_rels
        if r.source.type.lower() not in lower_allowed or r.target.type.lower() not in lower_allowed
    ]

    print("=" * 70)
    print("Layer 1 (LLMGraphTransformer) 过滤分析")
    print("=" * 70)
    print(f"\nLLM 原始输出 (strict_mode=False):")
    print(f"  Nodes: {len(result_no_filter.nodes)}")
    print(f"  Relationships: {len(result_no_filter.relationships)}")

    print(f"\nLLM 实际使用的 Node Types ({len(all_node_types)} 种):")
    for t in sorted(all_node_types):
        count = sum(1 for n in result_no_filter.nodes if n.type == t)
        allowed = "✅" if t.lower() in lower_allowed else "❌ 会被过滤"
        print(f"  {t}: {count} 个 {allowed}")

    print(f"\nLLM 实际使用的 Relationship Types ({len(all_rel_types)} 种):")
    for t in sorted(all_rel_types):
        count = sum(1 for r in result_no_filter.relationships if r.type == t)
        allowed = "✅" if t.lower() in lower_rels else "❌ 会被过滤"
        print(f"  {t}: {count} 个 {allowed}")

    print(f"\nstrict_mode=True 过滤结果:")
    print(f"  类型不匹配的 Nodes (被丢弃): {len(dropped_nodes)}")
    for n in dropped_nodes:
        print(f"    ❌ id={n.id}, type={n.type}")
    print(f"  类型不匹配的 Relationships (被丢弃): {len(dropped_rels)}")
    for r in dropped_rels:
        print(f"    ❌ {r.source.id}({r.source.type}) -[{r.type}]-> {r.target.id}({r.target.type})")
    print(f"  Node 类型导致丢弃的 Rels: {len(extra_dropped_rels)}")
    for r in extra_dropped_rels:
        print(f"    ❌ {r.source.id}({r.source.type}) -[{r.type}]-> {r.target.id}({r.target.type})")

    print(f"\n  过滤前: {len(result_no_filter.nodes)} nodes, {len(result_no_filter.relationships)} rels")
    print(f"  过滤后: {len(kept_nodes)} nodes, {len(kept_rels) - len(extra_dropped_rels)} rels")

    # Show raw LLM output excerpt
    if raw_llm_outputs:
        raw = raw_llm_outputs[0]
        print(f"\nLLM 原始输出 (前1500字符):")
        print(raw[:1500])

    # ---- ROUND 2: With Yungang extraction instructions ----
    import sys
    sys.path.insert(0, '/code')
    from yungang.prompts import YUNGANG_EXTRACTION_INSTRUCTIONS

    print(f"\n{'=' * 70}")
    print("对比: 加入 YUNGANG_EXTRACTION_INSTRUCTIONS (更新后的云冈 prompt)")
    print("=" * 70)

    transformer_yungang = LLMGraphTransformer(
        llm=llm, allowed_nodes=ALLOWED_NODES, allowed_relationships=ALLOWED_RELS,
        strict_mode=False,
        ignore_tool_usage=True,
        additional_instructions=YUNGANG_EXTRACTION_INSTRUCTIONS,
    )

    yungang_result = transformer_yungang.process_response(doc)

    all_yn_types = set(n.type for n in yungang_result.nodes)
    all_yn_rel_types = set(r.type for r in yungang_result.relationships)

    print(f"\nLLM 原始输出 (strict_mode=False):")
    print(f"  Nodes: {len(yungang_result.nodes)}")
    print(f"  Relationships: {len(yungang_result.relationships)}")

    print(f"\nLLM 实际使用的 Node Types ({len(all_yn_types)} 种):")
    for t in sorted(all_yn_types):
        count = sum(1 for n in yungang_result.nodes if n.type == t)
        allowed = "✅" if t.lower() in lower_allowed else "❌ 会被过滤"
        print(f"  {t}: {count} 个 {allowed}")

    # Show entities with their types
    print(f"\n所有实体 (含类型):")
    for n in yungang_result.nodes:
        print(f"  [{n.type}] {n.id}")

    # strict_mode filtering for yungang version
    yn_kept = [n for n in yungang_result.nodes if n.type.lower() in lower_allowed]
    yn_dropped = [n for n in yungang_result.nodes if n.type.lower() not in lower_allowed]
    yn_kept_rels = [r for r in yungang_result.relationships if r.type.lower() in lower_rels]
    yn_dropped_rels = [r for r in yungang_result.relationships if r.type.lower() not in lower_rels]
    yn_extra_dropped = [r for r in yn_kept_rels if r.source.type.lower() not in lower_allowed or r.target.type.lower() not in lower_allowed]

    if yn_dropped:
        print(f"\nstrict_mode 会丢弃的 Nodes: {len(yn_dropped)}")
        for n in yn_dropped:
            print(f"  ❌ [{n.type}] {n.id}")
    else:
        print(f"\nstrict_mode 丢弃 Nodes: 0")

    print(f"\n对比总结:")
    print(f"  Bare LangChain: {len(result_no_filter.nodes)} nodes, {len(result_no_filter.relationships)} rels")
    print(f"  云冈 Prompt:    {len(yungang_result.nodes)} nodes, {len(yungang_result.relationships)} rels")


if __name__ == "__main__":
    main()
