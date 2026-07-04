可以通过 **llm-graph-builder 扩展实现**，但要先说清楚：

**它原生不是为“图像区域定位/图文双向匹配”设计的。**
`neo4j-labs/llm-graph-builder` 原生主线是：把 PDF、文档、网页、YouTube 字幕等非结构化内容转成 Neo4j 知识图谱，并基于 GraphRAG / Vector / Text2Cypher 做问答；官方也明确说它更适合长文本英文资料，对表格、图像、图表、幻灯片这类数据并不特别适合。([GitHub][1])

所以结论是：

> **可以扩展，但不能只靠 llm-graph-builder 本身。你需要给它外挂一个“视觉定位与图文检索模块”，然后把结果写回 Neo4j。**

---

# 1. 你要实现的两个功能，本质上是什么？

你说的两个功能其实是两个相反方向：

## 功能 A：描述 → 图片位置

比如输入：

```text
第38窟北壁上层中央佛龛中的主尊造像
```

系统要在图片里找到对应区域，输出：

```text
图片ID
bbox 坐标
mask 分割区域
置信度
对应知识图谱节点
对应文献证据
```

这个任务叫：

```text
text-to-region grounding
文本引导图像定位
referring expression segmentation
指代表达分割
open-vocabulary detection / segmentation
开放词汇检测与分割
```

也就是“根据文字描述，在图像中找区域”。

---

## 功能 B：图片 → 相关描述

比如你给一张截图或者框选一个造像，系统要找到：

```text
它可能是第38窟北壁某区域的某尊造像
相关文献描述是什么
它属于哪个壁面/佛龛/故事
证据来自哪一页
```

这个任务叫：

```text
region-to-text retrieval
图像区域到文本检索
cross-modal retrieval
跨模态检索
visual entity linking
视觉实体链接
```

也就是“根据图像区域，反查图谱和文献描述”。

---

# 2. llm-graph-builder 原生能做哪部分？

它原生能做的是这部分：

```text
文本/PDF/网页
→ 切 chunk
→ 抽实体关系
→ 存入 Neo4j
→ 生成 embedding
→ GraphRAG 问答
```

官方文档说，它会把上传的 sources 存为 `Document` 节点，把内容切成 `Chunk`，计算 embeddings，建立 vector index，再用 LLM 抽取实体和关系，并把实体连接到来源 chunks。([Graph Database & Analytics][2])

这对你有用，因为它可以帮你建立：

```text
第38窟
→ 北壁
→ 上层
→ 佛龛
→ 主尊造像
→ 服饰/姿态/纹饰
→ 文献证据
```

但是它**不会自动完成高质量的图像区域定位**。
它最多能把图片、文档、chunk、实体放进图里，但不会自动知道“这段描述对应图片中哪一尊佛像”。

所以你要扩展的是：

```text
图像区域识别
图像区域分割
图文匹配
图片区域与知识图谱实体绑定
```

---

# 3. 该怎么扩展？总体架构

你可以把系统扩展成这样：

```text
38窟文献 / Excel / 词表
        ↓
llm-graph-builder
        ↓
文本知识图谱：
Cave / Wall / Zone / Niche / Statue / Story / Ornament / Evidence

38窟壁面高清图 / PDF截图 / 局部截图
        ↓
视觉模块：
Grounding DINO / Florence-2 / SAM2 / CLIP类模型
        ↓
图像区域节点：
Image / ImageRegion / Mask / BBox / VisualEmbedding

然后在 Neo4j 中连接：
(ImageRegion)-[:DEPICTS]->(Statue)
(ImageRegion)-[:LOCATED_IN]->(Wall/Zone)
(Statue)-[:SUPPORTED_BY]->(Evidence)
(Evidence)-[:FROM_CHUNK]->(Chunk)
```

核心不是让 llm-graph-builder 自己变成视觉模型，而是让它成为：

> **文献知识图谱 + 图像区域图谱 + GraphRAG 检索的统一底座。**

---

# 4. 功能 A：根据描述定位图片中的文物位置

## 推荐技术路线

你可以用：

```text
描述文本
→ 图谱解析，找到候选实体
→ 候选图片筛选
→ 视觉 grounding 模型定位区域
→ SAM2 精细分割
→ 写回 Neo4j
```

更具体一点：

