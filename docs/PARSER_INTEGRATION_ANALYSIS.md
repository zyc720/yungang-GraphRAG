# Parser Integration Analysis

本文分析两个本地项目之间的衔接方式：

- 旧项目：`/home/haoyue/Projects/yungang38_attribute_completion`
- 新项目：`/home/haoyue/Projects/yungang-mm-graphrag`

本报告只描述接口、字段、流程和建议，不复制旧项目真实 PDF、图片、Excel、环境变量或 API key。

## 1. 旧项目 Parser 输出结构总结

### 1.1 项目入口和主要模块

旧项目的命令入口是：

- `main.py`

PDF parser 入口命令为：

```bash
python main.py parse-pdfs \
  --input-dir data/input_pdfs \
  --output outputs/pdf_parse_result.xlsx \
  --jsonl outputs/pdf_chunks.jsonl \
  --image-dir outputs/pdf_page_images \
  --term-image-dir outputs/term_images \
  --image-block-dir outputs/pdf_image_blocks
```

对应实现文件为：

- `src/pdf_parser.py`
- 入口函数：`parse_pdfs(...)`

旧项目后续证据和图像关联模块包括：

- `src/term_linker.py`
- `src/evidence_linker.py`
- `src/final_table_builder.py`
- `src/final_attribute_enhancer.py`
- `src/quality_checker.py`

### 1.2 关键输出文件

旧项目 `outputs/` 中与新项目衔接最相关的文件包括：

- `outputs/pdf_chunks.jsonl`
- `outputs/pdf_parse_result.xlsx`
- `outputs/evidence_linkage.xlsx`
- `outputs/final_annotation_tasks.xlsx`
- `outputs/final_annotation_tasks_enhanced.xlsx`

与图像证据相关的目录包括：

- `outputs/pdf_page_images/`
- `outputs/pdf_image_blocks/`
- `outputs/term_images/`

这些输出包含真实研究资料派生内容，不应复制进新项目仓库，也不应提交。

### 1.3 `pdf_chunks.jsonl` 字段

`outputs/pdf_chunks.jsonl` 是最直接可用于 GraphRAG ingestion 的结构化输出。检查结果：

- 总 chunk 数：`4478`
- 字段：
  - `chunk_id`
  - `pdf_id`
  - `pdf_name`
  - `page`
  - `chunk_index`
  - `text`
  - `possible_wall`
  - `possible_zone`
  - `possible_level`
  - `possible_terms`
  - `page_image`
  - `source_type`
  - `text_length`
  - `is_scanned_page`
  - `ocr_status`
  - `quality_note`

字段覆盖情况：

| 字段 | 是否存在 | 说明 |
|---|---:|---|
| `source_file` | 间接存在 | 对应 `pdf_name` |
| `page` | 是 | 原 PDF 页码 |
| `text` | 是 | chunk 文本 |
| `evidence_text` | 不在 jsonl 中 | 在 `PDF候选证据表` 和 `evidence_linkage.xlsx` 中 |
| `wall` | 间接存在 | 对应 `possible_wall` |
| `zone` | 间接存在 | 对应 `possible_zone` |
| `level` | 间接存在 | 对应 `possible_level` |
| `spatial_path` | 否 | 可由 `possible_wall/zone/level` 组合生成 |
| `bbox` | 不在 chunk 中 | 在 `PDF图像块表` 中 |
| `image_refs` | 间接存在 | 可由 `page_image`、图像块表、术语配图候选表关联 |
| `crop_path` | 间接存在 | 对应 `PDF图像块表.image_path` 或 `术语配图候选表.candidate_image_path` |
| `confidence` | 不在 chunk 中 | 在候选证据表、图像块表、术语配图候选表中 |

### 1.4 `pdf_parse_result.xlsx` sheet

`outputs/pdf_parse_result.xlsx` 包含以下 sheet：

- `PDF文件清单`
- `PDF文本切片表`
- `PDF候选术语表`
- `PDF候选证据表`
- `PDF解析问题表`
- `PDF页面索引表`
- `PDF图像块表`
- `术语配图候选表`
- `未找到配图术语表`
- `人工核验任务表`

重点 sheet 字段：

`PDF文本切片表`：

- `chunk_id`
- `pdf_id`
- `pdf_name`
- `page`
- `chunk_index`
- `text`
- `possible_wall`
- `possible_zone`
- `possible_level`
- `possible_terms`
- `page_image`
- `source_type`
- `text_length`
- `is_scanned_page`
- `ocr_status`
- `quality_note`

