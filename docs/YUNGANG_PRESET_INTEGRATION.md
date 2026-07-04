# Yungang Preset Integration

## 1. 为什么阶段4不是手工建图

阶段4的目标不是把学生人工整理的三元组写死进系统，而是定义一套“抽取框架”。LLM 仍然只根据当前 chunk 的原文证据自动抽取实体和关系。

因此，代码中只预置第38窟的规范空间种子节点：

- 第38窟
- 第38窟_北壁
- 第38窟_南壁
- 第38窟_东壁
- 第38窟_西壁
- 第38窟_窟顶

其他佛龛、造像、故事、纹样、区域都必须由 chunk 文本触发后再抽取。

## 2. 节点 Schema

`yungang38` preset 使用描述式节点 schema，节点类型为英文 label：

| Label | 中文 | 用途 |
| --- | --- | --- |
| `Cave` | 洞窟 | 第38窟整体 |
| `Wall` | 壁面 | 北壁、南壁、东壁、西壁、窟顶 |
| `Zone` | 区域/层位 | 壁面内局部、上层、下层、正中、龛楣等 |
| `Niche` | 佛龛 | 圆拱龛、屋形龛、盝形龛等 |
| `Statue` | 造像 | 佛、菩萨、飞天、供养人、力士、地神等 |
| `Story` | 故事/题材 | 佛传、因缘故事、净土题材等 |
| `Ornament` | 装饰/纹样 | 藻井、音乐树、莲花、宝帐纹等 |
| `Evidence` | 文献证据 | chunk、页码、原文依据 |

每个节点类型在 `backend/yungang/schema.py` 中包含定义、例子和不应抽取的情况。

## 3. 关系归并

阶段4不枚举大量中文关系词，而是把关系归并为少量稳定关系族：

| Relation | 含义 |
| --- | --- |
| `CONTAINS` | 组成/包含 |
| `LOCATED_IN` | 位置归属 |
| `SPATIAL_RELATION` | 空间方位 |
| `DEPICTS` | 图像表现/题材表现 |
| `HAS_FEATURE` | 形制、姿态、服饰、纹饰、功能特征 |
| `HAS_ROLE` | 主尊、胁侍、供养人、力士、飞天等角色 |
| `CLASSIFIED_AS` | 类型、风格、时期、题材类别 |
| `SUPPORTED_BY` | 文献证据支持 |
| `RELATED_TO` | 明确但暂不能归类的弱关联 |

每个关系族都有方向规则和启发式判断问题，写在 `backend/yungang/schema.py`。

## 4. `relation` 和 `relation_mention`

`relation` 是系统归一化后的关系族，例如 `CONTAINS`。

`relation_mention` 是原文里触发这个关系判断的表达，例如“北壁正中雕一圆拱华绳龛”中的“正中雕”。

这样可以同时控制关系类型爆炸，又保留原文细节，后续还可以根据 `relation_mention` 再细分关系。

## 5. Preset 区别

`default`：

- 不注入云冈 schema；
- 不注入云冈 prompt；
- 保持原 `llm-graph-builder` 行为。

`yungang38`：

- 使用云冈节点类型；
- 使用云冈关系族说明；
- 使用云冈中文抽取 prompt；
- 强调证据、关系方向、名称归一化和严格 JSON 输出。

## 6. 在 Generate Graph 中选择 Preset

前端 Generate Graph 区域增加了：

```text
Graph Preset:
- Default
- Yungang38
```

选择 `Default` 时保持原流程。选择 `Yungang38` 时，前端会向 `/extract` 传：

```json
{
  "preset": "yungang38"
}
```

## 7. 运行 Default 抽取

API 示例：

```bash
curl -X POST http://localhost:8000/extract \
  -F 'model=deepseek_chat' \
  -F 'source_type=project file' \
  -F 'file_name=第38窟的形制与雕刻艺术_转写.pdf' \
  -F 'preset=default' \
  -F 'token_chunk_size=100' \
  -F 'chunk_overlap=20' \
  -F 'chunks_to_combine=1' \
  -F 'embedding_provider=sentence-transformer' \
  -F 'embedding_model=all-MiniLM-L6-v2'
```

## 8. 运行 Yungang38 抽取

API 示例：

```bash
curl -X POST http://localhost:8000/extract \
  -F 'model=deepseek_chat' \
  -F 'source_type=project file' \
  -F 'file_name=第38窟的形制与雕刻艺术_转写.pdf' \
  -F 'preset=yungang38' \
  -F 'token_chunk_size=100' \
  -F 'chunk_overlap=20' \
  -F 'chunks_to_combine=1' \
  -F 'embedding_provider=sentence-transformer' \
  -F 'embedding_model=all-MiniLM-L6-v2'
```

## 9. Neo4j 对比

节点 label 分布：

```cypher
MATCH (n)
RETURN labels(n) AS labels, count(*) AS count
ORDER BY count DESC;
```

关系类型分布：

```cypher
MATCH ()-[r]->()
RETURN type(r) AS rel, count(*) AS count
ORDER BY count DESC;
```

检查关键实体：

```cypher
MATCH (e:__Entity__)
WHERE e.id CONTAINS "第38窟"
   OR e.id CONTAINS "北壁"
   OR e.id CONTAINS "佛龛"
   OR e.id CONTAINS "飞天"
RETURN labels(e) AS labels, e.id AS id
LIMIT 100;
```

检查层级关系：

```cypher
MATCH (a)-[r]->(b)
WHERE type(r) IN ["CONTAINS", "LOCATED_IN", "SPATIAL_RELATION", "DEPICTS", "HAS_FEATURE"]
RETURN labels(a), a.id, type(r), labels(b), b.id
LIMIT 100;
```

## 10. 稳定性指标

对比 `default` 与 `yungang38` 时建议记录：

- 关键实体覆盖率；
- 重复实体数量；
- 非法关系数量；
- 层级关系完整性；
- 证据绑定率；
- 关系方向错误数量。

如果 `yungang38` 更稳定，应该看到：

- `Cave / Wall / Zone / Niche / Statue / Story / Ornament / Evidence` 等 label 更集中；
- `CONTAINS / LOCATED_IN / DEPICTS / HAS_FEATURE` 等关系族更稳定；
- `第38窟`、`第38窟_北壁` 等规范节点重复更少；
- 关系方向更符合空间层级；
- 回答问题时更容易追溯到 chunk 证据。