```text
用户输入：
“第38窟北壁上层中央佛龛中的主尊造像”

第1步：GraphRAG / Neo4j 解析空间路径
第38窟 → 北壁 → 上层 → 中央佛龛 → 主尊造像

第2步：查 Neo4j 找候选图片
北壁全景图
北壁上层局部图
该佛龛相关截图

第3步：用视觉 grounding 模型定位
输入图片 + 文本 prompt：
“central Buddha statue in the upper central niche”

第4步：输出 bbox
第5步：用 SAM2 根据 bbox 生成 mask
第6步：把 bbox / mask / 置信度写入 Neo4j
```

这里适合用的模型包括：

```text
Grounding DINO + SAM / SAM2
Florence-2 + SAM2
Grounded SAM 2
```

Grounded-Segment-Anything 的项目说明里就明确说，它把 Grounding DINO 和 Segment Anything 结合起来，目标是通过文本输入实现检测和分割。([GitHub][3])

Grounded SAM 2 也明确支持 `Referring Expression Segmentation`，也就是根据“the left red car”这类文本描述定位相关对象；同时支持 `Open Vocabulary Detection and Segmentation`，也就是用文本输入检测任意对象。([GitHub][4])

对应到你的项目，就是：

```text
“北壁上层中央佛龛主尊”
→ 找到图片中对应的佛像区域
```

---

## 但是这里有一个难点

通用模型未必知道：

```text
主尊
胁侍
飞天
供养人
盝形门楣
千佛
佛传故事
本生故事
龛楣
```

所以不能直接期待 Grounding DINO / Florence-2 一下子就准确定位“第38窟北壁某某佛教故事”。
更现实的做法是：

```text
先用图谱缩小范围：
第38窟 → 北壁 → 上层 → 某佛龛

再用视觉模型定位通用视觉对象：
Buddha statue
standing attendant
small seated Buddha
niche
halo
ornament

最后用知识图谱判断它是不是目标对象。
```

也就是说，**图谱负责缩小搜索空间，视觉模型负责找图像区域**。

---

# 5. 功能 B：根据图片反查相关描述

这个功能反过来做：

```text
用户给图片/框选区域
→ 视觉特征提取
→ 找相似 ImageRegion
→ 找到对应知识图谱实体
→ 找到文献 Evidence / Chunk
→ 生成描述
```

推荐流程：

```text
输入：
一张佛像截图，或者用户框选的区域

第1步：提取图像 embedding
例如用 CLIP / SigLIP / DINOv2 / Florence-2 等视觉编码器

第2步：在 Neo4j 中检索相似 ImageRegion
找以前已经标注/绑定过的区域

第3步：沿图谱查询
ImageRegion → Statue / Niche / Wall / Evidence / Chunk

第4步：返回：
空间路径：第38窟-北壁-上层-某佛龛
对象名称：主尊造像 / 胁侍 / 千佛
文献描述：……
证据页码：……
相关术语：……
```

这里 Neo4j 的作用会非常明显。
Neo4j 的 GraphRAG Python 文档中提到，`VectorCypherRetriever` 可以先做向量相似度检索，再执行 Cypher 图遍历，从而把语义相关性和图结构上下文结合起来。([Graph Database & Analytics][5])

这正好对应你的功能 B：

```text
图片区域 embedding 找相似区域
→ Cypher 查这个区域对应的造像、佛龛、壁面、文献证据
→ LLM 组织回答
```

---

# 6. 需要给 Neo4j 增加哪些节点和关系？

你现在原本只有文本知识图谱：

```text
Cave
Wall
Zone
Niche
Statue
Story
Ornament
Term
Evidence
Chunk
Document
```

为了实现图文双向定位，需要增加视觉相关节点：

```text
Image
ImageRegion
Mask
BBox
VisualFeature
```

可以设计成：

```text
(:Image {
  image_id,
  file_path,
  wall,
  view_type,
  resolution,
  source
})

(:ImageRegion {
  region_id,
  bbox_x1,
  bbox_y1,
  bbox_x2,
  bbox_y2,
  mask_path,
  confidence,
  visual_embedding,
  description_embedding,
  crop_path
})

(:Statue {
  name,
  type,
  posture,
  location_text
})

(:Evidence {
  source_file,
  page,
  text,
  confidence
})
```

关系可以是：

```text
(:Image)-[:HAS_REGION]->(:ImageRegion)

(:ImageRegion)-[:DEPICTS]->(:Statue)

(:ImageRegion)-[:LOCATED_IN]->(:Wall)

(:ImageRegion)-[:PART_OF]->(:Niche)

(:Statue)-[:SUPPORTED_BY]->(:Evidence)

(:Evidence)-[:FROM_CHUNK]->(:Chunk)

(:ImageRegion)-[:SIMILAR_TO]->(:ImageRegion)
```