`PDF候选证据表`：

- `evidence_id`
- `source_pdf`
- `source_page`
- `source_chunk_id`
- `related_object_guess`
- `possible_wall`
- `possible_zone`
- `possible_level`
- `evidence_text`
- `confidence`
- `note`

`PDF图像块表`：

- `image_block_id`
- `pdf_id`
- `pdf_name`
- `page`
- `page_id`
- `bbox`
- `image_path`
- `crop_type`
- `width`
- `height`
- `nearby_text`
- `caption_guess`
- `related_terms_guess`
- `confidence`
- `need_manual_check`
- `note`

`术语配图候选表`：

- `candidate_term`
- `term_type_guess`
- `source_pdf`
- `source_page`
- `source_chunk_id`
- `image_block_id`
- `candidate_image_path`
- `crop_type`
- `related_text`
- `match_reason`
- `confidence`
- `need_manual_check`

### 1.5 OCR、截图、图像证据和候选证据

旧项目已经具备：

- PDF 文字层解析。
- 可选 OCR，支持 `pytesseract` 或 `paddleocr`。
- 整页截图输出：`outputs/pdf_page_images/`。
- 页面图像块裁剪输出：`outputs/pdf_image_blocks/`。
- 术语候选配图输出：`outputs/term_images/`。
- 候选证据表：`PDF候选证据表`。
- 任务级证据链接：`evidence_linkage.xlsx`。
- 任务级图像链接：`evidence_linkage.xlsx` 中的 `任务图像关联表`。

统计观察：

- `pdf_chunks.jsonl` 中 `source_type=ocr_text` 的 chunk 占绝大多数，`pdf_text` 只占少数。
- `PDF页面索引表` 中绝大多数页被标记为扫描页或 OCR 页。
- `PDF候选证据表` 中大多数候选证据为 `low` 置信度，只有少量 `high/medium`。
- `PDF图像块表` 中大多数图像块来自 `layout_image_block`，少数为 `page_fallback`。
- 所有图像块均标记需要人工检查。
- `术语配图候选表` 有大量候选图像，其中一部分为 high 置信度，但仍应视为候选而非最终事实。

### 1.6 Parser 信息质量判断

旧 parser 的优势：

- chunk 粒度已经按页保留，能追溯到 PDF、页码和页截图。
- 保留了 `possible_wall`、`possible_zone`、`possible_level`、`possible_terms`，很适合云冈多层级 GraphRAG。
- 已经输出页面截图、图像块和术语候选配图，支持后续“文本证据到图像区域”的低配版闭环。
- 有候选证据、证据置信度、人工核验任务，数据治理意识较好。

主要风险：

- OCR 文本占比很高，文本质量不均，可能存在识别错误、断句异常和术语误识别。
- 候选证据大多数为 low 置信度，不宜直接作为事实写入最终知识图谱。
- `possible_wall/zone/level` 是保守规则匹配，不等于精确空间定位。
- 图像块和术语配图是候选关系，仍需要人工核验。

结论：旧 parser 输出适合作为新项目的“预处理资料底座”，尤其适合保留页码、空间路径、候选证据和图像引用；但需要通过 adapter 保留 metadata，并在图谱中标明候选性质和置信度。

## 2. 新项目 Chunk 流程总结

### 2.1 文档上传入口

新项目后端入口文件：

- `backend/score.py`

上传入口：

- `POST /upload`
- 函数：`upload_large_file_into_chunks(...)`

本地文件注册入口：

- `POST /local_files/register`
- 函数：`register_local_project_files(...)`

图谱抽取入口：

- `POST /extract`
- 函数：`extract_knowledge_graph_from_file(...)`

当前本地文件路径：

- `backend/merged_files/`

### 2.2 文档解析 / loader 位置

本地文件 loader：

- `backend/src/document_sources/local_file.py`

关键函数：

- `load_document_content(file_path)`
- `get_documents_from_file_by_path(file_path, file_name)`

当前逻辑：

- PDF：`PyMuPDFLoader`
- TXT：自定义 `ListLoader`，整篇文本作为一个 LangChain `Document`
- 其他文件：`UnstructuredFileLoader`

目前没有专门的 json/jsonl loader。

### 2.3 Chunk 生成逻辑

chunk 生成入口：

- `backend/src/main.py`
- 函数：`get_chunkId_chunkDoc_list(...)`

chunker 实现：

- `backend/src/create_chunks.py`
- 类：`CreateChunksofDocument`
- 方法：`split_file_into_chunks(...)`

