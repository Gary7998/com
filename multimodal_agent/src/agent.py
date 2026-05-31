from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AppConfig
from .policy_retriever import PolicyRetriever
from .question_router import normalize_question, route_question
from .retriever import ChromaRetriever, SearchResult
from .utils import detect_response_language, load_prompt
from .vl_client import VLClient


@dataclass
class ConversationState:
    session_id: str = "default"
    product_model: str = ""
    last_intent: str = ""
    last_entities: dict[str, str] = field(default_factory=dict)
    last_sources: list[str] = field(default_factory=list)
    turns: list[dict[str, str]] = field(default_factory=list)


class IntentAnalyzer:
    def __init__(self, config: AppConfig, vl_client: VLClient | None = None):
        self.config = config
        self.vl_client = vl_client

    def analyze(self, question: str, image_paths: list[str] | None = None, state: ConversationState | None = None) -> dict[str, Any]:
        if self.vl_client is None:
            return self._fallback_intent(question, image_paths, state)

        prompt = (
            load_prompt(self.config.paths.prompts_dir, "intent.txt")
            .replace("{user_message}", question)
            .replace("{conversation_state}", _state_prompt_payload(state))
        )
        raw = self.vl_client.generate(prompt, image_paths=image_paths, max_new_tokens=256, temperature=0.1)
        return self._parse_json_or_fallback(raw, question, image_paths, state)

    def _fallback_intent(self, question: str, image_paths: list[str] | None, state: ConversationState | None) -> dict[str, Any]:
        route_info = route_question(question)
        inherited_terms = []
        if state:
            inherited_terms.extend(value for value in state.last_entities.values() if value)
            if state.product_model:
                inherited_terms.append(state.product_model)
        search_query = " ".join(
            [
                normalize_question(question),
                route_info.get("manual_hint", ""),
                *inherited_terms,
            ]
        ).strip()
        return {
            "intent": question[:80],
            "question_type": route_info.get("question_type") or "其他",
            "image_description": "有图片，待多模态模型补充描述" if image_paths else "无",
            "search_queries": [search_query],
            "answer_format": "步骤说明",
            **route_info,
        }

    def _parse_json_or_fallback(self, raw: str, question: str, image_paths: list[str] | None, state: ConversationState | None) -> dict[str, Any]:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            fallback = self._fallback_intent(question, image_paths, state)
            fallback["raw_model_output"] = raw
            return fallback
        if not isinstance(parsed, dict):
            parsed = self._fallback_intent(question, image_paths, state)
            parsed["raw_model_output"] = raw
            return parsed
        return _merge_route_info(parsed, question)


