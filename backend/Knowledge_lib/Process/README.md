# 云冈辞典词条表处理流程

本目录将 `../云冈石窟辞典.md` 的正文转换为一个适用于分类式多层混合 RAG 的词条表。流程完全确定性运行，不调用 LLM，也不改写辞典正文。

## 输出文件

处理结果位于 `../output`，只生成：

- `dictionary_entries.jsonl`：15 类目录下的完整词条及检索元数据。

输出属于真实辞典的衍生数据，已通过 `.gitignore` 排除，不得提交。旧版的四类 `evidence_*.jsonl` 和 `manifest.json` 会在构建时自动删除。

## 词条字段

- `entry_id`：基于分类和规范标题生成的稳定 ID。
- `category`：原书一级分类。
- `entry_title`：去除拼音并规范空格后的词条标题。
- `aliases`：正文明确给出的别名，以及洞窟编号常用写法。
- `hierarchy_path`：`云冈石窟辞典 → 分类 → 词条` 三层路径。
- `cave_ids`：标题和正文明确提到的规范洞窟编号，用于跨分类过滤。
- `related_entries`：正文通过“见某条”或“参见某条”明确引用的词条。
- `is_cave_entry`：标题本身是否为洞窟编号。
- `detail_rag`：洞窟词条对应的单窟空间级 RAG 名称及可用状态；第 38 窟为 `available`，其他洞窟为 `planned`。
- `text`：完整词条正文。
- `source`：书名及 Markdown 来源行号。

短词条可直接建立全文索引和向量索引。长词条如需切片，应在索引阶段生成内部检索块，并通过 `entry_id` 回到完整词条，不再持久化为证据表。

## 运行

在仓库根目录执行：

```bash
./.venv/bin/python backend/Knowledge_lib/Process/build_knowledge_base.py
./.venv/bin/python backend/Knowledge_lib/Process/validate_output.py
./.venv/bin/python -m unittest backend/Knowledge_lib/Process/test_pipeline.py
```

## 处理约束

- 一级分类直接继承原书，不交给 LLM 判断。
- 子标题生成规范标题和稳定词条 ID。
- 别名、洞窟编号和关联词条只由明确文本模式提取，不推测隐含关系。
- 当前 Markdown 没有可靠的逐段页码映射，因此只保留可验证的来源行号。
- `detail_rag` 只表示单窟系统的入口状态，不代表对应专题文献已经导入主系统。