当前逻辑：

1. loader 先生成 `pages: list[Document]`。
2. `CreateChunksofDocument` 使用 `TokenTextSplitter` 按 token 切分。
3. 如果 Document metadata 中有 `page`，会保留 `page_number`。
4. 如果没有页码 metadata，则按普通文档切分，不保留页码。

### 2.4 Chunk / Document 写入 Neo4j

Document source node 写入：

- `backend/src/graphDB_dataAccess.py`
- 函数：`graphDBdataAccess.create_source_node(...)`

Chunk 写入：

- `backend/src/make_relationships.py`
- 函数：`create_relation_between_chunks(...)`

写入结构：

- `(:Document {fileName, fileSize, fileType, fileSource, status, ...})`
- `(:Chunk {id, text, position, length, fileName, content_offset, page_number?, ...})`
- `(chunk)-[:PART_OF]->(document)`
- `(document)-[:FIRST_CHUNK]->(first_chunk)`
- `(previous_chunk)-[:NEXT_CHUNK]->(current_chunk)`

当前 Chunk 属性较少，主要是：

- `id`
- `text`
- `position`
- `length`
- `fileName`
- `content_offset`
- `page_number`

旧 parser 中的 `pdf_id`、`pdf_name`、`possible_wall`、`possible_zone`、`possible_level`、`page_image`、`source_type`、`quality_note`、`bbox`、`image_refs` 等不会被当前默认流程保存。

### 2.5 Embedding 生成流程

embedding 入口：

- `backend/src/main.py`
- 函数：`processing_chunks(...)`

实际写入：

- `backend/src/make_relationships.py`
- 函数：`create_chunk_embeddings(...)`

流程：

1. `create_chunk_vector_index(...)` 确保 `Chunk.embedding` 的 vector index 存在。
2. `create_chunk_embeddings(...)` 对每个 chunk 的 `page_content` 生成 embedding。
3. 写入 `Chunk.embedding`。

embedding provider/model 由前端或 `.env` 传入，例如：

- `sentence-transformer`
- `all-MiniLM-L6-v2`

### 2.6 LLM 抽取实体关系是否基于 chunk

是。LLM 抽取实体关系基于生成后的 chunk。

关键路径：

- `backend/src/main.py::processing_chunks(...)`
- `backend/src/llm.py::get_graph_from_llm(...)`
- `backend/src/llm.py::get_graph_document_list(...)`

流程：

1. `processing_chunks(...)` 接收 `chunkId_chunkDoc_list`。
2. `get_graph_from_llm(...)` 将若干 chunk 合并。
3. `LLMGraphTransformer` 从 chunk 文本中抽取节点和关系。
4. `save_graphDocuments_in_neo4j(...)` 写入实体和关系。
5. `merge_relationship_between_chunk_and_entites(...)` 建立 `(Chunk)-[:HAS_ENTITY]->(Entity)`。

因此，如果要保留旧 parser 的 metadata，最佳切入点是在 chunk 写入 Neo4j 前，或预切分 chunk adapter 中构造 `Document.metadata` 并扩展 chunk 写入逻辑。

### 2.7 json/jsonl/自定义 source 扩展点

当前没有原生 json/jsonl source。

可扩展点包括：

- `backend/src/document_sources/local_file.py`
- `backend/src/main.py::extract_graph_from_file_local_file(...)`
- `backend/src/main.py::get_chunkId_chunkDoc_list(...)`
- `backend/src/create_chunks.py`
- `backend/src/make_relationships.py::create_relation_between_chunks(...)`

已有 `POST /local_files/register` 可以复用为“本地文件注册”入口，但它目前只把文件注册成 `Document`，不负责 jsonl adapter。

### 2.8 batch import / ingestion 脚本

当前新项目没有发现独立的 batch import 或 jsonl ingestion 脚本。主要 ingestion 通过前端上传、本地文件注册和 `/extract` 完成。

## 3. 三种衔接方案比较

### 方案 A：旧 parser 输出转成 txt/markdown 后上传

做法：

1. 从 `pdf_chunks.jsonl` 或 `pdf_parse_result.xlsx` 提取 `text`。
2. 生成一个或多个 `.txt` / `.md` 文件。
3. 放入 `backend/merged_files/`。
4. 用现有 `/local_files/register` 注册。
5. 点击 `Generate Graph` 使用默认 llm-graph-builder 流程。

优点：

