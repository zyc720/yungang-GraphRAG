"""Descriptive schema for Yungang Cave 38 graph extraction."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NodeTypeSpec:
    label: str
    definition: str
    examples: tuple[str, ...]
    exclude: str


@dataclass(frozen=True)
class RelationTypeSpec:
    relation: str
    definition: str
    direction_rule: str
    heuristic_questions: tuple[str, ...]


NODE_TYPES: tuple[NodeTypeSpec, ...] = (
    NodeTypeSpec("洞窟", "第38窟整体及与整窟直接相关的描述对象。", ("第38窟",), "不要把其他洞窟、泛称石窟群或普通地点误标为洞窟。"),
    NodeTypeSpec("壁面", "第38窟内的东壁、西壁、南壁、北壁等壁面空间单元。", ("第38窟_北壁", "第38窟_南壁", "第38窟_东壁", "第38窟_西壁"), "不要把窟顶、佛龛、局部层位或单体造像误标为壁面。"),
    NodeTypeSpec("窟顶", "第38窟顶部空间及其藻井、顶部构图所在的空间单元。", ("第38窟_窟顶", "窟顶"), "不要把普通壁面或佛龛顶部误标为窟顶。"),
    NodeTypeSpec("佛龛", "佛龛、龛、尖楣圆拱龛、屋形龛、帷幕龛等承载造像或题材的空间单元。", ("圆拱华绳龛", "屋形龛", "盝形龛", "佛龛"), "不要把普通墙面、纹样或造像组合误标为佛龛。"),
    NodeTypeSpec("建筑构件", "门、柱、梁、斗拱、龛楣、帐形构件、藻井等建筑或仿建筑构件。", ("窟门", "龛楣", "方格平棊藻井", "宝帐"), "不要把佛像、人物、乐器或故事题材误标为建筑构件。"),
    NodeTypeSpec("佛像", "佛、菩萨、弟子、力士等佛教造像主体。", ("释迦佛", "多宝佛", "弥勒菩萨", "胁侍菩萨", "力士"), "不要把飞天、供养人、历史人物或纯题材名误标为佛像。"),
    NodeTypeSpec("神仙胁侍", "飞天、天人、伎乐天、神王、天王、护法等神仙或胁侍形象。", ("飞天", "伎乐天", "天王", "护法神"), "不要把世俗供养人、历史人物或普通佛像误标为神仙胁侍。"),
    NodeTypeSpec("世俗人物", "供养人、工匠、乐人等非佛教尊像的世俗人物形象。", ("供养人", "乐人", "工匠"), "不要把佛、菩萨、飞天或明确历史人物误标为世俗人物。"),
    NodeTypeSpec("乐器", "图像中出现或文献描述的乐器。", ("琵琶", "箜篌", "鼓", "笛"), "不要把演奏者、音乐题材或音乐树整体误标为乐器。"),
    NodeTypeSpec("佛教题材", "佛传、净土、说法、涅槃等佛教图像题材或主题。", ("佛本行故事", "释迦涅槃", "说法图", "净土题材"), "不要把单个角色名、普通动作或经名误标为佛教题材。"),
    NodeTypeSpec("因缘故事", "文本明确称为因缘、本生、譬喻等叙事性佛教故事的题材。", ("罗睺罗因缘故事", "本生故事", "因缘故事"), "不要把泛称佛教题材或无叙事证据的主题误标为因缘故事。"),
    NodeTypeSpec("历史人物", "文献中明确出现的历史人物、开凿者、出资者、研究者或著录者。", ("昙曜", "供养人姓名", "研究者姓名"), "不要把佛、菩萨、故事角色或身份泛称误标为历史人物。"),
    NodeTypeSpec("时代", "朝代、时期、年代或开凿阶段。", ("北魏", "太和年间", "5世纪"), "不要把风格描述、页码或普通时间副词误标为时代。"),
    NodeTypeSpec("佛经文献", "佛经、佛典、经文名、文献依据或明确出处。", ("《法华经》", "《佛本行集经》", "相关文献"), "不要把没有出处功能的普通名词或研究数据文件误标为佛经文献。"),
)


RELATION_TYPES: tuple[RelationTypeSpec, ...] = (
    RelationTypeSpec("属于", "实体归属于更大的空间、类别或对象。", "从部分/个体指向整体/类别，如 第38窟_北壁 -> 第38窟。", ("A 是否属于 B？", "B 是否是 A 的上位对象？")),
    RelationTypeSpec("开凿于", "洞窟、佛龛或造像的开凿时代。", "从被开凿对象指向时代。", ("A 是否开凿于 B？", "文本是否给出明确年代或时代？")),
    RelationTypeSpec("位于壁面", "对象位于某一壁面或窟顶。", "从被定位对象指向壁面或窟顶。", ("A 是否位于某壁/窟顶？", "文本是否使用在、位于、见于等位置表达？")),
    RelationTypeSpec("位于层级", "对象位于某壁面或佛龛的上层、下层、中部、左右侧等层级方位。", "从被定位对象指向承载该层级的空间或对象；层级词保留在实体名称中。", ("A 是否处于某层级或局部方位？", "层级是否有明确文本证据？")),
    RelationTypeSpec("左右相邻", "两个对象在同一空间中左右相邻或左右对应。", "按原文方向，从被描述对象指向参照对象；无法判断左右方向时任选一向但不要重复双向。", ("A 是否在 B 左/右侧？", "A 与 B 是否相邻？")),
    RelationTypeSpec("雕刻有", "空间、佛龛或构件上雕刻有造像、人物、乐器、构件或题材。", "从承载对象指向被雕刻对象。", ("A 是否雕刻有 B？", "B 是否出现在 A 的雕刻内容中？")),
    RelationTypeSpec("表现题材", "壁面、佛龛、造像组合或构件表现某佛教题材或因缘故事。", "从承载图像的对象指向题材。", ("A 是否表现/描绘 B？", "B 是否是 A 的图像题材？")),
    RelationTypeSpec("手持", "人物或造像手持某物，当前主要用于乐器。", "从持有者指向所持对象。", ("A 是否手持 B？", "B 是否是乐器或器物？")),
    RelationTypeSpec("伴奏", "乐器、乐人或伎乐形象参与某题材、仪式或场景的伴奏。", "从乐器/演奏者指向被伴奏的题材或场景。", ("A 是否为 B 伴奏？", "A 是否出现在音乐/伎乐语境中？")),
    RelationTypeSpec("追荐对象", "题记、造像或洞窟明确说明为某位亡者、亲属或追荐对象而造。", "从被建造或造像对象指向被追荐人物，如 第38窟 -> 吴天恩。", ("A 是否为 B 而造？", "文本是否出现为亡息、为亡父母、追福、追荐等表达？")),
    RelationTypeSpec("属于时代", "人物、题材、佛像、构件或文献归属于某时代。", "从对象指向时代。", ("A 是否属于 B 时代？", "文本是否给出时代归属？")),
    RelationTypeSpec("依据文献", "实体、题材或关系依据某佛经文献或研究文献。", "从被说明对象指向文献。", ("A 是否依据 B？", "B 是否为经文或文献出处？")),
)


SEED_ENTITIES: tuple[dict[str, str], ...] = (
    {"name": "第38窟", "type": "洞窟", "display_name": "第38窟"},
    {"name": "第38窟_北壁", "type": "壁面", "display_name": "北壁"},
    {"name": "第38窟_南壁", "type": "壁面", "display_name": "南壁"},
    {"name": "第38窟_东壁", "type": "壁面", "display_name": "东壁"},
    {"name": "第38窟_西壁", "type": "壁面", "display_name": "西壁"},
    {"name": "第38窟_窟顶", "type": "窟顶", "display_name": "窟顶"},
)


NORMALIZATION_RULES: tuple[str, ...] = (
    "38窟、第三十八窟 -> 第38窟",
    "北璧 -> 北壁；南璧 -> 南壁；东璧 -> 东壁；西璧 -> 西壁",
    "北壁、南壁、东壁、西壁在指第38窟空间时归一为第38窟_北壁、第38窟_南壁、第38窟_东壁、第38窟_西壁",
    "窟顶在指第38窟顶部时归一为第38窟_窟顶",
    "涅架 -> 涅槃；释迎 -> 释迦",
    "归一化只修异常 OCR 或常见别名，不补充文本没有证据的实体",
)


EVALUATION_KEYWORDS: tuple[str, ...] = (
    "第38窟",
    "北壁",
    "南壁",
    "东壁",
    "西壁",
    "窟顶",
    "佛龛",
    "佛像",
    "飞天",
    "供养人",
    "乐器",
    "佛教题材",
    "因缘故事",
    "北魏",
    "佛经",
)


def allowed_node_labels() -> tuple[str, ...]:
    return tuple(spec.label for spec in NODE_TYPES)


def allowed_relationship_types() -> tuple[str, ...]:
    return tuple(spec.relation for spec in RELATION_TYPES)


def allowed_nodes_csv() -> str:
    return ",".join(allowed_node_labels())


def allowed_relationships_csv() -> str:
    return ",".join(allowed_relationship_types())


def node_type_descriptions() -> str:
    lines = []
    for spec in NODE_TYPES:
        lines.append(
            f"- {spec.label}：{spec.definition} 典型例子：{', '.join(spec.examples)}。不应抽取：{spec.exclude}"
        )
    return "\n".join(lines)


def relationship_type_descriptions() -> str:
    lines = []
    for spec in RELATION_TYPES:
        questions = "；".join(spec.heuristic_questions)
        lines.append(
            f"- {spec.relation}：{spec.definition} 方向：{spec.direction_rule} 判断问题：{questions}"
        )
    return "\n".join(lines)
