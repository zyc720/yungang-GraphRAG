# Ingestion and Graph Baseline Report

## 1. 本阶段目标

本阶段验证当前低配版链路是否能在不改造核心业务逻辑的前提下完成：

`backend/merged_files -> ingestion -> chunk -> embedding -> Generate Graph -> Neo4j 图谱 -> 问答`

本报告基于当前本机运行环境和 Neo4j 数据库状态生成。检查过程中没有修改后端、前端、chunker、embedding、LLM 抽取、Docker 或 `.env` 配置；只新增本报告文件。

## 2. 输入文件清单

`backend/merged_files/` 当前包含 3 个本地输入文件：

| 文件名 | 类型 | 大小 | 备注 |
| --- | --- | ---: | --- |
| `云冈第38窟音乐树图像研究.pdf` | PDF | 约 2556 KB | 已注册，Generate Graph 部分失败 |
| `武周唱晚链接.txt` | TXT | 约 4 KB | 已注册，已完成抽取；内容是链接文本 |
| `第38窟的形制与雕刻艺术_转写.pdf` | PDF | 约 764 KB | 已注册，已完成抽取 |

本次检查没有复制、移动或提交这些真实文件，也没有输出文件全文。

## 3. 当前 ingestion 流程概述

当前项目保留了原 `llm-graph-builder` 的主流程，同时新增了本地项目文件注册入口：

1. 前端上传入口仍在 `frontend/src/utils/FileAPI.ts` 和 `frontend/src/components/Content.tsx`。上传文件会调用后端 `/upload`，后端将文件合并到 `backend/merged_files/` 并创建 `Document` 源节点。
2. 本地项目文件入口在 `backend/score.py` 的 `/local_files/register`。该接口扫描 `backend/merged_files/`，为允许扩展名的文件创建 `Document` 源节点，`fileSource` 为 `local file`。
3. Generate Graph 入口在 `backend/score.py` 的 `/extract`。当 `source_type=local file` 时，调用 `backend/src/main.py` 的 `extract_graph_from_file_local_file`。
4. 本地文件读取在 `backend/src/document_sources/local_file.py`。PDF 使用 `PyMuPDFLoader`，TXT 使用自定义 `ListLoader`；其他格式走 `UnstructuredFileLoader`。
5. chunk 生成在 `backend/src/create_chunks.py` 和 `backend/src/main.py` 的 `get_chunkId_chunkDoc_list`。核心是 `TokenTextSplitter`，按 `token_chunk_size` 和 `chunk_overlap` 切分。
6. Chunk 写入 Neo4j 在 `backend/src/make_relationships.py` 的 `create_relation_between_chunks`。每个 chunk 写入 `Chunk` 节点，并通过 `PART_OF` 指向 `Document`，`Document` 还通过 `FIRST_CHUNK` 指向第一个 chunk，chunk 之间通过 `NEXT_CHUNK` 串联。
7. embedding 在 `backend/src/make_relationships.py` 的 `create_chunk_embeddings` 中生成并写入 `Chunk.embedding`，向量索引由 `create_chunk_vector_index` 创建。
8. LLM 抽取在 `backend/src/llm.py` 和 `backend/src/main.py` 的 `processing_chunks`。系统从 chunk 文本构造 `Document` 对象，调用 `LLMGraphTransformer` 抽取实体和关系，再写入 Neo4j。
9. Chunk 与实体的关联由 `merge_relationship_between_chunk_and_entites` 写入 `Chunk -[:HAS_ENTITY]-> Entity`。
10. 问答入口在 `backend/score.py` 的 `/chat_bot`，核心逻辑在 `backend/src/QA_integration.py`。`graph_vector` 模式会结合图谱和 chunk 向量检索。

当前流程确认：LLM 抽取实体关系是基于生成后的 chunk 文本，而不是直接基于原始 PDF 全文。

## 4. Document / Chunk 生成情况

本次先调用 `/local_files/register` 注册 `merged_files`，随后对 3 个文件执行或检查 Generate Graph 状态。Neo4j 中还存在一个早前测试文件 `test_38cave.txt`，不属于本次 `merged_files` 输入。

| Document | status | total_chunks | processed_chunk | nodeCount | relationshipCount | 说明 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `武周唱晚链接.txt` | Completed | 1 | 1 | 1 | 1 | 链接文本过短，基本没有有效实体 |
| `第38窟的形制与雕刻艺术_转写.pdf` | Completed | 100 | 100 | 478 | 1103 | 完成端到端图谱抽取 |
| `云冈第38窟音乐树图像研究.pdf` | Failed | 100 | 20 | 173 | 350 | 前 20 个 chunk 已写入，后续 LLM 图转换失败 |
| `test_38cave.txt` | Completed | 2 | 2 | 12 | 23 | 早前测试数据，不属于本次输入目录 |