这样你的系统就不是普通 RAG，而是：

```text
文献图谱 + 图像区域图谱 + 视觉向量检索 + 空间层级推理
```

---

# 7. 对 llm-graph-builder 具体怎么改？

我建议你不要大改它全部代码，而是扩展三个模块。

## 模块 1：图像解析/视觉定位服务

新增一个后端服务，比如：

```text
backend/services/visual_grounding.py
```

功能：

```text
输入：image_path + text_prompt
输出：bbox + mask + score
```

可以先接：

```text
Grounded SAM 2
或 Grounding DINO + SAM2
或 Florence-2 + SAM2
```

---

## 模块 2：图像区域入库服务

新增：

```text
backend/services/image_region_writer.py
```

功能：

```text
把 bbox / mask / crop / embedding 写入 Neo4j
```

写入之后，Neo4j 里就有：

```text
Image
ImageRegion
Mask
VisualEmbedding
```

再和已有实体连接：

```text
ImageRegion -[:DEPICTS]-> Statue
ImageRegion -[:LOCATED_IN]-> Wall
ImageRegion -[:SUPPORTED_BY]-> Evidence
```

---

## 模块 3：图文双向检索接口

新增两个 API：

```text
POST /visual/text-to-region
```

用于：

```text
输入描述 → 返回图片区域
```

以及：

```text
POST /visual/region-to-description
```

用于：

```text
输入图片/框选区域 → 返回相关描述
```

前端加一个图片查看器，可以在图片上画框、显示 mask、点击区域看文献描述。

---

# 8. 这两个功能能否完全自动？

我建议你分阶段。

## 第一阶段：半自动，最现实

```text
人工提供壁面图
人工或 Excel 提供对象描述
系统用视觉模型生成候选 bbox/mask
人工确认
确认后写入 Neo4j
```

这是最靠谱的。
因为石窟图像复杂，造像密集，很多佛像破损、相似、遮挡严重，完全自动定位容易错。

---

## 第二阶段：弱监督自动化

你有一批人工确认的截图之后，可以形成训练/验证数据：

```text
描述文本
对应图片
bbox
mask
对象类别
空间路径
文献证据
```

然后可以做：

```text
图文检索评估
区域定位评估
视觉实体链接评估
```

这时你就可以把它写成一个比较像论文/专利的任务：

> **面向石窟造像的文献描述驱动图像区域定位与证据化关联方法。**

---

## 第三阶段：模型微调或专用检索

当你有足够标注后，再考虑：

```text
微调 GroundingDINO / Florence-2
训练图像区域分类器
训练视觉-文本对齐模型
做石窟领域多模态 RAG
```

但一开始不建议直接微调，成本太高，而且你的数据还没稳定。

---

# 9. 这个功能和 GraphRAG 的关系是什么？

你现在做的已经不是单纯 GraphRAG，而是：

```text
Multimodal GraphRAG
多模态图增强检索
```

普通 GraphRAG 是：

```text
文本 → 实体关系图 → 问答
```

你要做的是：

```text
文本 + 图像
→ 文本实体图 + 图像区域图
→ 图文实体对齐
→ 双向检索
→ 证据化问答
```

更具体地说：

```text
描述 → 图片位置
```

依赖：

```text
GraphRAG + Visual Grounding
```

而：

```text
图片 → 相关描述
```

依赖：

```text
Image Retrieval + Neo4j Graph Traversal + RAG
```

所以 llm-graph-builder 可以作为底座，但要加视觉能力。

---

# 10. 对你项目最推荐的落地路线

你可以按这个顺序做，不要一上来做全自动。

## 第一步：先让知识图谱跑起来

用 38 窟 Excel / 文献文本生成：

```text
Cave
Wall
Zone
Niche
Statue
Evidence
Chunk
```

这是 llm-graph-builder 比较擅长的。

---

## 第二步：先手动建立少量图像区域节点

比如先做 20 个区域：

```text
北壁整体
北壁上层
北壁某佛龛
主尊造像
胁侍造像
局部纹饰
```

每个区域存：

```text
bbox
crop
mask_path
对应描述
对应文献证据
```

这样你先有一批高质量 ground truth。

---

## 第三步：实现“图片 → 描述”