class AnswerGenerator:
    def __init__(self, config: AppConfig, vl_client: VLClient | None = None):
        self.config = config
        self.vl_client = vl_client

    def generate(self, question: str, intent: dict[str, Any], evidence: list[SearchResult]) -> str:
        if self.vl_client is None:
            return self._evidence_template(question, evidence)

        prompt = (
            load_prompt(self.config.paths.prompts_dir, "rag_answer.txt")
            .replace("{question}", question)
            .replace("{intent_json}", json.dumps(intent, ensure_ascii=False))
            .replace("{evidence}", self._format_evidence(evidence))
            .replace("{response_language}", detect_response_language(question))
        )
        return self.vl_client.generate(prompt, max_new_tokens=self.config.generation.max_new_tokens, temperature=0.1)

    def _evidence_template(self, question: str, evidence: list[SearchResult]) -> str:
        if not evidence:
            if detect_response_language(question) == "English":
                return "Conclusion: The knowledge base did not contain enough relevant information. Please provide the product model, error code, order status, or a clearer picture."
            return "结论：知识库中未找到足够相关的信息。处理步骤：1. 请补充产品型号、故障代码、订单状态、部件位置或更清晰图片。注意事项：不要在信息不足时自行拆修或继续使用异常商品。"
        top = evidence[0]
        if top.metadata.get("type") == "policy":
            return self._policy_template(question, evidence)
        if detect_response_language(question) == "English":
            return self._english_manual_template(question, evidence)
        sources = self._source_lines(evidence)
        images = self._image_lines(evidence)
        evidence_lines = _manual_evidence_lines(evidence, question, max_chars=420)
        return (
            f"结论：针对“{normalize_question(question)[:80]}”，根据已检索到的手册内容，可按下面说明处理。\n\n"
            f"处理步骤：\n{evidence_lines}\n\n"
            f"{images}"
            f"注意事项：涉及安装、拆卸、维修、清洁或用电操作时，请先断电并按手册安全要求执行。\n\n"
            f"参考来源：\n{sources}"
        ).strip()

    def _policy_template(self, question: str, evidence: list[SearchResult]) -> str:
        sources = self._source_lines(evidence)
        lines = []
        for index, item in enumerate(evidence, start=1):
            title = item.metadata.get("title_path", "政策")
            text = _localized_evidence_text(item.text, question)
            lines.append(f"{index}. {title}：{text[:420]}")
        return (
            f"结论：针对“{normalize_question(question)[:80]}”，应按客服政策处理，先确认订单状态和证据，再选择退货、换货、补发、维修、退款或投诉升级。\n\n"
            "处理步骤：\n"
            + "\n".join(lines)
            + "\n\n注意事项：请保留订单号、售后单号、物流单号、照片视频、聊天记录和页面截图；赔偿或补偿以平台规则和责任认定为准。\n\n"
            + f"参考来源：\n{sources}"
        ).strip()

    def _english_manual_template(self, question: str, evidence: list[SearchResult]) -> str:
        top = evidence[0]
        sources = self._source_lines(evidence)
        images = self._image_lines(evidence)
        evidence_lines = _manual_evidence_lines(evidence, question, max_chars=460)
        return (
            f"Conclusion: For the question \"{normalize_question(question)[:90]}\", the relevant manual information is below.\n\n"
            f"Steps / Notes:\n{evidence_lines}\n\n"
            f"{images}"
            "Safety note: For installation, repair, cleaning, electrical, fuel, or moving parts, follow the manual safety warnings before operating the product.\n\n"
            f"References:\n{sources}"
        ).strip()

    def _format_evidence(self, evidence: list[SearchResult]) -> str:
        blocks = []
        for item in evidence:
            metadata = item.metadata
            blocks.append(
                {
                    "chunk_id": item.chunk_id,
                    "score": item.score,
                    "manual_id": metadata.get("manual_id"),
                    "page": metadata.get("page"),
                    "title_path": metadata.get("title_path", ""),
                    "linked_images": metadata.get("linked_images", []),
                    "text": item.text,
                }
            )
        return json.dumps(blocks, ensure_ascii=False, indent=2)

    def _source_lines(self, evidence: list[SearchResult]) -> str:
        lines = []
        for item in evidence:
            metadata = item.metadata
            lines.append(f"- {metadata.get('manual_id', '手册')}，第 {metadata.get('page', '?')} 页，{item.chunk_id}")
        return "\n".join(lines)

    def _image_lines(self, evidence: list[SearchResult]) -> str:
        image_lines = []
        seen: set[str] = set()
        for item in evidence:
            for image in item.metadata.get("linked_images", []) or []:
                if image not in seen:
                    image_lines.append(f"- {Path(image).name}：用于辅助理解相关部件位置或操作步骤。")
                    seen.add(image)
        if not image_lines:
            return ""
        return "相关图示：\n" + "\n".join(image_lines) + "\n\n"