- 改动最小。
- 可以立刻复用现有前端、后端、Neo4j、embedding 和 LLM 抽取流程。
- 不需要新增复杂 ingestion 代码。

缺点：

- 页码、chunk_id、空间路径、OCR 质量、图像引用会严重丢失或只能塞进正文。
- 重新经过 `TokenTextSplitter`，旧 parser 的 chunk 边界会被破坏。
- 图像证据、bbox、候选配图很难结构化进入 Neo4j。
- 后续多层级检索很难利用旧 parser 的空间字段。

适用场景：

- 快速冒烟测试。
- 验证 LLM 模型可用。
- 不关心页码和图像证据的临时 demo。

### 方案 B：写 adapter，把旧 parser 的 chunks.jsonl 转成预切分 chunks

做法：

1. 新增 adapter 读取旧项目 `outputs/pdf_chunks.jsonl`。
2. 每条 jsonl 记录转成一个 LangChain `Document`。
3. `page_content = text`。
4. `metadata` 保留：
   - `chunk_id`
   - `pdf_id`
   - `pdf_name`
   - `page`
   - `chunk_index`
   - `possible_wall`
   - `possible_zone`
   - `possible_level`
   - `possible_terms`
   - `page_image`
   - `source_type`
   - `text_length`
   - `is_scanned_page`
   - `ocr_status`
   - `quality_note`
5. 让新项目跳过或最小化默认二次切分，直接把旧 chunk 写成 Neo4j `Chunk`。
6. 扩展 `Chunk` 写入属性，保留 parser metadata。

优点：

- 能保留页码、空间线索、OCR 质量和 page image。
- 旧 parser 的 chunk 边界不被破坏。
- 改动中等，仍可复用新项目的 embedding、LLM 抽取、GraphRAG 和前端。
- 适合当前低配版和后续扩展。

缺点：

- 需要新增 jsonl adapter。
- 需要在 chunk 写入处保存额外属性。
- 如果直接使用旧 `chunk_id`，要处理新项目当前使用 SHA1 文本作为 chunk id 的差异。

适用场景：

- 当前云冈低配版最推荐。
- 需要保留 PDF 页码、空间字段、OCR 状态和页面截图。
- 后续要做“描述到截图区域”和“截图区域到文献描述”。

### 方案 C：把旧 parser 注册成 llm-graph-builder 自定义 loader/chunker

做法：

1. 在新项目后端新增自定义 source type，例如 `yungang_pdf_parser`。
2. 由新项目直接调用旧 parser 逻辑或封装后的 parser 包。
3. 替换默认 PDF loader/chunker。
4. 解析、切 chunk、页面截图、图像块、候选证据全部在新项目 ingestion 流程中完成。

优点：

- 架构最完整。
- 后续可以从上传 PDF 到图谱构建形成完整自动流水线。
- 更适合长期产品化。

缺点：

- 改动最大。
- 容易把旧项目的数据清洗逻辑、OCR、图像裁剪、Excel/证据流程带入新项目，破坏 fork 原结构。
- OCR 和图片处理依赖重，Docker 环境复杂度会上升。
- 不适合当前低配版的最小可行链路。

适用场景：

- 后续升级版本。
- 当 parser 逻辑稳定，并且需要用户直接上传 PDF 自动生成图谱时。

## 4. 重点评估

### 4.1 改动最小

方案 A 改动最小，但会丢失大部分结构化 metadata。

### 4.2 最能保留页码、空间路径、证据文本和图像引用

方案 B 和 C 都可以保留。当前阶段更推荐 B，因为它保留旧 parser 产物，同时不把旧 parser 依赖嵌进新项目主流程。

### 4.3 最适合当前低配版

推荐方案 B。

理由：

- 当前目标是低配版多模态 GraphRAG 原型，不是重写 parser。
- 旧项目已经生成结构化 chunks 和候选图像证据。
- 新项目已经具备 Neo4j、embedding、LLM 抽图谱和问答。
- B 能把两者以 adapter 方式衔接，改动可控。

### 4.4 最适合后续升级

方案 C 适合后续升级。

建议先通过 B 稳定字段映射和 Neo4j 图模型，再考虑 C。

### 4.5 可能需要修改的文件

如果实现方案 B，可能涉及：

- 新增：`backend/yungang/parser_adapter.py`
- 新增：`backend/yungang/import_chunks.py` 或 `backend/yungang/ingestion.py`
- 修改：`backend/score.py`
  - 增加一个本地 jsonl 注册/导入 API，或扩展 `/local_files/register`
