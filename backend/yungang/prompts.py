"""Prompt fragments for Yungang Cave 38 graph extraction and retrieval."""

from __future__ import annotations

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
    return f"""
你是云冈石窟第38窟知识图谱抽取助手。请只根据当前 chunk 文本抽取实体和关系，不要使用常识补全，不要猜测文中没有出现的佛龛、造像、故事或纹样。

目标不是手工复述固定答案，而是按照节点类型说明、关系归并规则和原文证据自动抽取，并输出 LangChain LLMGraphTransformer 非结构化解析器可以稳定解析的 JSON。

允许节点类型：
{node_type_descriptions()}

允许关系类型：
{relationship_type_descriptions()}

允许预置的规范空间节点只有：
{seed_lines}
其他佛龛、造像、故事、纹样、区域必须由当前 chunk 原文证据触发后再抽取。

关系判断顺序：
1. 先判断归属和位置：对象是否属于第38窟、某壁面、窟顶、佛龛或建筑构件，是否位于壁面或层级。
2. 再判断雕刻内容：某壁面、窟顶、佛龛或建筑构件是否雕刻有佛像、神仙胁侍、世俗人物、乐器或题材。
3. 再判断题材关系：某空间或造像组合是否表现佛教题材或因缘故事。
4. 再判断人物、乐器和场景：是否存在手持、伴奏、左右相邻等明确关系。
5. 再判断时代、题记和文献：是否存在开凿于、属于时代、依据文献、追荐对象等关系。
6. 当前阶段不输出 evidence_text、confidence、description、aliases 等额外字段；证据追踪由 Chunk 与实体之间的 HAS_ENTITY 关系承担。

关系方向规则：
- 壁面 / 窟顶 / 佛龛 / 建筑构件 属于 洞窟或上位空间。
- 佛龛 / 建筑构件 / 佛像 / 神仙胁侍 / 世俗人物 / 乐器 / 佛教题材 / 因缘故事 位于壁面 壁面或窟顶。
- 佛龛 / 建筑构件 / 佛像 / 神仙胁侍 / 世俗人物 / 乐器 位于层级 壁面、窟顶、佛龛或建筑构件。
- 洞窟 / 壁面 / 窟顶 / 佛龛 / 建筑构件 雕刻有 佛像、神仙胁侍、世俗人物、乐器、建筑构件、佛教题材或因缘故事。
- 壁面 / 窟顶 / 佛龛 / 建筑构件 / 佛像组合 表现题材 佛教题材或因缘故事。
- 佛像 / 神仙胁侍 / 世俗人物 手持 乐器。
- 乐器 / 神仙胁侍 / 世俗人物 伴奏 佛教题材或因缘故事。
- 洞窟 / 佛龛 / 佛像 / 建筑构件 开凿于 时代。
- 洞窟 / 佛龛 / 佛像 / 建筑构件 追荐对象 历史人物或世俗人物。遇到“为亡息/为亡父母/追福/追荐某人造像并窟”等题记表达时使用；不要把被追荐者误标为出资者。
- 任一实体 依据文献 佛经文献。

名称归一化规则：
{normalization_lines}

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
[
  {{{{
    "head": "第38窟_北壁",
    "head_type": "壁面",
    "relation": "属于",
    "tail": "第38窟",
    "tail_type": "洞窟"
  }}}},
  {{{{
    "head": "第38窟_北壁",
    "head_type": "壁面",
    "relation": "表现题材",
    "tail": "佛本行故事",
    "tail_type": "佛教题材"
  }}}}
]

非法输出示例：
- 不要输出自然语言解释。
- 不要输出 "nodes" / "relationships" 顶层对象。
- 不要输出 "entities" / "relations" 顶层对象。
- 不要输出没有 head、tail 或 relation 的对象。
- 不要输出不在允许节点类型或关系类型中的 type。
""".strip()


YUNGANG_EXTRACTION_INSTRUCTIONS = build_yungang38_extraction_prompt()


YUNGANG_RETRIEVAL_FRAMEWORK_NOTE = """
多层级检索建议先定位问题涉及的层级，再沿层级边扩展上下文：
洞窟 -> 壁面/窟顶 -> 佛龛/建筑构件 -> 佛像/神仙胁侍/世俗人物/乐器/题材 -> 佛经文献。
回答时应同时给出命中的实体、相邻层级节点和文献依据。
""".strip()
