"""Print entities and relationships at each pipeline step for North Wall chunk.

Usage: docker exec backend python /code/scripts/yungang/trace_full_pipeline.py
"""
from __future__ import annotations
import logging, os, sys
sys.path.insert(0, '/code')
from langchain_openai import ChatOpenAI
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain_core.documents import Document
import httpx

logging.basicConfig(level=logging.WARNING)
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

CHUNK = """二、造像题材

1、北壁（图1）

中间佛龛内雕释迦、多宝并坐像，龛外雕二菩萨立像。龛楣内刻九尊禅定小坐佛，龛外上 部刻三列供养像，有头光，双手合十，下层作胡跪状。佛着褒衣博带式佛衣，内着僧祇 支，大衣右襟甩至左臂处垂下。菩萨戴花冠，佩交叉式帔帛，双足有地神托持。

佛龛两侧刻佛传龛。西侧刻一倚坐佛和一立菩萨，其间一童子胡跪合掌，佛伸左手抚摩其 顶，可能为罗睺罗因缘故事③。东侧刻释迦涅槃像，分作三层，上层刻五弟子；中层刻涅 槃像，一弟子扶持佛头，一弟子托脚，佛身后刻五弟子举哀，作悲泣、懊丧、闷绝状；下
层刻六身伎乐，手持琵琶、横笛、筚篥、细腰鼓、圆腰鼓、排箫等乐器，作吹弹状④。佛 龛下部，正中原刻铭记，铭刻两侧对称刻出幢倒乐神、乘象投胎、踰城出家以及男女供养 人像等。幢倒乐神，东侧作一人双手持竿，一人在竿顶倒立状，其旁有持筚篥、横笛、细 腰鼓、排箫等乐器作伴奏的六伎乐；西侧作一人顶竿，一人缘竿爬至竿中腰，一人在竿顶 仰卧，其旁有持横笛、筚篥、排箫、琵琶等乐器伴奏的六伎乐⑤。幢倒乐神东侧，刻一菩 萨骑象，一人持伞盖随侍，西侧刻一菩萨乘马，亦随一人持伞盖，当为能仁菩萨乘象投胎 与悉达太子骑马踰城出家，这种题材多见于云冈等北朝石窟⑥。佛龛下部两端，分别浮雕 男女供养人行列。东端为一弟子持长柄香炉作前导，后有二男供养人持花礼佛，众僮仆持 伞盖、圆扇随侍。西端为一弟子托钵作前导，后有二女供养人，随侍持伞盖，像旁刻题 名。"""


def print_entities(title: str, nodes: list, relationships: list = None):
    print(f"\n{'='*70}")
    print(title)
    print(f"{'='*70}")
    print(f"\n实体 ({len(nodes)} 个):")
    for n in nodes:
        nid = getattr(n, 'id', str(n))
        ntype = getattr(n, 'type', '')
        print(f"  [{ntype}] {nid}")
    if relationships is not None:
        print(f"\n关系 ({len(relationships)} 个):")
        for r in relationships:
            s = r.source if hasattr(r, 'source') else r
            t = r.target if hasattr(r, 'target') else None
            sid = getattr(s, 'id', str(s))
            stype = getattr(s, 'type', '')
            tid = getattr(t, 'id', '') if t else ''
            ttype = getattr(t, 'type', '') if t else ''
            rtype = getattr(r, 'type', '')
            print(f"  [{stype}] {sid}  --{rtype}-->  [{ttype}] {tid}")