另有一个 `Document` label 节点的 `fileName/status` 等字段为 `NULL`。这更像是 LLM 抽取过程中生成的普通实体被打上了 `Document` 标签，属于标签污染，需要后续清理或约束 schema。

每个文档 chunk 数量与长度：

| Document | chunks | 最短长度 | 最长长度 | 平均长度 |
| --- | ---: | ---: | ---: | ---: |
| `武周唱晚链接.txt` | 1 | 70 | 70 | 70 |
| `第38窟的形制与雕刻艺术_转写.pdf` | 100 | 11 | 59 | 47 |
| `云冈第38窟音乐树图像研究.pdf` | 100 | 25 | 483 | 60 |
| `test_38cave.txt` | 2 | 24 | 46 | 35 |

抽样 chunk 结构：

| Document | position/page | properties | 内容观察 |
| --- | --- | --- | --- |
| `武周唱晚链接.txt` | position 1 / page NULL | `embedding`, `text`, `position`, `length`, `content_offset`, `id`, `fileName` | 只有一个 URL，信息量不足 |
| `第38窟的形制与雕刻艺术_转写.pdf` | positions 1-3 / page 1 | `length`, `content_offset`, `embedding`, `id`, `fileName`, `page_number`, `text`, `position` | 能保留文件名和页码，但 chunk 很碎 |
| `云冈第38窟音乐树图像研究.pdf` | positions 1-3 / page 1 | `length`, `content_offset`, `embedding`, `id`, `fileName`, `page_number`, `text`, `position` | 能保留页码；个别 chunk 边界切在词/字符中间 |

## 5. Chunk 质量评估

当前 chunk 可用于跑通流程，但质量不适合直接作为云冈研究图谱的稳定基线。

主要问题：

1. chunk 明显过短。本次使用 `token_chunk_size=100`，中文 PDF 的平均 chunk 长度只有 47-60 个字符，导致语义上下文不足。
2. chunk 边界可能切开词或句子，甚至出现字符边界异常显示。这会增加实体碎片化风险。
3. PDF chunk 能保留 `page_number`、`fileName`、`position`、`content_offset`，但没有保留更细的 `source_file`、`evidence_text`、`wall`、`zone`、`level`、`spatial_path`、`bbox`、`image_refs`、`crop_path`、`confidence` 等研究型 metadata。
4. TXT 文件没有页码；本次 TXT 只是链接，不能提供有效知识图谱内容。
5. 当前非 Neo4j 用户会受到 `MAX_TOKEN_CHUNK_SIZE / token_chunk_size` 的 chunk 数量上限影响。本次两个 PDF 都被限制为 100 个 chunk，可能只覆盖文档前部，导致后文内容未进入图谱。
6. 对“壁面-区域-佛龛-造像”的层级关系而言，当前 chunk 太碎且缺少结构化 metadata，容易丢失跨句、跨段的层级关系。

结论：chunk 节点可用，embedding 可写入，但 chunk 策略和 metadata 不足以支撑后续严肃的多层级 GraphRAG。

## 6. Neo4j 图谱统计

最终数据库总体统计：

| 指标 | 数量 |
| --- | ---: |
| `Document` label 节点 | 5 |
| `Chunk` 节点 | 203 |
| `__Entity__` 节点 | 441 |
| 关系总数 | 1477 |

注意：`Document` label 节点 5 个中，1 个为 `fileName=NULL` 的疑似 LLM 实体污染节点；真实源文档节点为 4 个，其中本次 `merged_files` 对应 3 个。

主要节点 label：

| labels | count |
| --- | ---: |
| `Chunk` | 203 |
| `__Entity__, Characteristic` | 49 |
| `__Entity__, Person` | 29 |
| `__Entity__, Location` | 28 |
| `__Entity__, Instrument` | 19 |
| `__Entity__, Cave` | 18 |
| `__Entity__, Statue` | 15 |
| `__Entity__, Structure` | 14 |
| `__Entity__, Niche` | 8 |
| `__Entity__, Wall` | 6 |
| `Document` | 4 |

主要关系 type：

| relationship_type | count |
| --- | ---: |
| `HAS_ENTITY` | 606 |
| `PART_OF` | 254 |
| `NEXT_CHUNK` | 199 |
| `HAS_CHARACTERISTIC` | 43 |
| `LOCATED_IN` | 22 |
| `CONTAINS` | 18 |
| `HAS_CARVING` | 16 |
| `DEPICTS` | 14 |
| `LOCATED_AT` | 13 |
| `IS_A` | 13 |
| `HAS_FEATURE` | 11 |