- 修改：`backend/src/document_sources/local_file.py`
  - 支持 `.jsonl` loader，或单独走 Yungang adapter
- 修改：`backend/src/main.py`
  - 增加“预切分 chunk”路径，避免再次 token split
- 修改：`backend/src/make_relationships.py`
  - 保存旧 parser metadata 到 `Chunk` 属性
- 可选修改：`backend/src/shared/constants.py`
  - 新增多层级检索 query 或 chat mode
- 可选修改：`backend/src/QA_integration.py`
  - 新增云冈多层级检索模式

### 4.6 不建议修改的地方

当前阶段不建议：

- 不要重写原有 `/upload` 主流程。
- 不要替换默认 `PyMuPDFLoader`。
- 不要把旧项目真实 `outputs/` 复制到新项目。
- 不要把旧 PDF、图片、Excel 放入新项目仓库。
- 不要在 `backend/src/llm.py` 大面积硬编码云冈规则。
- 不要把 OCR 和图像裁剪依赖直接塞进当前 Docker 环境。

## 5. 字段映射建议

### 5.1 `Document` 节点映射

旧 parser 字段：

- `pdf_id`
- `pdf_name`

建议映射到新项目：

- `Document.fileName = pdf_name` 或虚拟导入文件名
- `Document.fileSource = "yungang_parser_jsonl"`
- `Document.sourceProject = "yungang38_attribute_completion"`
- `Document.parserOutput = "pdf_chunks.jsonl"`

### 5.2 `Chunk` 节点映射

| 旧字段 | 新 Neo4j Chunk 建议属性 |
|---|---|
| `chunk_id` | `parser_chunk_id` 或直接作为 `id` |
| `pdf_id` | `pdf_id` |
| `pdf_name` | `pdf_name` / `source_file` |
| `page` | `page_number` |
| `chunk_index` | `parser_chunk_index` |
| `text` | `text` |
| `possible_wall` | `possible_wall` |
| `possible_zone` | `possible_zone` |
| `possible_level` | `possible_level` |
| `possible_terms` | `possible_terms` |
| `page_image` | `page_image` |
| `source_type` | `source_type` |
| `text_length` | `text_length` |
| `is_scanned_page` | `is_scanned_page` |
| `ocr_status` | `ocr_status` |
| `quality_note` | `quality_note` |

### 5.3 空间路径建议

旧项目没有直接输出 `spatial_path`，但可由以下字段组合：

```text
spatial_path = possible_wall / possible_zone / possible_level
```

如果为空，则保留为空，不要推断。

### 5.4 图像证据映射

从 `PDF图像块表` 可映射：

- `image_block_id`
- `bbox`
- `image_path`
- `crop_type`
- `caption_guess`
- `related_terms_guess`
- `confidence`

建议在 Neo4j 中建：

- `(:ImageEvidence {image_block_id, image_path, bbox, crop_type, confidence, ...})`
- `(ImageEvidence)-[:ON_PAGE]->(Chunk)` 或 `(Chunk)-[:HAS_IMAGE_EVIDENCE]->(ImageEvidence)`

从 `术语配图候选表` 可映射：

- `candidate_term`
- `source_chunk_id`
- `image_block_id`
- `candidate_image_path`
- `match_reason`
- `confidence`

建议先作为候选证据，不直接作为最终实体事实。

## 6. 推荐的最小可行方案

推荐方案 B：写 adapter，把旧 parser 的 `pdf_chunks.jsonl` 转成 llm-graph-builder 可处理的预切分 chunks。

MVP 目标：

1. 不复制真实旧项目输出。
2. 新项目读取用户本地指定的旧项目 jsonl 路径。
3. 导入为 `Document` + `Chunk`。
4. 保留页码、空间字段、OCR 状态、page image 路径。
5. 继续复用新项目 embedding、LLM 抽取实体关系、Neo4j 可视化和问答。
6. 不自动导入图像文件，只保存路径引用。

## 7. 具体实施步骤

建议分四步实现。

### Step 1：新增 adapter，只解析 jsonl

新增文件：

- `backend/yungang/parser_adapter.py`

职责：

- 读取外部 `pdf_chunks.jsonl`。
- 校验字段。
- 生成内部 `YungangParsedChunk` 数据结构。
- 不复制图片、不移动 PDF。

### Step 2：新增预切分 chunk ingestion

新增文件：

- `backend/yungang/ingestion.py`

职责：