这个比“描述 → 自动截图”更容易先做。

因为你已经有人工截图，可以做：

```text
输入截图
→ 图像 embedding 检索相似区域
→ Neo4j 查对应描述和证据
```

这是一个很好的 baseline。

---

## 第四步：实现“描述 → 图片位置”

再接入：

```text
Grounded SAM 2 / Florence-2 + SAM2
```

流程是：

```text
描述
→ Neo4j 找候选图片
→ visual grounding 找区域
→ 返回 bbox/mask
→ 人工确认
```

Grounded SAM 2 明确支持图像中的 phrase grounding、referring expression segmentation 和 open-vocabulary detection/segmentation，这些能力正好对应“根据描述定位图像区域”。([GitHub][4])

---

# 11. 最后判断

**能做，但要扩展。**

`llm-graph-builder` 能提供：

```text
文档解析
文本 chunk
实体关系抽取
Neo4j 图谱存储
GraphRAG 问答
向量索引
来源 metadata
```

但你要的两个功能还需要增加：

```text
图像区域节点
bbox/mask 存储
图像 embedding
图文 embedding
visual grounding 模型
SAM2 分割
前端图片标注/查看组件
图像区域与知识图谱实体链接
```

所以它适合作为你的：

> **云冈 38 窟多模态 GraphRAG 原型底座**

但最终系统应该是：

```text
llm-graph-builder
+ 云冈领域 schema
+ PDF/OCR/证据链解析
+ Grounded SAM 2 / Florence-2 / SAM2
+ 图像区域 Neo4j schema
+ 图文双向检索接口
```

这样才能真正实现你说的：

```text
1. 根据描述自动定位文物在图片中的位置
2. 根据图片区域反查相关文献描述
```

[1]: https://github.com/neo4j-labs/llm-graph-builder "GitHub - neo4j-labs/llm-graph-builder: Neo4j graph construction from unstructured data using LLMs · GitHub"
[2]: https://neo4j.com/labs/genai-ecosystem/llm-graph-builder/ "Neo4j LLM Knowledge Graph Builder - Extract Nodes and Relationships from Unstructured Text - Neo4j Labs"
[3]: https://github.com/idea-research/grounded-segment-anything "GitHub - IDEA-Research/Grounded-Segment-Anything: Grounded SAM: Marrying Grounding DINO with Segment Anything & Stable Diffusion & Recognize Anything - Automatically Detect , Segment and Generate Anything · GitHub"
[4]: https://github.com/idea-research/grounded-sam-2 "GitHub - IDEA-Research/Grounded-SAM-2: Grounded SAM 2: Ground and Track Anything in Videos with Grounding DINO, Florence-2 and SAM 2 · GitHub"
[5]: https://neo4j.com/docs/neo4j-graphrag-python/current/user_guide_rag.html "User Guide: RAG — neo4j-graphrag-python  documentation"


**能，而且我觉得这件事比单纯“用 Neo4j 做 GraphRAG 问答”更有论文和专利价值。**
但前提是：不能只是把 `llm-graph-builder + Grounded SAM + Neo4j + RAG` 拼起来，而是要形成一个明确的新任务、新数据结构和可验证的方法闭环。

你这个方向真正有价值的点是：

> **面向石窟/造像场景，实现“文献描述—图像区域—空间层级—知识图谱—证据链”的双向对齐与检索。**

这比普通 GraphRAG 更进一步，因为普通 GraphRAG 主要处理文本实体关系；微软 GraphRAG 的核心是从文本中抽取知识图谱、构建社区层级并用于 RAG 检索；Neo4j LLM Graph Builder 主要是把非结构化文本转成知识图谱；Grounded SAM 2 则提供文本输入下的开放词汇检测、指代表达分割等视觉定位能力。你的工作如果把这些能力组织成文化遗产场景下的**图文双向证据化检索方法**，就有明显应用场景和方法整合创新。([GitHub微软][1])

---

## 1. 论文能不能发？

**可以发，但论文档次取决于你做到哪一层。**

### 低配版：系统应用论文

如果你只是实现：

```text
上传文献 → 抽知识图谱 → 上传图片 → 人工框选 → 问答返回证据
```

这个可以做成**文化遗产数字化系统类论文**，创新点偏应用集成。
适合投数字人文、文化遗产信息化、应用型中文核心/会议。

题目可以类似：

> 面向石窟造像的多模态知识图谱构建与证据化问答系统