def print_filter_report(before_nodes, before_rels, after_nodes, after_rels, filter_name: str):
    dropped_nodes = len(before_nodes) - len(after_nodes)
    dropped_rels = len(before_rels) - len(after_rels)
    print(f"\n--- {filter_name}: 丢弃 {dropped_nodes} nodes, {dropped_rels} rels ---")
    before_n = {(getattr(n, 'id', str(n)), getattr(n, 'type', '')) for n in before_nodes}
    after_n = {(getattr(n, 'id', str(n)), getattr(n, 'type', '')) for n in after_nodes}
    for nid, ntype in sorted(before_n - after_n):
        print(f"  丢弃实体: [{ntype}] {nid}")
    if before_rels:
        for r in before_rels:
            s = r.source
            t = r.target
            sid, stype = getattr(s, 'id', str(s)), getattr(s, 'type', '')
            tid, ttype = getattr(t, 'id', str(t)), getattr(t, 'type', '')
            rtype = getattr(r, 'type', '')
            if r not in after_rels:
                print(f"  丢弃关系: [{stype}] {sid} --{rtype}--> [{ttype}] {tid}")


def main():
    llm = ChatOpenAI(
        api_key=LLM_KEY, base_url=LLM_URL, model=LLM_MODEL, temperature=0,
        http_client=httpx.Client(verify=False),
        http_async_client=httpx.AsyncClient(verify=False),
    )
    doc = Document(page_content=CHUNK)

    # ============================================================
    # STEP 0: LLM Raw Output (strict_mode=False, no extra prompt)
    # ============================================================
    transformer_raw = LLMGraphTransformer(
        llm=llm, allowed_nodes=ALLOWED_NODES, allowed_relationships=ALLOWED_RELS,
        strict_mode=False, ignore_tool_usage=True,
    )
    result_step0 = transformer_raw.process_response(doc)
    print_entities("Step 0: LLM 原始输出 (strict_mode=False, 无云冈 prompt)",
                   result_step0.nodes, result_step0.relationships)

    # ============================================================
    # STEP 1: strict_mode filtering (Layer 1)
    # ============================================================
    lower_allowed = [t.lower() for t in ALLOWED_NODES]
    lower_rels = [r.lower() for r in ALLOWED_RELS]
    kept_nodes = [n for n in result_step0.nodes if n.type.lower() in lower_allowed]
    kept_rels = [r for r in result_step0.relationships
                 if r.type.lower() in lower_rels
                 and r.source.type.lower() in lower_allowed
                 and r.target.type.lower() in lower_allowed]
    print_filter_report(result_step0.nodes, result_step0.relationships,
                        kept_nodes, kept_rels, "Layer 1: strict_mode")

    # ============================================================
    # STEP 2: normalization (Layer 2)
    # ============================================================
    from yungang.normalization import normalize_yungang_graph_documents
    from langchain_community.graphs.graph_document import GraphDocument

    gd = GraphDocument(nodes=list(kept_nodes), relationships=list(kept_rels), source=doc)
    normalized_gd_list = normalize_yungang_graph_documents([gd])
    normalized_gd = normalized_gd_list[0] if normalized_gd_list else gd

    print_entities("Step 2: 归一化后 (Layer 2 normalization)",
                   normalized_gd.nodes, normalized_gd.relationships)
    print_filter_report(kept_nodes, kept_rels,
                        normalized_gd.nodes, normalized_gd.relationships,
                        "Layer 2: normalization")

    # ============================================================
    # STEP 3: relation verification (Layer 3)
    # ============================================================
    from yungang.relation_verification import verify_yungang_graph_documents
    verified_gd_list = verify_yungang_graph_documents(normalized_gd_list, model=LLM_MODEL)
    verified_gd = verified_gd_list[0] if verified_gd_list else normalized_gd

    print_entities("Step 3: 关系验证后 (Layer 3 verification)",
                   verified_gd.nodes, verified_gd.relationships)
    print_filter_report(normalized_gd.nodes, normalized_gd.relationships,
                        verified_gd.nodes, verified_gd.relationships,
                        "Layer 3: verification")

    # ============================================================
    # SUMMARY
    # ============================================================
    print(f"\n{'='*70}")
    print("Pipeline 全流程总结 (Bare LangChain Prompt)")
    print(f"{'='*70}")
    print(f"  Step 0 (LLM原始):    {len(result_step0.nodes)} entities, {len(result_step0.relationships)} rels")
    print(f"  Step 1 (strict_mode): {len(kept_nodes)} entities, {len(kept_rels)} rels")
    print(f"  Step 2 (normalize):   {len(normalized_gd.nodes)} entities, {len(normalized_gd.relationships)} rels")
    print(f"  Step 3 (verify):      {len(verified_gd.nodes)} entities, {len(verified_gd.relationships)} rels")

    # ============================================================
    # ROUND 2: With YUNGANG_EXTRACTION_INSTRUCTIONS
    # ============================================================
    from yungang.prompts import YUNGANG_EXTRACTION_INSTRUCTIONS

    print(f"\n\n{'#'*70}")
    print(f"{'#'*70}")
    print(f"###### 第二遍: 使用真实的 YUNGANG_EXTRACTION_INSTRUCTIONS")
    print(f"{'#'*70}")

    # Step 0-Y: LLM Raw Output
    transformer_yg = LLMGraphTransformer(
        llm=llm, allowed_nodes=ALLOWED_NODES, allowed_relationships=ALLOWED_RELS,
        strict_mode=False, ignore_tool_usage=True,
        additional_instructions=YUNGANG_EXTRACTION_INSTRUCTIONS,
    )
    result_yg0 = transformer_yg.process_response(doc)
    print_entities("Step 0-Y: LLM 原始输出 (strict_mode=False, 含云冈 prompt)",
                   result_yg0.nodes, result_yg0.relationships)

    # Step 1-Y: strict_mode
    yg1_nodes = [n for n in result_yg0.nodes if n.type.lower() in lower_allowed]
    yg1_rels = [r for r in result_yg0.relationships
                if r.type.lower() in lower_rels
                and r.source.type.lower() in lower_allowed
                and r.target.type.lower() in lower_allowed]
    print_filter_report(result_yg0.nodes, result_yg0.relationships,
                        yg1_nodes, yg1_rels, "Layer 1-Y: strict_mode")

    # Step 2-Y: normalization
    yg_gd = GraphDocument(nodes=list(yg1_nodes), relationships=list(yg1_rels), source=doc)
    yg_normalized_list = normalize_yungang_graph_documents([yg_gd])
    yg_normalized = yg_normalized_list[0] if yg_normalized_list else yg_gd
    print_entities("Step 2-Y: 归一化后", yg_normalized.nodes, yg_normalized.relationships)
    print_filter_report(yg1_nodes, yg1_rels,
                        yg_normalized.nodes, yg_normalized.relationships,
                        "Layer 2-Y: normalization")

    # Step 3-Y: verification
    yg_verified_list = verify_yungang_graph_documents(yg_normalized_list, model=LLM_MODEL)
    yg_verified = yg_verified_list[0] if yg_verified_list else yg_normalized
    print_entities("Step 3-Y: 关系验证后", yg_verified.nodes, yg_verified.relationships)
    print_filter_report(yg_normalized.nodes, yg_normalized.relationships,
                        yg_verified.nodes, yg_verified.relationships,
                        "Layer 3-Y: verification")

    # COMPARE
    print(f"\n{'='*70}")
    print("两轮对比总结")
    print(f"{'='*70}")
    print(f"  Bare LangChain:   {len(verified_gd.nodes)} entities, {len(verified_gd.relationships)} rels")
    print(f"  云冈 Prompt:      {len(yg_verified.nodes)} entities, {len(yg_verified.relationships)} rels")

    bare_names = {(n.id, n.type) for n in verified_gd.nodes}
    yg_names = {(n.id, n.type) for n in yg_verified.nodes}
    only_bare = bare_names - yg_names
    only_yg = yg_names - bare_names
    both = bare_names & yg_names

    if only_yg:
        print(f"\n  云冈 Prompt 多出的实体 ({len(only_yg)} 个):")
        for nid, ntype in sorted(only_yg):
            print(f"    [{ntype}] {nid}")
    if only_bare:
        print(f"\n  Bare Prompt 多出的实体 ({len(only_bare)} 个):")
        for nid, ntype in sorted(only_bare):
            print(f"    [{ntype}] {nid}")
    print(f"\n  两者共有: {len(both)} 个")


if __name__ == "__main__":
    main()
