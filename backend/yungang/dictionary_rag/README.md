# 云冈石窟辞典多层混合 RAG

本模块是面向整个云冈石窟的全局问答系统，与 `backend/yungang` 中现有的第 38 窟空间级 GraphRAG 分开：

- 本模块以《云冈石窟辞典》词条表为全局知识源，回答分类、词条和洞窟概览问题。
- 第 38 窟现有模块负责壁面、区域、造像、截图等空间级详细问答。
- 用户询问具体洞窟时，全局系统先回答辞典知识，再返回相应单窟空间级 RAG 的可用状态。

## 检索结构

```text
云冈石窟辞典
├── 分类导航层（15类）
└── 词条层（2444条）
    └── 长词条内部检索块（只存在于索引，不生成证据表）
```

混合排序由以下部分组成：

1. `BAAI/bge-m3` 稠密向量相似度。
2. 面向中文字符和二元词组的 BM25 关键词分数。
3. 分类匹配、规范词条标题、别名和洞窟编号加权。
4. 长词条的命中块按 `entry_id` 聚合，避免同一词条重复占据结果。

## 目录

- `config.py`：路径、BGE-M3、切片和检索权重配置。
- `index.py`：从词条表构建本地向量索引。
- `retriever.py`：分类感知的混合检索与单窟系统提示。
- `generation.py`：引用约束提示词及 OpenAI 兼容生成接口。
- `service.py`：检索和问答服务。
- `api.py`：独立 FastAPI 应用。
- `cli.py`：索引、检索、问答和服务启动命令。

## 构建索引

在仓库根目录运行：

```bash
PYTHONPATH=backend ./.venv/bin/python -m yungang.dictionary_rag build-index
```

首次运行会由 `sentence-transformers` 加载 `BAAI/bge-m3`。模型缓存和生成的索引不会提交到 Git。默认索引目录为：

```text
backend/vector_store/yungang_dictionary
```

如果词条表变化，检索器会检查 SHA-256 并要求重新构建索引。

## 检索和问答

仅检索：

```bash
PYTHONPATH=backend ./.venv/bin/python -m yungang.dictionary_rag retrieve "第38窟有什么特点"
```

没有配置生成模型时，`ask` 会返回带词条引用的抽取式答案：

```bash
PYTHONPATH=backend ./.venv/bin/python -m yungang.dictionary_rag ask "云冈石窟有哪些音乐舞蹈内容"
```

如需生成式回答，可配置任意 OpenAI 兼容服务：

```bash
export YUNGANG_DICTIONARY_LLM_BASE_URL=http://127.0.0.1:8001/v1
export YUNGANG_DICTIONARY_LLM_API_KEY=local-placeholder
export YUNGANG_DICTIONARY_LLM_MODEL=your-local-model
```

不要把真实 API key 写入仓库。

## 独立 API

```bash
PYTHONPATH=backend ./.venv/bin/python -m yungang.dictionary_rag serve --port 8010
```

接口：

- `GET /health`
- `POST /retrieve`
- `POST /ask`

请求示例：

```json
{
  "query": "第38窟有什么特点",
  "top_k": 5,
  "category": null
}
```

该 API 独立运行，没有修改原项目或第 38 窟现有 API 主流程。

## 可选环境变量

- `YUNGANG_DICTIONARY_ENTRIES`
- `YUNGANG_DICTIONARY_INDEX`
- `YUNGANG_DICTIONARY_EMBEDDING_MODEL`，默认 `BAAI/bge-m3`
- `YUNGANG_DICTIONARY_EMBEDDING_DEVICE`
- `YUNGANG_DICTIONARY_EMBEDDING_BATCH_SIZE`
- `YUNGANG_DICTIONARY_EMBEDDING_MAX_LENGTH`
- `YUNGANG_DICTIONARY_CHUNK_CHARS`
- `YUNGANG_DICTIONARY_CHUNK_OVERLAP`
- `YUNGANG_DICTIONARY_DENSE_WEIGHT`
- `YUNGANG_DICTIONARY_LEXICAL_WEIGHT`
- `YUNGANG_DICTIONARY_CANDIDATE_POOL`
