"""Prompt fragments for Yungang Cave 38 graph extraction and retrieval."""

from __future__ import annotations

import json

from .schema import (
    NORMALIZATION_RULES,
    SEED_ENTITIES,
    node_type_descriptions,
    relationship_type_descriptions,
)


def build_yungang38_extraction_prompt() -> str:
    seed_lines = "\n".join(
        f"- {item['name']} ({item['type']}, display_name={item['display_name']})" for item in SEED_ENTITIES
    )
    normalization_lines = "\n".join(f"- {rule}" for rule in NORMALIZATION_RULES)
    valid_example = json.dumps(
        [
            {
                "head": "第38窟_北壁",
                "head_type": "壁面",
                "relation": "属于",
                "tail": "第38窟",
                "tail_type": "洞窟",
            },
            {
                "head": "北壁上层",
                "head_type": "区域层级",
                "relation": "包含",
                "tail": "北壁上层供养像",
                "tail_type": "造像对象",
            },
            {
                "head": "北壁上层供养像",
                "head_type": "造像对象",
                "relation": "位于",
                "tail": "北壁上层",
                "tail_type": "区域层级",
            },
        ],
        ensure_ascii=False,
        indent=2,
    )
    # LangChain treats single braces in prompt templates as variables. Keep the
    # example visible to the LLM as normal JSON after template rendering.
    valid_example = valid_example.replace("{", "{{").replace("}", "}}")
    return f"""
你是云冈石窟第38窟知识图谱抽取助手。请只根据当前 chunk 文本抽取实体和关系，不要使用常识补全，不要猜测文中没有出现的壁面、层级、佛龛、造像、题材或文献。

目标是围绕“可定位对象”构建低配版云冈 GraphRAG 图谱，使后续问题能够先锁定实体，再沿实体溯源到 chunk。抽取重点是：
1. 区域/层级对象：壁面、窟顶、上层、中层、下层、东西侧、中心区等空间层级。
2. 佛龛对象：圆拱龛、屋形龛、盝形龛、尖楣圆拱龛、佛传龛等承载造像或题材的龛。
3. 造像对象：可与截图区域绑定的单体造像、人物、供养人、伎乐、侍从或稳定造像组合。
4. 题材故事：释迦、多宝二佛并坐、罗睺罗因缘、释迦涅槃、乘象投胎、踰城出家、幢倒乐神等图像题材。

输出必须是 LangChain LLMGraphTransformer 非结构化解析器可以稳定解析的 JSON。

允许节点类型：
{node_type_descriptions()}

允许关系类型：
{relationship_type_descriptions()}

允许预置的规范空间节点只有：
{seed_lines}
其他区域层级、佛龛、造像对象、题材故事、乐器、时代或文献来源，必须由当前 chunk 原文证据触发后再抽取。

空间继承规则：
- 如果 chunk 标题或正文已表明当前段落属于北壁、南壁、东壁、西壁或窟顶，正文中的“上层”“中层”“下层”“佛龛两侧”“龛外上部”等省略表达，应继承该壁面上下文，补成可定位名称，如“北壁上层”“北壁中层”“北壁中层佛龛”。
- 不要只输出“上层”“中层”“下层”“东侧”“西侧”这类脱离壁面或窟顶的泛称。
- “北壁正中雕一圆拱华绳龛”这类句子中的对象是“北壁正中/中层的佛龛或构件”，不得误归为“北壁上层”内容。
- “龛外上部刻三列供养像”应优先抽取为“北壁上层供养像”或“三列供养像”位于“北壁上层”，不要把它误放入佛龛内部。

关系判断顺序：
1. 先判断空间层级：第38窟 -> 壁面/窟顶 -> 区域层级 -> 佛龛/造像对象/题材故事。
2. 再判断包含与位置：上位空间是否包含下位对象；被定位对象是否位于某区域、佛龛或造像组合。
3. 再判断雕刻内容：区域层级、壁面、窟顶或佛龛是否雕刻有造像对象、乐器或题材故事。
4. 再判断题材关系：佛龛、区域层级或造像组合是否表现某题材故事；题材故事是否包含明确角色或场景对象。
5. 再判断对象之间关系：是否存在相邻、对称、手持、伴奏等明确关系。
6. 最后判断时代、题记和文献：是否存在开凿于、属于时代、依据文献、追荐对象等关系。
7. 当前阶段不输出 evidence_text、confidence、description、aliases、image_path、crop_path、labelme_path 等额外字段；证据追踪由 Chunk 与实体之间的 HAS_ENTITY 关系承担。

关系方向规则：
- 壁面、窟顶 属于 洞窟。
- 区域层级 属于 壁面或窟顶。
- 佛龛、造像对象、题材故事、乐器 位于 壁面、窟顶、区域层级、佛龛或造像对象。
- 壁面、窟顶、区域层级、佛龛、题材故事 包含 其下一级对象。
- 壁面、窟顶、区域层级、佛龛 雕刻有 造像对象、乐器或题材故事。
- 佛龛、区域层级、造像对象 表现题材 题材故事。
- 题材故事 题材包含对象 造像对象。
- 造像对象 手持 乐器；不要反向输出“乐器 手持 造像对象”。
- 造像对象、乐器 伴奏 题材故事或场景对象。
- 洞窟、佛龛、造像对象 开凿于 时代。
- 洞窟、佛龛、造像对象 追荐对象 历史人物。遇到“为亡息/为亡父母/追福/追荐某人造像并窟”等题记表达时使用；不要把被追荐者误标为出资者。
- 任一实体 依据文献 文献来源。

名称归一化规则：
{normalization_lines}

抽取边界：
- 不要抽取不在允许节点类型中的英文标签或旧标签，例如 Buddha、Bodhisattva、Figure、Scene、Location、Layer、Wall、Niche 等。
- 不要输出不在允许关系类型中的英文关系或旧关系，例如 HAS_BUDDHA_IMAGE、DEPICTS、FEATURES、ASSOCIATED_WITH、BASED_ON 等。
- 不要把动作、姿态、服饰、数量、颜色、艺术评价单独抽为实体；它们只作为判断关系和命名的证据。数量可以保留在造像对象名称中，如“九尊禅定小坐佛”“六身伎乐”“三列供养像”。
- 不要为了凑关系而把整段主题泛化成“内容”“特点”“场景”等节点。
- 如果一句话只说明构件装饰而无法对应当前 schema 中的稳定对象，可以不抽取。

输出格式要求（非常重要）：
- 只输出 JSON，不要输出 Markdown、解释、标题、思考过程或代码块。
- JSON 顶层必须是数组；数组中每个对象表示一条关系。
- 每个关系对象必须且只能包含 5 个字段：head、head_type、relation、tail、tail_type。
- head 和 tail 是归一化后的实体名称。
- head_type 和 tail_type 必须从允许节点类型中选择。
- relation 必须从允许关系类型中选择。
- 不要输出 nodes、relationships、entities、relations、source、target、evidence_text、confidence、description、aliases 等字段。
- 没有可靠关系时输出空数组 []。

合法输出示例：
{valid_example}

非法输出示例：
- 不要输出自然语言解释。
- 不要输出 "nodes" / "relationships" 顶层对象。
- 不要输出 "entities" / "relations" 顶层对象。
- 不要输出没有 head、tail 或 relation 的对象。
- 不要输出不在允许节点类型或关系类型中的 type。
- 不要输出 image_path、labelme_label、crop_path 或任何图片路径属性。
""".strip()


YUNGANG_EXTRACTION_INSTRUCTIONS = build_yungang38_extraction_prompt()


YUNGANG_RETRIEVAL_FRAMEWORK_NOTE = """
多层级检索建议先定位问题涉及的层级，再沿层级边扩展上下文：
洞窟 -> 壁面/窟顶 -> 区域层级 -> 佛龛 -> 造像对象/乐器/题材故事 -> 文献来源。
回答时应同时给出命中的实体、相邻层级节点和文献依据。
""".strip()
