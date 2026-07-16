import asyncio
import json
import logging
import os
import random
import re
import time
import uuid
from statistics import mean
from typing import Any

from datasets import Dataset
from ragas import evaluate
from ragas.dataset_schema import SingleTurnSample
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import SemanticSimilarity, answer_relevancy, faithfulness
from rouge_score import rouge_scorer

from src.QA_integration import QA_RAG
from src.llm import get_llm
from src.shared.common_fn import load_embedding_model


DEFAULT_DATASET_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "jsonl_lib",
    "yg38_beibi_dataset.jsonl",
)

_ENTITY_STOPWORDS = {
    "内容",
    "主要内容",
    "造像",
    "形态",
    "特征",
    "布局",
    "关系",
    "区域",
    "题材",
    "故事",
}


def load_yungang_qa_dataset(
    dataset_path: str = DEFAULT_DATASET_PATH,
    one_random_qa_per_entity: bool = True,
) -> list[dict[str, Any]]:
    qa_items: list[dict[str, Any]] = []
    rng = random.SystemRandom()
    with open(dataset_path, "r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            entity = json.loads(stripped)
            qa_pairs = [
                qa_pair
                for qa_pair in entity.get("qa_pairs", [])
                if (qa_pair.get("question") or "").strip() and (qa_pair.get("answer") or "").strip()
            ]
            if one_random_qa_per_entity and qa_pairs:
                qa_pairs = [rng.choice(qa_pairs)]
            for qa_pair in qa_pairs:
                question = (qa_pair.get("question") or "").strip()
                reference = (qa_pair.get("answer") or "").strip()
                qa_items.append(
                    {
                        "line_no": line_no,
                        "object_id": entity.get("object_id", ""),
                        "object_name": entity.get("object_name", ""),
                        "object_type": entity.get("object_type", ""),
                        "spatial_path": entity.get("spatial_path", ""),
                        "qa_id": qa_pair.get("qa_id", ""),
                        "question_type": qa_pair.get("question_type", ""),
                        "question": question,
                        "reference_answer": reference,
                    }
                )
    return qa_items


def run_yungang_rag_quality_eval(
    graph,
    model: str,
    mode: str,
    embedding_provider: str | None,
    embedding_model: str | None,
    email: str | None = None,
    uri: str | None = None,
    dataset_path: str = DEFAULT_DATASET_PATH,
    max_items: int | None = None,
    progress_callback=None,
    cancel_checker=None,
) -> dict[str, Any]:
    start = time.time()
    qa_items = load_yungang_qa_dataset(dataset_path)
    if max_items and max_items > 0:
        qa_items = qa_items[:max_items]
    if progress_callback:
        progress_callback({"phase": "answering", "completed": 0, "total": len(qa_items), "current_qa_id": ""})

    details: list[dict[str, Any]] = []
    ragas_rows: list[dict[str, Any]] = []
    failed = 0

    for index, item in enumerate(qa_items, start=1):
        if _is_cancel_requested(cancel_checker):
            return _canceled_result(
                dataset_path=dataset_path,
                mode=mode,
                model=model,
                qa_items=qa_items,
                details=details,
                succeeded=len(ragas_rows),
                failed=failed,
                start=start,
            )
        try:
            session_id = f"yungang-rag-eval-{uuid.uuid4().hex}"
            result = QA_RAG(
                graph=graph,
                model=model,
                question=item["question"],
                document_names="[]",
                session_id=session_id,
                mode=mode,
                write_access=False,
                email=email,
                uri=uri,
                embedding_provider=embedding_provider,
                embedding_model=embedding_model,
                summarize_history=False,
            )
            answer = result.get("message", "")
            metric_details = result.get("info", {}).get("metric_details", {})
            context = metric_details.get("contexts", "")
            detail = {
                **item,
                "generated_answer": answer,
                "context": context,
                "error": "",
            }
            details.append(detail)
            ragas_rows.append(
                {
                    "question": item["question"],
                    "answer": answer,
                    "reference": item["reference_answer"],
                    "contexts": [_normalize_context(context)],
                }
            )
            logging.info("Yungang RAG evaluation answered %s/%s: %s", index, len(qa_items), item["qa_id"])
            if progress_callback:
                progress_callback(
                    {
                        "phase": "answering",
                        "completed": index,
                        "total": len(qa_items),
                        "current_qa_id": item["qa_id"],
                    }
                )
        except Exception as exc:
            failed += 1
            logging.exception("Failed to evaluate Yungang QA item %s", item.get("qa_id"))
            details.append(
                {
                    **item,
                    "generated_answer": "",
                    "context": "",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )

    if _is_cancel_requested(cancel_checker):
        return _canceled_result(
            dataset_path=dataset_path,
            mode=mode,
            model=model,
            qa_items=qa_items,
            details=details,
            succeeded=len(ragas_rows),
            failed=failed,
            start=start,
        )
    if progress_callback:
        progress_callback({"phase": "scoring", "completed": len(ragas_rows), "total": len(qa_items), "current_qa_id": ""})
    metric_scores = _safe_ragas_scores(ragas_rows, model, embedding_provider, embedding_model)
    if _is_cancel_requested(cancel_checker):
        return _canceled_result(
            dataset_path=dataset_path,
            mode=mode,
            model=model,
            qa_items=qa_items,
            details=details,
            succeeded=len(ragas_rows),
            failed=failed,
            start=start,
        )
    additional_scores = asyncio.run(
        _safe_additional_scores(ragas_rows, embedding_provider=embedding_provider, embedding_model=embedding_model)
    )
    if _is_cancel_requested(cancel_checker):
        return _canceled_result(
            dataset_path=dataset_path,
            mode=mode,
            model=model,
            qa_items=qa_items,
            details=details,
            succeeded=len(ragas_rows),
            failed=failed,
            start=start,
        )

    _attach_scores(details, metric_scores)
    _attach_scores(details, additional_scores)

    summary = _summarize_scores(details)
    overall_metric_names = [
        "faithfulness",
        "answer_relevancy",
        "context_entity_recall",
        "semantic_score",
        "rouge_score",
    ]
    overall_values = [float(summary[name]) for name in overall_metric_names if isinstance(summary.get(name), (int, float))]
    summary["overall_score"] = round(mean(overall_values), 4) if overall_values else 0

    return {
        "dataset_path": dataset_path,
        "sample_strategy": "one_random_qa_per_entity",
        "mode": mode,
        "model": model,
        "total_questions": len(qa_items),
        "succeeded": len(ragas_rows),
        "failed": failed,
        "elapsed_seconds": round(time.time() - start, 2),
        "summary": summary,
        "details": details,
    }


def _is_cancel_requested(cancel_checker) -> bool:
    try:
        return bool(cancel_checker and cancel_checker())
    except Exception:
        return False


def _canceled_result(
    dataset_path: str,
    mode: str,
    model: str,
    qa_items: list[dict[str, Any]],
    details: list[dict[str, Any]],
    succeeded: int,
    failed: int,
    start: float,
) -> dict[str, Any]:
    return {
        "dataset_path": dataset_path,
        "sample_strategy": "one_random_qa_per_entity",
        "mode": mode,
        "model": model,
        "total_questions": len(qa_items),
        "succeeded": succeeded,
        "failed": failed,
        "elapsed_seconds": round(time.time() - start, 2),
        "summary": {"canceled": "评测已由用户终止。"},
        "details": details,
        "canceled": True,
    }


def _safe_ragas_scores(
    rows: list[dict[str, Any]],
    model: str,
    embedding_provider: str | None,
    embedding_model: str | None,
) -> dict[str, list[float]]:
    if not rows:
        return {}
    try:
        if ("diffbot" in model) or ("ollama" in model):
            raise ValueError(f"Unsupported model for RAGAS evaluation: {model}")
        llm, _, _ = get_llm(model=model)
        embeddings, _ = load_embedding_model(embedding_provider, embedding_model)
        dataset = Dataset.from_list(rows)
        score = evaluate(
            dataset=dataset,
            metrics=[faithfulness, answer_relevancy],
            llm=LangchainLLMWrapper(llm),
            embeddings=embeddings,
        )
        return (
            score.to_pandas()[["faithfulness", "answer_relevancy"]]
            .fillna(0)
            .round(4)
            .to_dict(orient="list")
        )
    except Exception as exc:
        logging.exception("Failed to calculate Yungang RAGAS scores")
        return {"ragas_error": [f"{type(exc).__name__}: {exc}"] * len(rows)}


async def _safe_additional_scores(
    rows: list[dict[str, Any]],
    embedding_provider: str | None,
    embedding_model: str | None,
) -> dict[str, list[float]]:
    if not rows:
        return {}
    try:
        embeddings, _ = load_embedding_model(embedding_provider, embedding_model)
        wrapped_embeddings = LangchainEmbeddingsWrapper(embeddings=embeddings)
        semantic_scorer = SemanticSimilarity()
        semantic_scorer.embeddings = wrapped_embeddings
        rouge_scores: list[float] = []
        semantic_scores: list[float] = []
        entity_recall_scores: list[float] = []
        for row in rows:
            semantic_sample = SingleTurnSample(response=row["answer"], reference=row["reference"])
            rouge_scores.append(round(_chinese_rouge_l_score(row["reference"], row["answer"]), 4))
            semantic_scores.append(round(await semantic_scorer.single_turn_ascore(semantic_sample), 4))
            entity_recall_scores.append(
                round(await _answer_entity_recall_score(row["reference"], row["answer"], wrapped_embeddings), 4)
            )
        return {
            "rouge_score": rouge_scores,
            "semantic_score": semantic_scores,
            "context_entity_recall": entity_recall_scores,
        }
    except Exception as exc:
        logging.exception("Failed to calculate Yungang additional scores")
        return {"additional_metrics_error": [f"{type(exc).__name__}: {exc}"] * len(rows)}


def _attach_scores(details: list[dict[str, Any]], score_dict: dict[str, list[Any]]) -> None:
    if not score_dict:
        return
    successful_index = 0
    for detail in details:
        if detail.get("error"):
            continue
        for metric_name, values in score_dict.items():
            if successful_index < len(values):
                detail[metric_name] = values[successful_index]
        successful_index += 1


def _summarize_scores(details: list[dict[str, Any]]) -> dict[str, float | str]:
    metric_names = [
        "faithfulness",
        "answer_relevancy",
        "context_entity_recall",
        "semantic_score",
        "rouge_score",
    ]
    summary: dict[str, float | str] = {}
    for metric_name in metric_names:
        values = [
            float(detail[metric_name])
            for detail in details
            if isinstance(detail.get(metric_name), (int, float)) and not detail.get("error")
        ]
        if values:
            summary[metric_name] = round(mean(values), 4)

    for detail in details:
        for key in ("ragas_error", "additional_metrics_error"):
            if detail.get(key):
                summary[key] = str(detail[key])
                break
    return summary


def _normalize_context(context: Any) -> str:
    if isinstance(context, str):
        return context
    return json.dumps(context, ensure_ascii=False)


async def _answer_entity_recall_score(
    reference: str,
    answer: str,
    embeddings: LangchainEmbeddingsWrapper | None = None,
) -> float:
    reference_entities = _extract_entity_candidates(reference)
    if not reference_entities:
        return 0
    answer_entities = _extract_entity_candidates(answer)
    if not answer_entities:
        return 0

    matched = 0
    for reference_entity in reference_entities:
        if await _has_matching_entity(reference_entity, answer_entities, embeddings):
            matched += 1
    return matched / len(reference_entities)


async def _has_matching_entity(
    reference_entity: str,
    answer_entities: list[str],
    embeddings: LangchainEmbeddingsWrapper | None,
) -> bool:
    for answer_entity in answer_entities:
        if _entities_match_lexically(reference_entity, answer_entity):
            return True

    if embeddings is None:
        return False

    try:
        reference_vector = await embeddings.embed_text(reference_entity)
        for answer_entity in answer_entities:
            if _has_conflicting_spatial_layer(reference_entity, answer_entity):
                continue
            answer_vector = await embeddings.embed_text(answer_entity)
            if _cosine_similarity(reference_vector, answer_vector) >= 0.72:
                return True
    except Exception:
        logging.exception("Failed to calculate semantic entity similarity")
    return False


def _entities_match_lexically(reference_entity: str, answer_entity: str) -> bool:
    reference_entity = _canonical_entity(reference_entity)
    answer_entity = _canonical_entity(answer_entity)
    if not reference_entity or not answer_entity:
        return False
    if reference_entity == answer_entity:
        return True
    if _has_conflicting_spatial_layer(reference_entity, answer_entity):
        return False
    if min(len(reference_entity), len(answer_entity)) >= 3 and (
        reference_entity in answer_entity or answer_entity in reference_entity
    ):
        return True
    if _char_dice(reference_entity, answer_entity) >= 0.78:
        return True
    return _bigram_dice(reference_entity, answer_entity) >= 0.58


def _has_conflicting_spatial_layer(left: str, right: str) -> bool:
    left_wall, left_layer = _spatial_signature(left)
    right_wall, right_layer = _spatial_signature(right)
    if left_wall and right_wall and left_wall != right_wall:
        return True
    return bool(left_layer and right_layer and left_layer != right_layer)


def _spatial_signature(entity: str) -> tuple[str, str]:
    wall_match = re.search(r"[东南西北]壁|窟顶", entity)
    layer_match = re.search(r"上层|中层|下层", entity)
    return (
        wall_match.group(0) if wall_match else "",
        layer_match.group(0) if layer_match else "",
    )


def _extract_entity_candidates(text: str) -> list[str]:
    compact_text = _compact_entity_text(text)
    if not compact_text:
        return []

    candidates: list[str] = []
    for term in _entity_lexicon():
        if term and term in compact_text:
            candidates.append(term)

    patterns = [
        r"北壁(?:上层|中层|下层)?|南壁(?:上层|中层|下层)?|东壁(?:上层|中层|下层)?|西壁(?:上层|中层|下层)?|窟顶|主龛|佛龛|龛楣|龛内|龛外|东侧|西侧",
        r"释迦[、,，和及与]*多宝(?:佛)?(?:并坐(?:像|主尊)?)?|释迦(?:佛)?|多宝(?:佛)?|罗睺罗(?:因缘故事|故事)?",
        r"释迦涅槃(?:主像|像|故事)?|涅槃(?:主像|像|故事)?",
        r"乘象投胎(?:菩萨)?|踰城出家(?:太子)?|逾城出家(?:太子)?|幢倒乐神|百戏世俗供养题材",
        r"[一二三四五六七八九十两0-9]+(?:列|尊|身|个|名)?(?:供养人像|供养像|供养人|禅定小坐佛|小坐佛|弟子|菩萨|伎乐|乐神)",
        r"(?:男|女)?供养(?:人像|像|人)|禅定小坐佛|小坐佛|倚坐佛|立菩萨|胁侍菩萨|跪童子|胡跪童子|童子|须跋陀罗|持香炉弟子|托钵弟子|持伞侍从|僮仆|随侍|弟子|伎乐|乐神",
        r"铭记|铭刻|主尊|佛像|菩萨|坐佛",
    ]
    for pattern in patterns:
        candidates.extend(re.findall(pattern, compact_text))

    return _dedupe_entities([_canonical_entity(candidate) for candidate in candidates])


def _entity_lexicon() -> list[str]:
    terms = {
        "北壁上层",
        "北壁中层",
        "北壁下层",
        "三列供养像",
        "供养像",
        "供养人像",
        "供养人",
        "释迦",
        "多宝",
        "释迦多宝并坐像",
        "禅定小坐佛",
        "九尊禅定小坐佛",
        "胁侍菩萨",
        "倚坐佛",
        "胡跪童子",
        "跪童子",
        "立菩萨",
        "释迦涅槃像",
        "涅槃像",
        "五弟子",
        "举哀弟子",
        "须跋陀罗",
        "六身伎乐",
        "幢倒乐神",
        "伴奏伎乐",
        "乘象投胎",
        "踰城出家",
        "逾城出家",
        "男供养人",
        "女供养人",
        "持香炉弟子",
        "托钵弟子",
        "僮仆",
        "随侍",
        "罗睺罗因缘故事",
        "释迦涅槃故事",
    }
    try:
        with open(DEFAULT_DATASET_PATH, "r", encoding="utf-8") as file:
            for line in file:
                if not line.strip():
                    continue
                entity = json.loads(line)
                for value in (entity.get("object_name", ""), entity.get("spatial_path", "")):
                    for part in re.split(r"[>/,，、\s]+", value):
                        canonical = _canonical_entity(part)
                        if len(canonical) >= 2:
                            terms.add(canonical)
    except Exception:
        logging.exception("Failed to load Yungang entity lexicon")
    return sorted((_canonical_entity(term) for term in terms), key=len, reverse=True)


def _dedupe_entities(candidates: list[str]) -> list[str]:
    result: list[str] = []
    for candidate in sorted({candidate for candidate in candidates if candidate}, key=len, reverse=True):
        if candidate in _ENTITY_STOPWORDS:
            continue
        if any(len(candidate) >= 2 and candidate in existing and not _has_conflicting_spatial_layer(candidate, existing) for existing in result):
            continue
        result.append(candidate)
    return sorted(result)


def _canonical_entity(entity: str) -> str:
    normalized = _compact_entity_text(entity)
    replacements = {
        "逾城": "踰城",
        "供养人像": "供养像",
        "供养人": "供养像",
        "释迦佛": "释迦",
        "多宝佛": "多宝",
        "释迦涅槃主像": "涅槃像",
        "释迦涅槃像": "涅槃像",
        "涅槃主像": "涅槃像",
        "罗睺罗故事": "罗睺罗因缘故事",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    normalized = re.sub(r"^[一二三四五六七八九十两0-9]+(?:列|尊|身|个|名)?", "", normalized)
    normalized = re.sub(r"^(主要是|主要为|包括|雕刻|刻出|刻有|内雕|外雕|正中|两侧|下层|上层|中层)", "", normalized)
    return normalized.strip()


def _compact_entity_text(text: str) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9_]", "", text or "")


def _char_dice(left: str, right: str) -> float:
    left_chars = set(left)
    right_chars = set(right)
    if not left_chars or not right_chars:
        return 0
    return 2 * len(left_chars & right_chars) / (len(left_chars) + len(right_chars))


def _bigram_dice(left: str, right: str) -> float:
    left_bigrams = _bigrams(left)
    right_bigrams = _bigrams(right)
    if not left_bigrams or not right_bigrams:
        return 0
    return 2 * len(left_bigrams & right_bigrams) / (len(left_bigrams) + len(right_bigrams))


def _bigrams(text: str) -> set[str]:
    if len(text) < 2:
        return {text} if text else set()
    return {text[index : index + 2] for index in range(len(text) - 1)}


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    numerator = sum(left_value * right_value for left_value, right_value in zip(left, right))
    left_norm = sum(value * value for value in left) ** 0.5
    right_norm = sum(value * value for value in right) ** 0.5
    if not left_norm or not right_norm:
        return 0
    return numerator / (left_norm * right_norm)


def _chinese_rouge_l_score(reference: str, answer: str) -> float:
    scorer = rouge_scorer.RougeScorer(["rougeL"], tokenizer=_ChineseRougeTokenizer())
    return scorer.score(reference or "", answer or "")["rougeL"].fmeasure


class _ChineseRougeTokenizer:
    def tokenize(self, text: str) -> list[str]:
        tokens: list[str] = []
        ascii_buffer: list[str] = []

        def flush_ascii_buffer() -> None:
            if ascii_buffer:
                tokens.append("".join(ascii_buffer).lower())
                ascii_buffer.clear()

        for char in text or "":
            if "\u4e00" <= char <= "\u9fff":
                flush_ascii_buffer()
                tokens.append(char)
                continue
            if char.isalnum() or char == "_":
                ascii_buffer.append(char)
                continue
            flush_ascii_buffer()

        flush_ascii_buffer()
        return tokens

