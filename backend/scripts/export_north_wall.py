from langchain_neo4j import Neo4jGraph
from dotenv import load_dotenv
import os
from collections import defaultdict

load_dotenv('/code/.env')
graph = Neo4jGraph(
    url=os.getenv('NEO4J_URI'),
    username=os.getenv('NEO4J_USERNAME'),
    password=os.getenv('NEO4J_PASSWORD'),
)

doc_name = '第38窟的形制与雕刻艺术_转写.pdf'

# 收集转写文档的所有实体ID
entity_ids = set()
rows_raw = graph.query(
    '''
  MATCH (d:Document {fileName: $doc_name})<-[:PART_OF]-(c:Chunk)-[:HAS_ENTITY]->(n:__Entity__)
  UNWIND labels(n) AS lbl
  WITH n, lbl WHERE lbl <> "__Entity__"
  RETURN DISTINCT n.id as id, lbl as type
''',
    {'doc_name': doc_name},
)
# Group by id, picking the most specific label
id_type = {}
for row in rows_raw:
    eid = row['id']
    lbl = row['type']
    if eid not in id_type:
        id_type[eid] = lbl
    elif lbl != '造像对象' and id_type[eid] == '造像对象':
        id_type[eid] = lbl  # prefer more specific over generic
rows = [{'id': k, 'type': v} for k, v in id_type.items()]
for row in rows:
    entity_ids.add(row['id'])

# 过滤北壁相关
keywords = ['北壁','涅槃','幢倒','乘象','踰城','供养','释迦','多宝','罗睺罗','圆拱华绳','飞天伎乐','华绳']
north_entities = []
for row in rows:
    eid = row['id']
    if any(kw in eid for kw in keywords):
        north_entities.append((eid, row['type']))
north_entities.sort(key=lambda x: (x[1], x[0]))

# 关系：两端都在 entity_ids 中
rels = graph.query(
    '''
  MATCH (a:__Entity__)-[r]->(b:__Entity__)
  WHERE a.id IN $eids AND b.id IN $eids
  RETURN a.id as head, type(r) as rel, b.id as tail
  ORDER BY head, rel
''',
    {'eids': list(entity_ids)},
)

north_rels = [
    (row['head'], row['rel'], row['tail'])
    for row in rels
    if any(kw in row['head'] or kw in row['tail'] for kw in keywords)
]

# 输出
lines = []
lines.append('=' * 72)
lines.append('第38窟北壁 — 提取实体与关系')
lines.append(f'源文档: {doc_name}')
lines.append('=' * 72)
lines.append('')

type_order = ['壁面','洞窟','窟顶','区域层级','佛龛','造像对象','题材故事','乐器','历史人物','时代','文献来源']
by_type = defaultdict(list)
for eid, etype in north_entities:
    by_type[etype].append(eid)

lines.append('【实体】')
lines.append('')
for t in type_order:
    if t in by_type:
        for eid in by_type[t]:
            lines.append(f'  [{t}] {eid}')
lines.append('')

lines.append('【关系】')
lines.append('')
for head, rel, tail in north_rels:
    lines.append(f'  {head} -[{rel}]-> {tail}')

lines.append('')
lines.append(f'实体总数: {len(north_entities)}')
lines.append(f'关系总数: {len(north_rels)}')

output = '\n'.join(lines)
print(output)

with open('/code/yungang/north_wall_extracted.txt', 'w', encoding='utf-8') as f:
    f.write(output)
print()
print('Written to: backend/yungang/north_wall_extracted.txt')
