# 工作日志

## 2026-06-30 阶段 4：云冈第38窟专用图谱抽取优化

### 阶段目标

在保留原 `llm-graph-builder` 主流程的前提下，接入并优化云冈第38窟专用知识图谱抽取能力，使 `Generate Graph` 可以通过 `preset=yungang38` 使用云冈专用 schema 和 prompt。

当前阶段重点不是手工构造图谱，而是让 LLM 基于 chunk 自动抽取更符合云冈研究需求的节点和关系，并保证抽取结果可以稳定进入 Neo4j。

### 已完成内容

#### 4.1 解除 20 chunk 限制

- 已移除 `backend/src/create_chunks.py` 中的非 Neo4j 用户 chunk 截断逻辑。
- 原逻辑会根据 `MAX_TOKEN_CHUNK_SIZE / token_chunk_size` 限制可创建 chunk 数，导致本地用户只处理前 20 个 chunk。
- 现在后端处理文件时会保留全部生成的 chunk。
- `backend/src/main.py` 中的 `UPDATE_GRAPH_CHUNKS_PROCESSED=20` 仍保留为批处理大小，不再表示总数限制。
- 因此，如果文档生成 36 个 chunk，后续 LLM 图谱抽取会按批次处理全部 chunk，例如 `20 + 16`。

验证情况：

- 已重启后端。
- 后端健康检查通过。
- 已确认代码中不再存在 `Non Neo4j user - limiting chunks` 的截断日志。
- AST 语法检查通过。

#### 4.2 收紧 LLM JSON 输出格式

- 已根据当前 LangChain `LLMGraphTransformer` 对 DeepSeek / OpenAI-compatible 模型的解析方式，调整 `yungang38` prompt。
- 当前 DeepSeek 会走 LangChain 的非结构化解析分支，该分支期望 LLM 输出 JSON 数组。
- 每个 JSON 对象应表示一条关系，并包含以下字段：
  - `head`
  - `head_type`
  - `relation`
  - `tail`
  - `tail_type`
- 已将原先容易导致解析不稳定的 `entities / relations` 输出结构，改为 LangChain 当前解析器更容易处理的关系数组结构。
- 已要求 LLM 不输出 Markdown、解释文字、思考过程、代码块或额外字段。
- 已要求没有可靠关系时输出空数组 `[]`。

相关修改：

- `backend/yungang/prompts.py`
  - 收紧 `yungang38` 抽取 prompt。
  - 明确输出格式必须适配 LangChain 非结构化解析器。
  - 暂时不要求输出 `evidence_text`、`confidence`、`description`、`aliases` 等额外字段，优先保证结果可解析、可落库。

- `backend/score.py`
  - 使用 `preset=yungang38` 时，自动注入云冈 allowed nodes。
  - 使用 `preset=yungang38` 时，自动注入云冈 allowed relationships。

- `backend/src/llm.py`
  - 兼容 `allowedRelationship` 为单纯关系类型列表的情况。
  - 原先主要支持三元组格式，现在也支持 `CONTAINS,DEPICTS,HAS_FEATURE` 这类关系类型列表。
  - 保留 JSON 花括号，不再把 prompt 示例中的 `{}` 替换为 `[]`。

验证情况：

- AST 语法检查通过：
  - `backend/yungang/prompts.py`
  - `backend/score.py`
  - `backend/src/llm.py`
- 已重启后端。
- 后端健康检查通过。
- 已验证 sanitizer 不再破坏 JSON 花括号。
- 已验证 `yungang38` preset 能提供 allowed nodes、allowed relationships 和新 prompt。

### 当前阶段已验证的基线结果

此前已使用 `preset=yungang38` 对 `第38窟的形制与雕刻艺术_转写.pdf` 完成一次图谱生成。

旧结果统计：

- 状态：`Completed`
- Chunk 节点：36
- 实际处理 chunk：20
- 实体节点：247
- 实体间关系：287
- 总节点：283
- 总关系：686
- 处理时间：约 638 秒
- token 使用：295713

该结果说明阶段 4 的接入链路已经跑通，但由于当时还存在 20 chunk 限制，因此该图谱不是全文 chunk 的完整抽取结果。

### 当前尚未完成的问题

#### 4.3 实体类别与别名归一化

已完成后端归一化基线。

新增文件：

- `backend/yungang/normalization.py`

接入位置：

- `backend/src/main.py`
  - 在 LLM 生成 `GraphDocument` 后；
  - 在写入 Neo4j 前；
  - 在 `handle_backticks_nodes_relationship_id_type()` 清理之后；
  - 仅当当前抽取使用云冈节点集合时启用。

已实现能力：

- 统一第38窟别名：
  - `38窟`
  - `第三十八窟`
  - `云冈第38窟`
  - `云冈石窟第38窟`
  - 统一为 `第38窟`

