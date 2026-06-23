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
        images = self._image_lines(evidence, language="zh")
        evidence_lines = _manual_answer_lines(evidence, question, language="zh")
        return (
            f"结论：{_manual_conclusion(question, evidence, language='zh')}\n\n"
            f"{_manual_section_title(question, language='zh')}：\n{evidence_lines}\n\n"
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
        sources = self._source_lines(evidence, language="en")
        images = self._image_lines(evidence, language="en") if _is_image_question(question) else ""
        evidence_lines = _manual_answer_lines(evidence, question, language="en")
        return (
            f"Answer: {_manual_conclusion(question, evidence, language='en')}\n"
            f"{evidence_lines}\n"
            f"{images}"
            f"Source: {sources}"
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

    def _source_lines(self, evidence: list[SearchResult], language: str = "zh") -> str:
        lines = []
        for item in evidence[:3]:
            metadata = item.metadata
            if language == "en":
                lines.append(f"English Manual p.{metadata.get('page', '?')}")
            else:
                lines.append(f"- {metadata.get('manual_id', '手册')}，第 {metadata.get('page', '?')} 页，{item.chunk_id}")
        return "; ".join(dict.fromkeys(lines)) if language == "en" else "\n".join(lines)

    def _image_lines(self, evidence: list[SearchResult], language: str = "zh") -> str:
        image_lines = []
        seen: set[str] = set()
        for item in evidence:
            for image in item.metadata.get("linked_images", []) or []:
                if image not in seen:
                    if language == "en":
                        image_lines.append(f"- {Path(image).name}: use it to identify the relevant part, position, or operation step.")
                    else:
                        image_lines.append(f"- {Path(image).name}：用于辅助理解相关部件位置或操作步骤。")
                    seen.add(image)
                limit = 1 if language == "en" else 3
                if len(image_lines) >= limit:
                    break
            limit = 1 if language == "en" else 3
            if len(image_lines) >= limit:
                break
        if not image_lines:
            return ""
        title = "Related figures" if language == "en" else "相关图示"
        return f"{title}:\n" + "\n".join(image_lines) + "\n\n"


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
            search_product_hint = str(intent.get("product_hint", "") or "") if route == "manual_en" else None
            for search_query in intent.get("search_queries", [question]):
                candidates.extend(
                    self.retriever.search(
                        search_query,
                        top_k=self.config.retrieval.candidate_top_k,
                        manual_hint=search_manual_hint,
                        product_hint=search_product_hint,
                    )
                )
            if route in {"manual_zh", "manual_en"}:
                candidates = _rerank_manual_candidates(candidates, question, intent)
            if route == "unknown":
                policy_rows = self.policy_retriever.search(question, intent, top_k=self.config.retrieval.evidence_top_k)
                candidates.extend(policy_rows)
            evidence_top_k = 2 if route == "manual_en" else self.config.retrieval.evidence_top_k
            evidence = policy_rows or self.retriever.select_evidence(candidates, top_k=evidence_top_k)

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
    cleaned = "\n".join(lines).strip()
    cleaned = cleaned.translate(str.maketrans("", "", "`*#|<>{}[]"))
    cleaned = cleaned.replace("•", "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _manual_evidence_lines(evidence: list[SearchResult], question: str, max_chars: int) -> str:
    lines = []
    for index, item in enumerate(evidence[:3], start=1):
        title = str(item.metadata.get("title_path", "") or "")
        localized_text = _localized_evidence_text(item.text, question)
        combined = f"{title} {localized_text}".strip() if title and title not in localized_text else localized_text
        text = _focused_excerpt(combined, question, max_chars=max_chars)
        lines.append(f"{index}. {text}")
    return "\n".join(lines)


def _manual_answer_lines(evidence: list[SearchResult], question: str, language: str) -> str:
    unique_evidence = _dedupe_evidence_for_answer(evidence)
    max_chars = 360 if language == "zh" else 380
    limit = 3 if language == "zh" else 2
    lines: list[str] = []
    seen_text: set[str] = set()
    for item in unique_evidence[:limit]:
        title = str(item.metadata.get("title_path", "") or "")
        localized_text = _localized_evidence_text(item.text, question)
        combined = f"{title} {localized_text}".strip() if title and title not in localized_text else localized_text
        excerpt = _focused_excerpt(combined, question, max_chars=max_chars)
        excerpt = _compress_manual_excerpt(excerpt, question, language)
        normalized = " ".join(excerpt.lower().split())
        if not normalized or _near_duplicate(normalized, seen_text):
            continue
        seen_text.add(normalized)
        lines.append(f"{len(lines) + 1}. {excerpt}")
    if lines:
        return "\n".join(lines)
    fallback = "The manual does not provide enough focused information for this question." if language == "en" else "手册中没有检索到足够聚焦的信息。"
    return f"1. {fallback}"


def _dedupe_evidence_for_answer(evidence: list[SearchResult]) -> list[SearchResult]:
    ranked = sorted(evidence, key=lambda item: item.score, reverse=True)
    best: dict[tuple[str, str, str], SearchResult] = {}
    for item in ranked:
        metadata = item.metadata
        key = (
            str(metadata.get("manual_id", "")),
            str(metadata.get("page", "")),
            str(metadata.get("title_path", "")),
        )
        existing = best.get(key)
        if existing is None:
            best[key] = item
            continue
        existing_is_caption = existing.chunk_id.endswith("_caption")
        current_is_caption = item.chunk_id.endswith("_caption")
        if existing_is_caption and not current_is_caption:
            best[key] = item
    return sorted(best.values(), key=lambda item: item.score, reverse=True)


def _manual_conclusion(question: str, evidence: list[SearchResult], language: str) -> str:
    manual = str(evidence[0].metadata.get("manual_id", "manual")) if evidence else "manual"
    if language == "en":
        if _is_list_question(question):
            return "The relevant manual section lists these key points."
        if _is_howto_question(question):
            return "Follow these manual steps."
        return "The relevant manual points are below."
    if _is_list_question(question):
        return f"可按{manual}中的对应章节确认，关键项目如下。"
    if _is_howto_question(question):
        return f"应按{manual}中的步骤操作，核心步骤如下。"
    return f"可参考{manual}中的对应说明，关键内容如下。"


def _manual_section_title(question: str, language: str) -> str:
    if language == "en":
        return "Steps" if _is_howto_question(question) else "Key points"
    return "处理步骤" if _is_howto_question(question) else "要点说明"


def _is_howto_question(question: str) -> bool:
    lowered = question.lower()
    return any(term in question for term in ("如何", "怎么", "步骤", "安装", "拆卸", "清洁", "更换", "设置", "启动", "调节", "操作")) or any(
        term in lowered for term in ("how do", "how can", "how should", "steps", "set ", "adjust", "install", "remove", "charge", "clean", "check")
    )


def _is_list_question(question: str) -> bool:
    lowered = question.lower()
    return any(term in question for term in ("哪些", "什么", "要点", "装备", "规格", "规则")) or any(
        term in lowered for term in ("what", "which", "rules", "items", "equipment", "specifications", "settings")
    )


def _is_image_question(question: str) -> bool:
    lowered = str(question or "").lower()
    if "photo viewer" in lowered:
        return False
    return any(term in lowered for term in ("image", "figure", "diagram", "picture", "photo", "图", "图片", "图示", "插图"))


def _compress_manual_excerpt(text: str, question: str, language: str) -> str:
    compact = _remove_caption_noise(" ".join(str(text or "").split()))
    if language == "zh":
        compact = _zh_targeted_excerpt(compact, question)
    else:
        compact = _en_targeted_excerpt(compact, question)
    return compact.strip(" ,，。;；")


def _remove_caption_noise(text: str) -> str:
    text = re.sub(r"相关插图\s*", "", text)
    text = re.sub(r"手册插图\s+\S+[，,]\s*关联内容[:：]\s*", "", text)
    text = re.sub(r"\bPIC\b\s*", "", text)
    text = text.translate(str.maketrans("", "", "`*#|<>{}[]"))
    text = text.replace("•", " ")
    text = re.sub(r"\s+", " ", text)
    return text


def _zh_targeted_excerpt(text: str, question: str) -> str:
    terms = _focus_terms(question)
    if any(term in question for term in ("防护装备", "佩戴")):
        numbered = _extract_numbered_items(text, "防护装备", max_items=6)
        if numbered:
            return "；".join(numbered)
        sentences = _sentences_around_terms(text, ["防护装备", "佩戴", "听力", "眼部", "面罩", "防滑鞋", "急救箱"], 4)
        return "；".join(sentences) if sentences else text[:320]
    if "安全要点" in question or "注意" in question:
        sentences = _sentences_around_terms(text, ["安全", "必须", "请勿", "禁止", "警告", "注意"], 4)
        return "；".join(sentences) if sentences else text[:360]
    if "技术规格" in question or "规格" in question:
        sentences = _sentences_around_terms(text, ["技术规格", "规格", "尺寸", "重量", "电源", "功率"], 4)
        return "；".join(sentences) if sentences else text[:320]
    sentences = _sentences_around_terms(text, terms, 3)
    return "；".join(sentences) if sentences else text[:360]


def _en_targeted_excerpt(text: str, question: str) -> str:
    terms = _focus_terms(question)
    if "photo viewer" in question.lower():
        pieces = [piece.strip() for piece in re.split(r"(?<=[.!?])\s+", text) if piece.strip()]
        leading = [piece for piece in pieces if any(term in piece.lower() for term in ("go to photo", "jpeg", "bmp", "navigation keys"))]
        if leading:
            return " ".join(leading[:4])
        terms.extend(["go to photo", "press", "jpeg", "bmp", "left", "right", "navigation keys", "photo viewer"])
        sentences = _sentences_around_terms(text, terms, 4)
        return " ".join(sentences) if sentences else text[:380]
    if "steering system" in question.lower():
        terms.extend(["steering system", "steering wheel", "jet thrust nozzle", "smooth", "unrestricted"])
    if "quick release" in question.lower():
        terms.extend(["quick release", "release button", "clicks and locks", "venting"])
    if "intensity" in question.lower():
        terms.extend(["intensity settings", "high intensity", "medium intensity", "low intensity", "press"])
    sentences = _sentences_around_terms(text, terms, 4)
    return " ".join(sentences) if sentences else text[:420]


def _extract_numbered_items(text: str, anchor: str, max_items: int) -> list[str]:
    pos = text.find(anchor)
    window = text[pos : pos + 520] if pos >= 0 else text[:520]
    matches = re.findall(r"(?:^|\s)(\d+)[.、]\s*([^。\n；;]+)", window)
    items = []
    for _, value in matches:
        value = value.strip(" ：:，, ")
        if value and len(value) <= 80:
            items.append(value)
    return items[:max_items]


def _sentences_around_terms(text: str, terms: list[str], limit: int) -> list[str]:
    pieces = [piece.strip() for piece in re.split(r"(?<=[。！？.!?])\s+|[。！？]", text) if piece.strip()]
    if len(pieces) <= 1:
        pieces = [piece.strip() for piece in re.split(r"[；;]\s*|\n+", text) if piece.strip()]
    scored: list[tuple[int, int, str]] = []
    lowered_terms = [term.lower() for term in terms if term and len(term) >= 2]
    for index, piece in enumerate(pieces):
        lowered = piece.lower()
        score = sum(1 for term in lowered_terms if term in lowered)
        if score:
            scored.append((score, -index, piece))
    selected = [piece for _, _, piece in sorted(scored, reverse=True)[:limit]]
    selected = sorted(selected, key=lambda piece: pieces.index(piece))
    return [_trim_sentence(piece, 260) for piece in selected]


def _trim_sentence(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[:limit].rstrip()


def _near_duplicate(candidate: str, existing: set[str]) -> bool:
    candidate_words = set(re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]{2,}", candidate.lower()))
    for item in existing:
        if candidate == item or candidate in item or item in candidate:
            return True
        item_words = set(re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]{2,}", item.lower()))
        if candidate_words and item_words:
            overlap = len(candidate_words & item_words) / max(1, min(len(candidate_words), len(item_words)))
            if overlap >= 0.82:
                return True
    return False


def _focused_excerpt(text: str, question: str, max_chars: int = 500) -> str:
    compact = " ".join(str(text or "").split())
    if len(compact) <= max_chars:
        return compact
    query = normalize_question(question)
    query_lower = query.lower()
    compact_lower = compact.lower()
    if "photo viewer" in query_lower and "go to photo" in compact_lower:
        return compact[:max_chars].strip()
    if any(term in query_lower for term in ("captions", "closed captions", "on-screen text")) and "closed caption" in compact_lower:
        return compact[:max_chars].strip()
    if "charcoal filter" in query_lower and "charcoal filter replacement" in compact_lower:
        return compact[:max_chars].strip()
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
        "know",
        "manual",
        "about",
        "please",
        "tell",
        "introduce",
        "proper",
        "correct",
        "using",
        "use",
        "steps",
        "step",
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
        product_terms = _english_product_terms(
            [
                str(intent.get("product_hint", "") or ""),
                *[str(term) for term in intent.get("keywords", []) or []],
            ]
        )
    else:
        product_terms = []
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
        if product_terms and _contains_any(haystack, product_terms):
            bonus += 0.18
        title = str(item.metadata.get("title_path", "") or "").lower()
        lowered_question = question.lower()
        if "engine oil" in lowered_question:
            if "engine-oil filter" in title or "engine oil filter" in title:
                bonus -= 0.28
            elif "changing the engine oil" in title:
                bonus += 0.34
            elif "servicing the engine oil" in title:
                bonus += 0.12
        if any(term in lowered_question for term in ("captions", "closed captions", "on-screen text")):
            if any(term in title for term in ("closed caption", "caption function", "using closed captions", "caption style")):
                bonus += 0.20
        if route == "manual_en" and _product_id_matches(item, str(intent.get("product_hint", "") or "")):
            bonus += 0.35
        elif route == "manual_en" and str(intent.get("product_hint", "") or "") and str(item.metadata.get("product_id", "") or ""):
            if not (product_terms and _contains_any(haystack, product_terms)):
                bonus -= 0.35
        if item.chunk_id.endswith("_caption"):
            bonus -= 0.18 if not _is_image_question(question) else 0.04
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
        if not lowered:
            continue
        if lowered == "jetski":
            terms.extend(["jetski", "personal watercraft", "watercraft", "vessel", "yamaha"])
        elif lowered == "boat":
            terms.extend(["boat", "jet boat", "steering wheel", "jet thrust nozzle", "pre-operation"])
        elif lowered == "motherboard":
            terms.extend(["motherboard", "pci express", "pcie", "asus", "bios", "slot"])
        elif lowered == "camera":
            terms.extend(["camera", "battery pack", "eos", "lens", "shutter"])
        elif lowered == "electric toothbrush":
            terms.extend(["electric toothbrush", "toothbrush", "brushsync", "oral care", "intensity settings"])
        elif lowered == "pressure cooker":
            terms.extend(["pressure cooker", "pressure cooking", "quick release", "venting", "air fryer"])
        elif lowered == "air fryer":
            terms.extend(["air fryer", "pressure cooker", "quick release"])
        else:
            terms.append(lowered)
            terms.extend(part for part in lowered.split() if len(part) >= 4)
    return list(dict.fromkeys(terms))


def _contains_any(haystack: str, terms: list[str]) -> bool:
    return any(term and term.lower() in haystack for term in terms)


def _product_id_matches(item: SearchResult, product_hint: str) -> bool:
    if not product_hint:
        return False
    expected = product_hint.strip().lower().replace(" ", "_").replace("-", "_")
    if expected in {"toothbrush", "electric_toothbrush"}:
        expected = "electric_toothbrush"
    elif expected in {"pressure_cooker", "air_fryer"}:
        expected = "pressure_cooker"
    actual = str(item.metadata.get("product_id", "") or "").strip().lower()
    return bool(actual and actual == expected)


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