这个版本能发，但计算机方法创新不强。

---

### 中配版：方法论文

如果你实现：

```text
描述 → 自动定位图像区域
图像区域 → 自动检索文献描述
图像区域 ↔ 文献证据 ↔ 空间层级图谱
```

并且和普通 RAG、普通 CLIP 检索、普通 Grounded SAM 做对比，那就可以写成方法论文。

题目可以是：

> 面向石窟造像的空间层级约束多模态 GraphRAG 方法

或者：

> 文献证据驱动的石窟造像图文双向定位与知识增强检索方法

这个版本的论文价值明显更高，因为你提出的是一个具体问题：

```text
Text-to-Region：根据文献描述定位图像中的造像区域
Region-to-Text：根据造像截图反查相关文献描述和证据
Evidence-grounded QA：基于图文证据链回答问题
```

当前多模态 KG-RAG、mKG-RAG、MegaRAG 等工作也在强调把多模态知识图谱和 RAG 结合起来，用结构化关系提升多模态问答与检索可靠性，这说明你的方向是近期热点，但你需要在“石窟文化遗产 + 空间层级 + 证据链 + 图像区域定位”上做出自己的垂直创新。([arXiv][2])

---

### 高配版：数据集/Benchmark + 方法论文

最有潜力的是做成一个小型 benchmark：

```text
Yungang38-TextRegion
或 Yungang38-MMGraphRAG
```

数据包括：

```text
文献描述
空间路径：第38窟-北壁-区域-佛龛-造像
对应图片
bbox / mask
对象类别
证据页码
原文证据
问答对
```

然后设置三个任务：

```text
任务1：描述到图像区域定位
任务2：图像区域到文献描述检索
任务3：证据化多模态问答
```

评价指标可以用：

```text
定位任务：IoU、mAP、Recall@K
图文检索：Recall@1/5/10、MRR、NDCG
问答任务：答案准确率、证据召回率、证据精确率、幻觉率、专家评分
```

如果你能做到这一层，论文就不只是“系统展示”，而是一个比较完整的**文化遗产多模态 GraphRAG 任务与方法**。

---

## 2. 专利能不能申请？

**可以申请，而且我觉得专利空间比论文更明确。**

但专利不能写成：

```text
使用 Neo4j 构建知识图谱
使用 Grounded SAM 定位图像
使用大模型问答
```

这样太像现有工具组合，创造性弱。

专利应该保护的是你的**整体技术方案**，尤其是：

```text
文献空间描述解析
石窟空间层级知识图谱构建
描述到图像区域的候选约束定位
图像区域到文献证据的反向链接
图文证据链组织
面向文物对象的双向检索与核验
```

中国专利审查对人工智能、大数据、算法类发明的规则也在持续细化，国家知识产权局关于《专利审查指南》的解读中明确涉及计算机程序和人工智能算法相关发明的审查规则；这类方案要强调其解决的具体技术问题、采用的技术手段以及产生的技术效果，而不是只写抽象算法或业务规则。([国家知识产权局][3])

---

## 3. 可以申请的专利题目

我建议你可以考虑这几个方向。

### 专利题目 1：偏图文对齐

> **一种面向石窟造像的文献描述与图像区域双向对齐方法及系统**

核心保护：

```text
文献描述解析
空间路径抽取
候选图像筛选
视觉区域定位
图像区域与知识图谱实体绑定
反向图文检索
```

---

### 专利题目 2：偏 GraphRAG

> **一种基于空间层级知识图谱的石窟文物多模态增强检索方法及系统**

核心保护：

```text
洞窟-壁面-区域-佛龛-造像空间层级图谱
文献证据节点
图像区域节点
图谱检索 + 向量检索 + 视觉检索融合
证据化回答生成
```

---

### 专利题目 3：偏自动截图/标注

> **一种基于文献证据约束的石窟造像图像区域自动定位与标注方法**

核心保护：

```text
输入文献描述
解析空间位置和对象属性
在候选壁面图中自动定位造像区域
生成 bbox / mask
输出标注任务表和证据链
```

这个和你现在正在做的“根据描述截图对应造像”最贴近。

---

## 4. 论文的核心创新点应该怎么写？

不要写成：

```text
我们使用 Neo4j、GraphRAG、Grounded SAM、CLIP 实现了一个系统。
```

这不够。

应该写成：

### 创新点 1：空间层级约束的图文对齐框架

把石窟造像描述中的自然语言空间信息解析为：

