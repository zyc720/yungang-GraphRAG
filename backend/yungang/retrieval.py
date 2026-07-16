"""Cave 38 spatial GraphRAG hierarchy query snippets.

The dictionary-wide multi-level hybrid RAG lives in ``yungang.dictionary_rag``.
These Neo4j snippets remain scoped to the existing single-cave spatial graph.
"""

YUNGANG_HIERARCHY_RELATION_TYPES: tuple[str, ...] = (
    "属于",
    "位于",
    "包含",
    "雕刻有",
    "表现题材",
    "题材包含对象",
    "相邻",
    "对称",
    "手持",
    "伴奏",
    "依据文献",
)

MULTILEVEL_CONTEXT_QUERY = """
// Parameters:
// $entity_ids: elementId list for seed nodes selected by vector/fulltext search
// $max_hops: hierarchy expansion depth, recommended 2 or 3
MATCH (seed)
WHERE elementId(seed) IN $entity_ids
CALL {
  WITH seed
  MATCH path = (seed)-[r:属于|位于|包含|雕刻有|表现题材|题材包含对象|相邻|对称|手持|伴奏|依据文献*0..3]-(context)
  WHERE length(path) <= $max_hops
  RETURN collect(path) AS paths
}
WITH seed, paths
RETURN seed, paths
""".strip()


LEVEL_CLASSIFICATION_PROMPT = """
判断用户问题主要涉及哪个云冈图谱层级，只返回一个英文层级名：
cave, wall, ceiling, region_layer, niche, image_object, theme_story, instrument, evidence, mixed。
""".strip()
