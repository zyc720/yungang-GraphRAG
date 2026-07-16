"""Test new naming-convention prompt on North Wall chunk.

Usage: docker exec backend python /code/scripts/yungang/test_new_prompt.py
"""
from __future__ import annotations
import logging, os, sys
sys.path.insert(0, '/code')
from langchain_openai import ChatOpenAI
from langchain_experimental.graph_transformers import LLMGraphTransformer
from langchain_core.documents import Document
from langchain_community.graphs.graph_document import GraphDocument
import importlib
import yungang.prompts
importlib.reload(yungang.prompts)
from yungang.prompts import YUNGANG_EXTRACTION_INSTRUCTIONS
from yungang.normalization import normalize_yungang_graph_documents
from yungang.relation_verification import verify_yungang_graph_documents
import httpx

logging.basicConfig(level=logging.WARNING)

ALLOWED_NODES = ['洞窟','壁面','窟顶','区域层级','佛龛','造像对象','题材故事','乐器','历史人物','时代','文献来源']
ALLOWED_RELS = ['属于','位于','包含','雕刻有','表现题材','题材包含对象','相邻','对称','手持','伴奏','依据文献']

_cfg = os.getenv('LLM_MODEL_CONFIG_DEEPSEEK_CHAT', '')
if _cfg:
    _p = [x.strip() for x in _cfg.split(',')]
    model, url, key = _p[0], _p[1], _p[2]
else:
    model = 'DeepSeek-R1-Distill-Llama-70B'
    url = 'https://10.131.0.199/dockerService/vllm-jhadmin-e7e341b2-21e0-4799-a18f-36e4872e228a/v1'
    key = '2ec9b5890304428a96fc3f0e892cda76'

chunk = open('/code/scripts/yungang/trace_full_pipeline.py').read()
chunk = chunk.split('CHUNK = """')[1].split('"""')[0]

llm = ChatOpenAI(api_key=key, base_url=url, model=model, temperature=0,
                 http_client=httpx.Client(verify=False),
                 http_async_client=httpx.AsyncClient(verify=False))

transformer = LLMGraphTransformer(
    llm=llm, allowed_nodes=ALLOWED_NODES, allowed_relationships=ALLOWED_RELS,
    strict_mode=False, ignore_tool_usage=True,
    additional_instructions=YUNGANG_EXTRACTION_INSTRUCTIONS,
)

result = transformer.process_response(Document(page_content=chunk))

lower_allowed = [t.lower() for t in ALLOWED_NODES]
lower_rels = [r.lower() for r in ALLOWED_RELS]
step1_nodes = [n for n in result.nodes if n.type.lower() in lower_allowed]
step1_rels = [r for r in result.relationships if r.type.lower() in lower_rels and r.source.type.lower() in lower_allowed and r.target.type.lower() in lower_allowed]

gd = GraphDocument(nodes=list(step1_nodes), relationships=list(step1_rels), source=Document(page_content=chunk))
gd_norm = normalize_yungang_graph_documents([gd])[0]

def write_result(filename, title, nodes, relationships):
    with open('/code/scripts/yungang/' + filename, 'w') as f:
        f.write(f'{title} ({len(nodes)} 实体, {len(relationships)} 关系)\n')
        f.write('='*60 + '\n\n【实体】\n')
        for n in sorted(nodes, key=lambda x: (x.type, x.id)):
            f.write(f'  [{n.type}] {n.id}\n')
        f.write('\n【关系】\n')
        for r in relationships:
            f.write(f'  [{r.source.type}] {r.source.id}\n')
            f.write(f'    --{r.type}-->\n')
            f.write(f'  [{r.target.type}] {r.target.id}\n\n')

write_result('new_prompt_step0_raw.txt', '新Prompt Step0 LLM原始输出', result.nodes, result.relationships)
write_result('new_prompt_step2_normalized.txt', '新Prompt Step2 归一化后', gd_norm.nodes, gd_norm.relationships)

# Check: any entity name still has unwanted wall prefix?
violations = []
for n in gd_norm.nodes:
    if n.type in {'佛龛', '造像对象', '题材故事'}:
        for prefix in ['北壁', '南壁', '东壁', '西壁', '第38窟_']:
            if n.id.startswith(prefix) and n.id not in {'第38窟_北壁','第38窟_南壁','第38窟_东壁','第38窟_西壁'}:
                violations.append(f'  ⚠️ [{n.type}] {n.id} (含空间前缀 "{prefix}")')
                break

with open('/code/scripts/yungang/new_prompt_check.txt', 'w') as f:
    f.write('新Prompt 命名规范检查\n')
    f.write('='*60 + '\n')
    if violations:
        f.write(f'\n发现 {len(violations)} 个违规:\n')
        for v in violations:
            f.write(v + '\n')
    else:
        f.write('\n✅ 所有佛龛/造像对象/题材故事名称均不含壁面/层级前缀\n')

    # Check if every niche/image_object has 位于 relationship
    entities_need_located = [(n.id, n.type) for n in gd_norm.nodes if n.type in {'佛龛', '造像对象'}]
    entities_with_located = set()
    for r in gd_norm.relationships:
        if r.type == '位于' and r.source.type in {'佛龛', '造像对象'}:
            entities_with_located.add((r.source.id, r.source.type))

    missing_located = [(nid, nt) for nid, nt in entities_need_located if (nid, nt) not in entities_with_located]
    if missing_located:
        f.write(f'\n以下 {len(missing_located)} 个实体缺少"位于"关系:\n')
        for nid, nt in missing_located:
            f.write(f'  ❌ [{nt}] {nid}\n')
    else:
        f.write('\n✅ 所有佛龛/造像对象都有"位于"关系\n')

print(f'Done. Files saved to /code/scripts/yungang/new_prompt_*')
print(f'Step0: {len(result.nodes)}e/{len(result.relationships)}r')
print(f'Step2: {len(gd_norm.nodes)}e/{len(gd_norm.relationships)}r')
if violations:
    print(f'Prefix violations: {len(violations)}')
else:
    print('Prefix violations: 0 ✅')