class CustomerServiceAgent:
    def __init__(self, config: AppConfig | None = None, use_vl_model: bool = False):
        self.config = config or AppConfig()
        vl_client = None
        if use_vl_model:
            vl_client = VLClient(self.config.paths.qwen_model_dir, self.config.generation)
        self.intent_analyzer = IntentAnalyzer(self.config, vl_client)
        self.retriever = ChromaRetriever(self.config)
        self.policy_retriever = PolicyRetriever()
        self.answer_generator = AnswerGenerator(self.config, vl_client)

    def warmup(self) -> dict[str, float]:
        start = time.perf_counter()
        metrics = self.retriever.warmup()
        metrics["agent_warmup_ms"] = round((time.perf_counter() - start) * 1000, 2)
        return metrics

    def answer(
        self,
        question: str,
        image_paths: list[str] | None = None,
        state: ConversationState | None = None,
    ) -> dict[str, Any]:
        state = state or ConversationState()
        intent = self.intent_analyzer.analyze(question, image_paths=image_paths, state=state)
        intent = _merge_route_info(intent, question)

        candidates: list[SearchResult] = []
        route = str(intent.get("route", "unknown"))
        manual_hint = str(intent.get("manual_hint", "") or "")
        policy_rows: list[SearchResult] = []

        if route == "policy":
            policy_rows = self.policy_retriever.search(question, intent, top_k=self.config.retrieval.evidence_top_k)
            evidence = policy_rows
            candidates.extend(policy_rows)
            if not evidence:
                confidence = "low"
                answer = _policy_followup_answer(question)
                return self._finalize_answer(state, question, answer, intent, evidence, candidates, confidence)
        else:
            search_manual_hint = manual_hint if route in {"manual_zh", "manual_en"} else None
            for search_query in intent.get("search_queries", [question]):
                candidates.extend(
                    self.retriever.search(
                        search_query,
                        top_k=self.config.retrieval.candidate_top_k,
                        manual_hint=search_manual_hint,
                    )
                )
            if route in {"manual_zh", "manual_en"}:
                candidates = _rerank_manual_candidates(candidates, question, intent)
            if route == "unknown":
                policy_rows = self.policy_retriever.search(question, intent, top_k=self.config.retrieval.evidence_top_k)
                candidates.extend(policy_rows)
            evidence = policy_rows or self.retriever.select_evidence(candidates, top_k=self.config.retrieval.evidence_top_k)

        if not evidence or evidence[0].score < self.config.retrieval.min_answer_score:
            confidence = "low"
            if self.answer_generator.vl_client is not None:
                answer = self.answer_generator.generate(question, intent, [])
            else:
                answer = self.answer_generator.generate(question, intent, [])
        else:
            answer = self.answer_generator.generate(question, intent, evidence)
            confidence = "normal"

        return self._finalize_answer(state, question, answer, intent, evidence, candidates, confidence)

    def _finalize_answer(
        self,
        state: ConversationState,
        question: str,
        answer: str,
        intent: dict[str, Any],
        evidence: list[SearchResult],
        candidates: list[SearchResult],
        confidence: str,
    ) -> dict[str, Any]:

        answer = _clean_answer_text(answer)
        state.last_intent = intent.get("intent", "")
        state.last_sources = [item.chunk_id for item in evidence]
        state.turns.append({"role": "user", "text": question})
        state.turns.append({"role": "assistant", "text": answer})

        return {
            "answer": answer,
            "intent": intent,
            "sources": [item.chunk_id for item in evidence],
            "retrieved_chunks": [
                {
                    "chunk_id": item.chunk_id,
                    "score": item.score,
                    "metadata": item.metadata,
                }
                for item in candidates[:20]
            ],
            "selected_evidence": [
                {
                    "chunk_id": item.chunk_id,
                    "score": item.score,
                    "metadata": item.metadata,
                    "text": item.text,
                }
                for item in evidence
            ],
            "confidence": confidence,
            "state": state,
        }


def _state_prompt_payload(state: ConversationState | None) -> str:
    if not state:
        return "{}"
    return json.dumps(
        {
            "session_id": state.session_id,
            "product_model": state.product_model,
            "last_intent": state.last_intent,
            "last_entities": state.last_entities,
            "last_sources": state.last_sources,
            "recent_turns": state.turns[-4:],
        },
        ensure_ascii=False,
    )


def _localized_evidence_text(text: str, question: str) -> str:
    if detect_response_language(question) == "English":
        marker = "English reference:"
        if marker in text:
            return text.split(marker, 1)[1].strip()
        return text.strip()
    return text.split("\nEnglish reference:", 1)[0].strip()


def _clean_answer_text(text: str) -> str:
    lines = [line.rstrip() for line in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return "\n".join(lines).strip()


def _manual_evidence_lines(evidence: list[SearchResult], question: str, max_chars: int) -> str:
    lines = []
    for index, item in enumerate(evidence[:3], start=1):
        title = str(item.metadata.get("title_path", "") or "")
        localized_text = _localized_evidence_text(item.text, question)
        combined = f"{title} {localized_text}".strip() if title and title not in localized_text else localized_text
        text = _focused_excerpt(combined, question, max_chars=max_chars)
        lines.append(f"{index}. {text}")
    return "\n".join(lines)


def _focused_excerpt(text: str, question: str, max_chars: int = 500) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) <= max_chars:
        return compact
    query = normalize_question(question)
    terms = _focus_terms(query)
    lowered = compact.lower()
    best_pos = -1
    for term in sorted(terms, key=len, reverse=True):
        pos = lowered.find(term.lower())
        if pos >= 0:
            best_pos = pos
            break
    if best_pos < 0:
        return compact[:max_chars]
    start = max(0, best_pos - 80)
    end = min(len(compact), start + max_chars)
    return compact[start:end].strip()