关系类型存在明显发散：既有英文关系，也有中文关系如 `包含`、`用于`。这说明通用抽取没有稳定 schema 约束。

## 7. 关键实体检查

关键实体命中情况：

| 目标实体 | 命中情况 |
| --- | --- |
| 第38窟 | 命中，但有 `第38窟`、`第38 窟`、`云冈第38窟`、`云冈石窟第38窟` 等变体 |
| 云冈石窟 | 命中，但也出现 `云冈`、机构名等扩展实体 |
| 北壁 | 命中，包括 `北壁`、`北壁圆拱龛` |
| 南壁 | 命中 |
| 东壁 | 命中，但有 `东壁正中`、`第38 窟东壁`、`东壁龛` 等碎片 |
| 西壁 | 命中，但有 `东、西壁`、`西壁正中`、`第38窟西壁` 等变体 |
| 窟顶 | 命中，但 `窟` 被错误地作为过泛实体参与匹配 |
| 佛龛 | 命中，但 `佛龛`、`龛`、`佛` 混杂 |
| 造像 | 命中，但也抽出较长铭记片段 |
| 飞天 | 命中 |
| 供养人 | 命中，但有 `男女供养人`、`女供养人`、`养人` 等碎片 |
| 音乐树 | 命中，包括 `音乐树图像`、`音乐树图像研究` |
| 藻井 | 命中，包括 `方格平棊藻井`、`平棋藻井` |
| 弥勒菩萨 | 命中，但被拆成 `弥勒菩萨`、`勒菩萨`、`菩萨`、`萨` 等 |
| 思惟菩萨 | 部分命中，主要被泛化成 `菩萨` |
| 主尊 | 未命中 |
| 胁侍 | 未命中 |
| 涅槃图 | 未命中 |
| 幢倒伎乐图 | 未命中 |
| 佛本行故事 | 未稳定命中，仅有过泛 `佛` |
| 三道宝阶 | 未命中 |

结论：通用流程能抽出若干云冈核心词，但实体规范化不足，专名和层级实体需要下一阶段的云冈 schema / prompt / 后处理约束。

## 8. 关系质量检查

正向样本：

1. `云冈石窟第38窟 -CONTAINS-> 释迦牟尼佛`
2. `北壁 -HAS_PART-> 佛龛`
3. `第38窟 -PART_OF-> 云冈`
4. `佛龛 -CONTAINS-> 释迦`
5. `第38窟 -HAS_CHARACTERISTIC-> 方格平棊藻井`

问题样本：

1. `南壁 -PART_OF-> 第38窟西壁`，方向和归属明显不可靠。
2. `窟` 被抽成过泛实体，并连接大量特征，导致语义中心偏移。
3. `弥勒菩萨` 被拆成 `勒菩萨`、`菩萨`、`弥`、`萨` 等碎片实体。
4. `佛龛`、`龛`、`佛` 之间没有稳定归一。
5. 关系类型过多且中英文混用，后续检索难以稳定依赖。
6. 大型 PDF 在 20/100 chunks 后失败，但前 20 个 chunk 的实体关系已经写入，存在“失败文档部分入库”的状态管理风险。

结论：当前图谱可以作为“能生成”的基线，但还不能作为可靠研究图谱。

## 9. 问答基线测试

问答模式使用 `graph_vector`，文档范围主要选择 `第38窟的形制与雕刻艺术_转写.pdf`。系统均能返回回答，但来源字段表现较弱：响应 `info.sources` 为 `[""]`，`nodedetails.chunkdetails` 能返回 chunk id 和相似度分数，但没有直接给出用户友好的文件名、页码和证据文本。

| 问题 | 回答摘要 | 证据/来源表现 | 质量判断 |
| --- | --- | --- | --- |
| 第38窟的基本形制是什么？ | 回答为二壁重龛式窟、南向券形门、装饰纹样和方格平棊藻井等 | 能检索到 chunk，但 source 字段为空 | 基本可用，但需人工核验 |
| 第38窟北壁主要表现什么内容？ | 回答释迦和多宝并坐像、圆拱华绳龛 | 能返回 chunk id | 较接近，但证据展示不足 |
| 第38窟南壁有哪些佛本行故事？ | 回答提到“雕鹫怖阿难入定因缘”等 | 能返回 chunk id | 需要核验；回答较依赖局部检索 |
| 第38窟东壁主要有哪些造像或题材？ | 回答混入三世佛、飞天、乐器等内容 | 能返回 chunk id | 有混入其他语境的风险 |
| 第38窟窟顶藻井有什么内容？ | 回答方格平棊藻井和装饰纹样 | 能返回 chunk id | 概括可用，但信息偏浅 |

