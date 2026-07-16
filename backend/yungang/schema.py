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
    NodeTypeSpec("区域层级", "壁面或窟顶中的上层、中层、下层、龛下部、东西侧、中心区、四周区等可定位局部区域。", ("北壁上层", "北壁中层", "北壁下层", "南壁东侧上层", "窟顶中心莲花区"), "不要把单体造像、造像组合、纯题材名或泛称方位词误标为区域层级；不要只输出“上层”“下层”。"),
    NodeTypeSpec("佛龛", "圆拱龛、屋形龛、盝形龛、尖楣圆拱龛、佛传龛等承载造像或题材的龛。", ("尖楣圆拱龛", "佛传龛", "盝形龛"), "不要把龛楣、龛柱等构件或龛内造像误标为佛龛。"),
    NodeTypeSpec("造像对象", "可与截图区域绑定的单体造像、人物、神仙胁侍、供养人、伎乐或稳定造像组合。", ("释迦佛、多宝佛", "供养像", "六身伎乐", "男供养人、持香炉弟子、僮仆"), "不要把抽象题材、故事名、文献名、服饰动作或单独乐器误标为造像对象。"),
    NodeTypeSpec("题材故事", "佛传、因缘、本生、涅槃、供养、世俗百戏、净土或说法等图像题材和故事。", ("释迦、多宝二佛并坐题材", "罗睺罗因缘故事", "释迦涅槃故事", "幢倒乐神 / 百戏世俗供养题材"), "不要把单个角色、单个造像组合或普通动作误标为题材故事。"),
    NodeTypeSpec("乐器", "图像中出现或文献描述的乐器。", ("琵琶", "箜篌", "鼓", "笛"), "不要把演奏者、音乐题材或音乐树整体误标为乐器。"),
    NodeTypeSpec("历史人物", "文献中明确出现的历史人物、开凿者、出资者、研究者或著录者。", ("昙曜", "供养人姓名", "研究者姓名"), "不要把佛、菩萨、故事角色或身份泛称误标为历史人物。"),
    NodeTypeSpec("时代", "朝代、时期、年代或开凿阶段。", ("北魏", "太和年间", "5世纪"), "不要把风格描述、页码或普通时间副词误标为时代。"),
    NodeTypeSpec("文献来源", "佛经、佛典、研究文献、脚注来源或明确出处。", ("《法华经》", "《杂宝藏经》", "第38窟的形制与雕刻艺术"), "不要把普通描述句、页码或没有出处功能的名词误标为文献来源。"),
)


RELATION_TYPES: tuple[RelationTypeSpec, ...] = (
    RelationTypeSpec("属于", "实体归属于更大的空间、类别或对象。", "从部分/个体指向整体/类别，如 第38窟_北壁 -> 第38窟。", ("A 是否属于 B？", "B 是否是 A 的上位对象？")),
    RelationTypeSpec("位于", "造像对象、佛龛、题材故事或局部区域位于某壁面、窟顶、区域层级或佛龛中。", "从被定位对象指向承载空间，如 北壁上层供养像 -> 北壁上层。", ("A 是否位于 B？", "B 是否承载 A？")),
    RelationTypeSpec("包含", "空间、区域层级、佛龛或题材故事包含其下一级对象。", "从承载对象指向被包含对象，如 北壁中层 -> 北壁中层尖楣圆拱龛。", ("A 是否包含 B？", "B 是否是 A 的组成对象？")),
    RelationTypeSpec("雕刻有", "空间、区域层级或佛龛上雕刻有可见造像对象、乐器或题材对象。", "从承载对象指向被雕刻对象，如 北壁中层尖楣圆拱龛 -> 释迦佛、多宝佛。", ("A 是否雕刻有 B？", "B 是否出现在 A 的雕刻内容中？")),
    RelationTypeSpec("表现题材", "造像对象、佛龛、区域层级或壁面表现某题材故事。", "从承载图像的对象指向题材故事，如 释迦佛、多宝佛 -> 释迦、多宝二佛并坐题材。", ("A 是否表现/描绘 B？", "B 是否是 A 的图像题材？")),
    RelationTypeSpec("题材包含对象", "题材故事由某些角色、造像组合或场景对象构成。", "从题材故事指向构成该题材的造像对象，如 释迦涅槃故事 -> 释迦涅槃主像。", ("A 题材是否包含 B 对象？", "B 是否是 A 故事的角色或场景？")),
    RelationTypeSpec("相邻", "两个对象在同一空间中左右、上下或两侧相邻。", "从被描述对象指向参照对象；方向无法确定时只保留一条，不要双向重复。", ("A 是否在 B 左右或上下相邻？", "A 与 B 是否同处一个局部构图？")),
    RelationTypeSpec("对称", "两个对象在同一空间中构成东西、南北或两侧对称。", "任选稳定方向输出一条，不要重复双向。", ("A 与 B 是否对称？", "文本是否出现两侧、对称、东侧/西侧对应？")),
    RelationTypeSpec("开凿于", "洞窟、佛龛或造像的开凿时代。", "从被开凿对象指向时代。", ("A 是否开凿于 B？", "文本是否给出明确年代或时代？")),
    RelationTypeSpec("手持", "人物或造像手持某物，当前主要用于乐器。", "从持有者指向所持对象。", ("A 是否手持 B？", "B 是否是乐器或器物？")),
    RelationTypeSpec("伴奏", "乐器、乐人或伎乐形象参与某题材、仪式或场景的伴奏。", "从乐器/演奏者/伎乐对象指向被伴奏的题材或场景。", ("A 是否为 B 伴奏？", "A 是否出现在音乐/伎乐语境中？")),
    RelationTypeSpec("追荐对象", "题记、造像或洞窟明确说明为某位亡者、亲属或追荐对象而造。", "从被建造或造像对象指向被追荐人物，如 第38窟 -> 吴天恩。", ("A 是否为 B 而造？", "文本是否出现为亡息、为亡父母、追福、追荐等表达？")),
    RelationTypeSpec("属于时代", "人物、题材、造像对象、佛龛或文献归属于某时代。", "从对象指向时代。", ("A 是否属于 B 时代？", "文本是否给出时代归属？")),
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
    "北壁上层、北壁中层、北壁下层、南壁东侧上层等带有层级或方位的局部对象保留为区域层级节点，不要归一成壁面节点",
    "佛、菩萨、弟子、童子、供养人、伎乐、侍从及其稳定组合优先归为造像对象",
    "佛传、因缘、本生、涅槃、乘象投胎、踰城出家、降魔成道、音乐树供养等归为题材故事",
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
    "区域层级",
    "佛龛",
    "造像对象",
    "题材故事",
    "乐器",
    "北魏",
    "文献来源",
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
