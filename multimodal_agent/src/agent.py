from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import AppConfig
from .policy_retriever import PolicyRetriever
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
        inherited_terms = []
        if state:
            inherited_terms.extend(value for value in state.last_entities.values() if value)
            if state.product_model:
                inherited_terms.append(state.product_model)
        search_query = " ".join([question, *inherited_terms]).strip()
        return {
            "intent": question[:80],
            "question_type": "其他",
            "image_description": "有图片，待多模态模型补充描述" if image_paths else "无",
            "search_queries": [search_query],
            "answer_format": "步骤说明",
        }

    def _parse_json_or_fallback(self, raw: str, question: str, image_paths: list[str] | None, state: ConversationState | None) -> dict[str, Any]:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            fallback = self._fallback_intent(question, image_paths, state)
            fallback["raw_model_output"] = raw
            return fallback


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
            return "手册中未找到足够相关的内容，建议补充产品型号、故障代码或联系人工客服。"
        top = evidence[0]
        sources = self._source_lines(evidence)
        images = self._image_lines(evidence)
        evidence_text = _localized_evidence_text(top.text, question)
        return (
            f"结论：根据已检索到的手册内容，问题“{question}”最相关的信息如下。\n\n"
            f"处理说明：\n{evidence_text[:500]}\n\n"
            f"{images}"
            f"参考来源：\n{sources}"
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

        candidates: list[SearchResult] = []
        for search_query in intent.get("search_queries", [question]):
            candidates.extend(self.retriever.search(search_query, top_k=self.config.retrieval.candidate_top_k))
        policy_rows = self.policy_retriever.search(question, intent, top_k=self.config.retrieval.evidence_top_k)
        candidates.extend(policy_rows)

        evidence = policy_rows or self.retriever.select_evidence(candidates, top_k=self.config.retrieval.evidence_top_k)
        if not evidence or evidence[0].score < self.config.retrieval.min_answer_score:
            confidence = "low"
            if self.answer_generator.vl_client is not None:
                answer = self.answer_generator.generate(question, intent, [])
            else:
                answer = "手册中未找到足够相关的内容，建议补充产品型号、故障代码或联系人工客服。"
        else:
            answer = self.answer_generator.generate(question, intent, evidence)
            confidence = "normal"

        state.last_intent = intent.get("intent", "")
        state.last_sources = [item.chunk_id for item in evidence]
        state.turns.append({"role": "user", "text": question})
        state.turns.append({"role": "assistant", "text": answer})

        return {
            "answer": answer,
            "intent": intent,
            "sources": [item.chunk_id for item in evidence],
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