- 统一壁面实体：
  - `北壁` -> `第38窟_北壁`
  - `南壁` -> `第38窟_南壁`
  - `东壁` -> `第38窟_东壁`
  - `西壁` -> `第38窟_西壁`
  - `窟顶` / `顶壁` -> `第38窟_窟顶`

- 修正常见 OCR / 异体问题：
  - `北璧` -> `北壁`
  - `南璧` -> `南壁`
  - `东璧` -> `东壁`
  - `西璧` -> `西壁`
  - `涅架` -> `涅槃`
  - `释迎` -> `释迦`

- 实体类别归一化：
  - `cave` / `grotto` / `洞窟` -> `Cave`
  - `wall` / `ceiling` / `壁面` / `窟顶` -> `Wall`
  - `location` / `position` / `area` / `layer` -> `Zone`
  - `niche` / `龛` / `佛龛` -> `Niche`
  - `figure` / `buddha` / `bodhisattva` / `造像` / `佛` / `菩萨` -> `Statue`
  - `theme` / `subject` / `narrative` / `故事` / `题材` -> `Story`
  - `decoration` / `pattern` / `feature` / `characteristic` / `instrument` -> `Ornament`
  - `evidence` / `source` / `chunk` -> `Evidence`

- 关系类型基础归一化：
  - `includes` / `has_part` / `has_niche` / `has_statue` -> `CONTAINS`
  - `belongs_to` / `is_located_in` -> `LOCATED_IN`
  - `represents` / `shows` -> `DEPICTS`
  - `has_characteristic` / `features` / `uses` / `has_carving` -> `HAS_FEATURE`
  - 未能归一化到云冈允许关系集合的关系会被丢弃，避免写入脏关系类型。

- 去重处理：
  - 在每个 `GraphDocument` 内按 `(node.id, node.type)` 去重节点。
  - 按 `(source.id, source.type, relation, target.id, target.type)` 去重关系。
  - 丢弃 self-loop 关系。

相关修改：

- `backend/src/llm.py`
  - 对 `yungang38` 关闭 LangChain 自带 strict filter。
  - 原因：LangChain strict filter 会在归一化之前丢弃 `location`、`figure` 等可归一化类别。
  - 现在由 `backend/yungang/normalization.py` 在写库前统一映射和过滤。

验证情况：

- AST 语法检查通过：
  - `backend/yungang/normalization.py`
  - `backend/src/main.py`
  - `backend/src/llm.py`
- 已用小样例验证：
  - `云冈石窟第三十八窟` -> `第38窟`
  - `北壁` -> `第38窟_北壁`
  - `location + 第38窟_北壁` -> `Wall`
  - `figure + 弥勒菩萨` -> `Statue`
  - `includes` -> `CONTAINS`
- 已重启后端。
后端健康检查通过。

#### 4.4 关系类型压缩

尚未完成。

虽然 `yungang38` preset 已注入 allowed relationships，但还需要通过重新抽取验证是否能有效减少关系类型发散。

目标关系类型应收敛到少量核心关系，例如：

- `CONTAINS`
- `LOCATED_IN`
- `SPATIAL_RELATION`
- `DEPICTS`
- `HAS_FEATURE`
- `HAS_ROLE`
- `CLASSIFIED_AS`
- `SUPPORTED_BY`
- `RELATED_TO`

#### 4.5 重新跑完整 PDF 对比图谱质量

尚未完成。

需要在 4.1 和 4.2 修改后，重新对 `第38窟的形制与雕刻艺术_转写.pdf` 执行从头 Generate Graph，验证：

- 是否全部 36 个 chunk 都参与 LLM 抽取；
- 是否仍有 chunk group 被跳过；
- 实体重复是否减少；
- 关系类型是否收敛；
- 总节点和总关系数量是否更合理；
- 问答是否能覆盖文档后半部分内容。

### 风险和注意事项

- 全量 chunk 进入 LLM 后，耗时和 token 消耗会明显增加。
- 当前 DeepSeek / 学校模型仍可能输出不完全符合 JSON 约束的内容。
- 4.2 只解决“更容易被 LangChain 解析并落库”的问题，不直接解决实体重复和关系过多。
- 实体别名归一化和关系压缩需要后续单独实现。

### 下一步建议

1. 删除或清理旧图谱结果，避免新旧抽取结果混在一起。
2. 使用 `preset=yungang38` 重新从头生成 `第38窟的形制与雕刻艺术_转写.pdf` 的图谱。
3. 对比新旧结果：
   - chunk 覆盖数；
   - entityNodeCount；
   - relationship type 分布；
   - 重复实体情况；
   - 问答覆盖情况。
4. 进入 4.3：实现实体别名归一化。
5. 进入 4.4：实现关系类型压缩和中文 displayName。