def _focus_terms(question: str) -> list[str]:
    terms = re.findall(r"[A-Za-z][A-Za-z0-9'-]+|[\u4e00-\u9fff]{2,}", question)
    known_terms = [
        "防护装备",
        "安全要点",
        "技术规格",
        "燃油排空",
        "排空燃油",
        "烤箱外部",
        "清洁烤箱",
        "转向系统",
        "steering system",
        "quick release",
        "intensity settings",
        "pci express",
        "camera battery",
    ]
    lowered_question = question.lower()
    terms.extend(term for term in known_terms if term.lower() in lowered_question)
    stopwords = {
        "how",
        "what",
        "when",
        "where",
        "which",
        "should",
        "could",
        "would",
        "about",
        "using",
        "before",
        "after",
    }
    return [term for term in terms if term.lower() not in stopwords]


def _rerank_manual_candidates(
    candidates: list[SearchResult],
    question: str,
    intent: dict[str, Any],
) -> list[SearchResult]:
    if not candidates:
        return candidates
    route = str(intent.get("route", ""))
    filtered = candidates
    if route == "manual_en":
        product_terms = _english_product_terms([str(term) for term in intent.get("keywords", []) or []])
        product_matches = [item for item in candidates if _contains_any(_candidate_haystack(item), product_terms)]
        if product_matches:
            filtered = product_matches
    focus_terms = _focus_terms(question)
    strong_terms = [term for term in focus_terms if " " in term or len(term) >= 4]
    focus_matches = [item for item in filtered if _contains_any(_candidate_haystack(item), strong_terms)]
    if focus_matches:
        filtered = focus_matches
    reranked: list[SearchResult] = []
    for item in filtered:
        haystack = _candidate_haystack(item)
        bonus = 0.0
        for term in focus_terms:
            if len(term) >= 3 and term.lower() in haystack:
                bonus += 0.18 if " " in term or len(term) >= 5 else 0.10
        if item.chunk_id.endswith("_caption") and not _contains_any(haystack, focus_terms):
            bonus -= 0.04
        item.score = max(0.0, item.score + min(0.75, bonus))
        reranked.append(item)
    return reranked


def _candidate_haystack(item: SearchResult) -> str:
    metadata = item.metadata
    image_names = " ".join(Path(path).stem for path in metadata.get("linked_images", []) or [])
    return f"{item.chunk_id} {metadata.get('manual_id', '')} {metadata.get('title_path', '')} {image_names} {item.text}".lower()


def _english_product_terms(keywords: list[str]) -> list[str]:
    terms: list[str] = []
    for keyword in keywords:
        lowered = keyword.lower()
        if lowered == "jetski":
            terms.extend(["jetski", "watercraft", "boat"])
        elif lowered == "electric toothbrush":
            terms.extend(["electric toothbrush", "toothbrush", "brushsync"])
        elif lowered == "pressure cooker":
            terms.extend(["pressure cooker", "pressure cooking"])
        elif lowered == "air fryer":
            terms.extend(["air fryer"])
        else:
            terms.append(lowered)
            terms.extend(part for part in lowered.split() if len(part) >= 4)
    return list(dict.fromkeys(terms))


def _contains_any(haystack: str, terms: list[str]) -> bool:
    return any(term and term.lower() in haystack for term in terms)


def _merge_route_info(intent: dict[str, Any], question: str) -> dict[str, Any]:
    route_info = route_question(question)
    merged = dict(intent)
    for key, value in route_info.items():
        if not merged.get(key):
            merged[key] = value
    if not merged.get("search_queries"):
        normalized = normalize_question(question)
        manual_hint = str(merged.get("manual_hint", "") or "")
        merged["search_queries"] = [" ".join([normalized, manual_hint]).strip()]
    return merged


def _policy_followup_answer(question: str) -> str:
    return (
        "结论：当前问题属于客服政策场景，但政策库未命中足够明确的条目。\n\n"
        "处理步骤：\n"
        "1. 请补充订单号、商品名称、售后单号、物流单号和具体诉求。\n"
        "2. 请提供照片、视频、聊天记录或页面截图，便于判断责任和处理方案。\n"
        "3. 信息补齐后再选择退货、换货、补发、维修、退款或投诉升级。\n\n"
        "注意事项：不要在证据不足时承诺赔偿金额或固定时效。\n\n"
        "参考来源：客服政策知识库，第 1 页，政策补充信息"
    )

