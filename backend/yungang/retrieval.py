"""Baseline query snippets for future multi-level GraphRAG retrieval.

These snippets are not wired into chat yet. They document the intended
retrieval direction: start from semantically matched entities/chunks, then
expand through Yungang hierarchy edges to gather surrounding context.
"""

YUNGANG_HIERARCHY_RELATION_TYPES: tuple[str, ...] = (
    "包含",
    "对应",
    "表现",
    "记载",
    "描述",
    "标注",
)

MULTILEVEL_CONTEXT_QUERY = """
// Parameters:
// $entity_ids: elementId list for seed nodes selected by vector/fulltext search
// $max_hops: hierarchy expansion depth, recommended 2 or 3
MATCH (seed)
WHERE elementId(seed) IN $entity_ids
CALL {
  WITH seed
  MATCH path = (seed)-[r:包含|对应|表现|记载|描述|标注*0..3]-(context)
  WHERE length(path) <= $max_hops
  RETURN collect(path) AS paths
}
WITH seed, paths
RETURN seed, paths
""".strip()


LEVEL_CLASSIFICATION_PROMPT = """
判断用户问题主要涉及哪个云冈图谱层级，只返回一个英文层级名：
cave, wall, niche, statue, region, evidence, context, mixed。
""".strip()