- 把 `YungangParsedChunk` 转成 LangChain `Document`。
- metadata 中保留旧 parser 字段。
- 选择 chunk id 策略：
  - 推荐保留 `parser_chunk_id`，新 `Chunk.id` 可使用稳定前缀加旧 chunk_id。

### Step 3：扩展 chunk 写入属性

最小修改：

- `backend/src/make_relationships.py::create_relation_between_chunks(...)`

新增保存 metadata：

- `parser_chunk_id`
- `pdf_id`
- `pdf_name`
- `page_number`
- `parser_chunk_index`
- `possible_wall`
- `possible_zone`
- `possible_level`
- `possible_terms`
- `page_image`
- `source_type`
- `is_scanned_page`
- `ocr_status`
- `quality_note`

注意：只增加属性，不改变原有 `Chunk.text`、`PART_OF`、`NEXT_CHUNK` 结构。

### Step 4：增加导入入口

可选路径：

1. 后端 API：
   - `POST /yungang/parser/import`
2. 或命令行脚本：
   - `backend/yungang/import_parser_chunks.py`

低配版更建议先做命令行脚本，避免前端复杂化。

## 8. 风险和注意事项

- 旧 parser 输出包含真实研究资料派生内容，不应进入 git。
- `page_image` 和 `image_path` 是本地路径，容器内路径可能不可访问，需要设计路径映射。
- 旧 parser 输出大多为 OCR 文本，可能影响 LLM 抽取质量。
- 候选证据和候选配图必须保留 `confidence`，不要当成最终事实。
- 如果导入所有 4478 个 chunks，LLM 抽取成本和时间会明显增加，建议先按 PDF、页码、关键词或第 38 窟相关性筛选。
- 新项目当前 chunk id 用文本 SHA1，旧项目 chunk id 是 parser 稳定 id，adapter 需要统一策略。
- 如果在 `make_relationships.py` 中扩展 Chunk 属性，要保持向后兼容，不影响普通上传文件。

## 9. 后续可交给 Codex 实现的任务清单

### 任务 1：实现 jsonl 字段校验器

新增：

- `backend/yungang/parser_adapter.py`

实现：

- `load_pdf_chunks_jsonl(path)`
- `validate_pdf_chunk_schema(record)`
- `summarize_parser_chunks(records)`

### 任务 2：实现预切分 chunks 转 LangChain Document

新增：

- `backend/yungang/ingestion.py`

实现：

- `to_langchain_documents(records)`
- `build_spatial_path(record)`

### 任务 3：扩展 Chunk metadata 写入

修改：

- `backend/src/make_relationships.py`

要求：

- 只新增属性写入。
- 不改变原普通文件上传行为。

### 任务 4：新增本地导入脚本

新增：

- `backend/yungang/import_parser_chunks.py`

功能：

- 输入旧项目 `pdf_chunks.jsonl` 路径。
- 在 Neo4j 中创建 `Document` 和 `Chunk`。
- 不执行 LLM 抽取。
- 让用户后续仍然点击 `Generate Graph` 或调用 `/extract`。

### 任务 5：新增低配版图像证据导入

读取旧项目：

- `PDF图像块表`
- `术语配图候选表`

写入新项目：

- `ImageEvidence` 候选节点。
- `Chunk` 到 `ImageEvidence` 的候选关系。

### 任务 6：新增云冈多层级检索模式

修改：

- `backend/yungang/retrieval.py`
- `backend/src/QA_integration.py`
- `backend/src/shared/constants.py`

目标：

- 先 vector 检索命中 chunk/entity。
- 再沿 `洞窟 -> 壁面 -> 佛龛 -> 造像/图像区域 -> 文献证据` 扩展。
- 最后把多层级上下文交给 LLM 回答。

## 10. 总结

旧项目 parser 已经具备新项目当前最缺的“可追溯资料底座”：页码、chunk id、空间线索、候选证据、页面截图和图像块候选。

新项目 llm-graph-builder 已经具备图谱生成和 GraphRAG 问答能力，但默认 chunk 流程会丢失旧 parser metadata。

因此最推荐的衔接路线是：

```text
旧 parser outputs/pdf_chunks.jsonl
  -> 新项目 Yungang adapter
  -> 预切分 Chunk + metadata 写入 Neo4j
  -> 复用 embedding
  -> 复用 Generate Graph 的 LLM 实体关系抽取
  -> 后续接入多层级检索
```

这条路线改动适中、保留证据最多，也最符合当前云冈第 38 窟低配版多模态 GraphRAG 原型目标。