额外观察：当前学校本地模型会在回答中输出 `<think>...</think>` 内容，前端若直接展示会影响用户体验。该问题不属于本阶段修改范围，但后续需要在模型配置、prompt 或响应清洗层处理。

## 10. 主要问题

1. `第38窟的形制与雕刻艺术_转写.pdf` 可以完成端到端流程，但经 nginx `/api/extract` 调用时会在约 60 秒超时；后端仍会继续处理并最终完成。
2. `云冈第38窟音乐树图像研究.pdf` 在 `processed_chunk=20/100` 后失败，错误为 `Graph transformation failed: 'list' object has no attribute 'get'`。这可能与本地 OpenAI-compatible 模型返回结构、LangChain 图转换器兼容性或某批 chunk 内容有关。
3. chunk 太短，语义上下文不足，实体和关系碎片化严重。
4. 当前最多处理 100 个 chunk，长文献可能只抽取前部内容，导致覆盖不完整。
5. chunk metadata 只保留了基础来源信息，缺少云冈研究需要的空间层级、证据文本和图像引用。
6. 实体 label 和关系 type 未受 schema 约束，出现中英文混用、过泛 label、重复实体和错误关系。
7. 问答能跑通，但来源展示不够，无法直接满足研究证据追溯需求。
8. 失败文档已有部分图谱写入，重试前需要明确是从头删除重跑，还是从上次进度续跑。

## 11. 是否需要云冈专用 schema / prompt

需要。

当前通用抽图流程已经证明基础链路可运行，但不足以支撑“云冈第38窟多层级 GraphRAG”的研究目标。下一阶段至少需要引入云冈专用 schema 和 prompt，约束实体类型、关系类型和命名规范。

建议优先约束以下层级：

1. 洞窟层级：`Cave`
2. 空间层级：`Wall`、`Ceiling`、`Zone`
3. 建筑/龛层级：`Niche`、`ArchitecturalElement`
4. 造像层级：`Statue`、`Buddha`、`Bodhisattva`、`Attendant`
5. 图像题材层级：`Theme`、`JatakaOrBuddhaStory`、`Motif`
6. 证据层级：`Document`、`Chunk`、后续可新增 `Evidence`
7. 图像证据层级：后续可新增 `ImageRegion` 或 `Crop`

建议优先约束以下关系：

1. `PART_OF`
2. `CONTAINS`
3. `LOCATED_ON`
4. `LOCATED_IN`
5. `DEPICTS`
6. `HAS_MOTIF`
7. `HAS_EVIDENCE`
8. `MENTIONED_IN`

## 12. 下一阶段建议

最小可行下一步：

1. 不改动原上传流程，先新增云冈 preset 文档和 schema 配置，明确允许节点、允许关系、命名规范和同义词归一规则。
2. 调整基线测试参数，把 `token_chunk_size` 提高到更适合中文文献的范围；在大纲切块生效后保持 `chunks_to_combine=1`，让每次 LLM 抽取对应一个完整语义 chunk。
3. 为 `merged_files` 本地文件建立“从头重跑”的安全流程，避免失败文档部分入库后污染统计。
4. 针对 `云冈第38窟音乐树图像研究.pdf` 的失败批次定位是哪一批 chunk 导致 LLM GraphTransformer 返回结构异常。
5. 后续实现 parser adapter 时，把旧 parser 的 `page`、`evidence_text`、`spatial_path`、`image_refs` 等字段映射到 chunk metadata 或新增 `Evidence` 节点。
6. 为问答结果增加证据展示：文件名、页码、chunk 摘要、相关实体和关系路径。
7. 在前端或后端清洗学校模型返回中的 `<think>` 标签，避免展示推理过程。

后续可交给 Codex 实现的任务清单：

1. 设计 `backend/yungang` 下的云冈 schema/prompt baseline。
2. 新增云冈 preset 到前端高级选项，保留手动 Generate Graph。
3. 增加一个仅用于开发的重置指定 Document 图谱脚本，避免失败重跑污染。
4. 写 parser adapter，把旧项目结构化 chunk 转为当前项目可导入的预切分 chunk。
5. 扩展 chunk metadata 或新增 `Evidence` 节点，保留页码、空间路径和图像引用。
6. 增加问答证据回显，让回答能返回文件名、页码和 chunk 证据。