```text
洞窟 → 壁面 → 区域 → 层位 → 佛龛 → 造像
```

再用这个空间路径约束图像检索和区域定位，减少开放词汇视觉模型在密集造像场景中的误检。

---

### 创新点 2：文献证据驱动的图像区域定位

不是单纯用文本 prompt 找图像，而是用：

```text
文献描述
术语解释
空间路径
相邻关系
对象属性
候选图像范围
```

共同约束目标区域定位。

---

### 创新点 3：图像区域到文献描述的反向证据检索

建立：

```text
ImageRegion → CulturalObject → SpatialNode → EvidenceChunk
```

的图谱路径，实现从截图或框选区域反查文献描述、页码证据和相关知识。

---

### 创新点 4：面向石窟文物的多模态 GraphRAG 数据结构

把普通 GraphRAG 的文本知识图谱扩展为：

```text
文本实体图
空间层级图
图像区域图
证据链图
```

这就比一般的文本 GraphRAG 更贴近文化遗产场景。文化遗产领域近年也已经有将 LLM/VLM 用于多模态文化遗产知识图谱扩展的工作，说明方向是成立的；你的差异点应放在“石窟空间层级 + 图像区域 grounding + 文献证据链”上。([arXiv][4])

---

## 5. 最小可发表版本怎么做？

我建议你不要一开始做全量 38 窟。可以先做一个**小而完整的版本**。

### 数据规模建议

先选：

```text
1 个洞窟：第38窟
4 个壁面：东南西北
30—50 个区域/佛龛/造像对象
100—200 条文献描述
100—200 个图像区域 bbox/mask
50—100 个问答对
```

这个规模已经足够做方法验证。

---

### Baseline 设置

你至少要和这些方法对比：

```text
1. 普通文本 RAG
只用文本 chunk 检索，不用图谱。

2. 普通图文检索
CLIP / SigLIP 图文相似度检索，不用空间层级。

3. 普通视觉 grounding
Grounded SAM / Florence-2 + SAM2 直接用描述定位，不用图谱候选约束。

4. 你的方法
空间层级图谱约束 + 图文检索 + 视觉定位 + 文献证据链。
```

如果你的方法能证明：

```text
定位更准
检索更准
回答证据更可靠
幻觉更少
```

论文就有说服力。

---

## 6. 专利和论文的先后顺序

建议：

**先写专利交底书，再发论文。**

因为论文一旦公开，可能影响后续专利的新颖性。具体流程要以学校/单位知识产权部门和专利代理师意见为准，但一般做法是：

```text
先完成核心方案和流程图
→ 写专利交底书
→ 提交专利申请
→ 再投稿论文或公开演示
```

你现在这个方向非常适合先写一个专利交底，因为它有明确的工程流程、输入输出、系统模块和应用对象。

---

## 7. 我的总体判断

**能发论文，也能申请专利。**

但它的价值分层很明显：

```text
只用 llm-graph-builder 做知识图谱问答：
论文价值一般，专利价值弱。

加入 Neo4j + GraphRAG + 证据链：
可以做系统论文和应用专利。

进一步加入“描述→图像区域”和“图像→文献描述”的双向对齐：
论文和专利价值都明显增强。

再构建小型 benchmark 并做定量实验：
有机会成为比较完整的计算机/数字文化遗产方向论文。
```

所以你现在最应该凝练成一句话：

> **本工作提出一种面向石窟造像的空间层级约束多模态 GraphRAG 方法，通过构建“文献描述—图像区域—文物对象—空间层级—证据文本”的统一知识图谱，实现文献描述到图像区域的自动定位、图像区域到文献证据的反向检索，以及可追溯的多模态问答。**

这句话就是论文和专利都能用的核心主线。

[1]: https://microsoft.github.io/graphrag/?utm_source=chatgpt.com "Welcome - GraphRAG"
[2]: https://arxiv.org/abs/2508.05318?utm_source=chatgpt.com "mKG-RAG: Multimodal Knowledge Graph-Enhanced RAG for Visual Question Answering"
[3]: https://www.cnipa.gov.cn/art/2024/1/18/art_2199_189877.html?utm_source=chatgpt.com "专利审查指南》（2023）修改解读（四"
[4]: https://arxiv.org/abs/2605.17669?utm_source=chatgpt.com "Multimodal Cultural Heritage Knowledge Graph Extension with Language and Vision Models"
基于知识图谱的工作，基于知识图谱的vqa和grounding