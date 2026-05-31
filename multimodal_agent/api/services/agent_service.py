"""Agent service – thin wrapper around CustomerServiceAgent.

Keeps all core src/* files untouched.  Only *uses* the public API of
CustomerServiceAgent so that CLI behaviour is never affected.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure the project root is on sys.path so that ``from src.xxx`` works
# regardless of the working directory at startup.
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.agent import ConversationState, CustomerServiceAgent  # noqa: E402
from src.config import AppConfig  # noqa: E402
from src.utils import ensure_dir, write_json  # noqa: E402


class AgentService:
    """Singleton-style service that lazily creates the agent."""

    def __init__(self) -> None:
        self._agent: CustomerServiceAgent | None = None
        self._agent_vl: CustomerServiceAgent | None = None
        self._config = AppConfig()
        self._sessions: dict[str, ConversationState] = {}
        self._lock = threading.RLock()
        self._ready = False
        self._warmup_started = False
        self._warmup_error: str | None = None
        self._warmup_metrics: dict[str, Any] = {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def answer(
        self,
        question: str,
        image_paths: list[str] | None = None,
        use_vl_model: bool = False,
        session_id: str = "default",
        request_id: str | None = None,
    ) -> dict[str, Any]:
        """Answer a single customer-service question.

        Returns a dict compatible with ``ChatResponse``.
        """
        try:
            total_start = time.perf_counter()
            get_agent_start = time.perf_counter()
            agent = self._get_agent(use_vl_model)
            get_agent_ms = round((time.perf_counter() - get_agent_start) * 1000, 2)
            state = self._get_session(session_id)

            result = agent.answer(question, image_paths=image_paths, state=state)
            timing_metrics = dict(result.get("timing_metrics", {}))
            timing_metrics["agent_service_get_agent_ms"] = get_agent_ms
            timing_metrics["agent_service_total_ms"] = round((time.perf_counter() - total_start) * 1000, 2)
            result["timing_metrics"] = timing_metrics

            # Update persistent session
            self._sessions[session_id] = result.get("state", state)

            log_path = self._save_chat_log(session_id, question, image_paths, result, request_id=request_id)

            return {
                "answer": result.get("answer", ""),
                "confidence": result.get("confidence", "low"),
                "intent": result.get("intent", {}),
                "search_queries": result.get("intent", {}).get("search_queries", []),
                "retrieved_chunks": result.get("retrieved_chunks", []),
                "selected_evidence": result.get("selected_evidence", []),
                "sources": result.get("sources", []),
                "related_images": result.get("related_images") or self._extract_related_images(result),
                "timing_metrics": timing_metrics,
                "log_path": log_path,
            }
        except Exception:
            import traceback

            traceback.print_exc()
            raise

    def reset_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def warmup(self, use_vl_model: bool = False) -> dict[str, Any]:
        with self._lock:
            if self._ready and not use_vl_model:
                return self.readiness()
            self._warmup_started = True
            self._warmup_error = None
            start = time.perf_counter()
            try:
                agent = self._get_agent(use_vl_model=use_vl_model)
                metrics = agent.warmup()
                metrics["service_warmup_ms"] = round((time.perf_counter() - start) * 1000, 2)
                self._warmup_metrics = metrics
                if not use_vl_model:
                    self._ready = True
                return self.readiness()
            except Exception as exc:
                self._warmup_error = str(exc)
                self._ready = False
                raise

    def readiness(self) -> dict[str, Any]:
        agent_ready = bool(self._agent and self._agent.retriever.is_ready)
        return {
            "ready": self._ready and agent_ready,
            "warmup_started": self._warmup_started,
            "warmup_error": self._warmup_error,
            "metrics": self._warmup_metrics,
        }

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _get_agent(self, use_vl_model: bool) -> CustomerServiceAgent:
        with self._lock:
            if use_vl_model:
                if self._agent_vl is None:
                    self._agent_vl = CustomerServiceAgent(self._config, use_vl_model=True)
                return self._agent_vl
            if self._agent is None:
                self._agent = CustomerServiceAgent(self._config, use_vl_model=False)
            return self._agent

    def _get_session(self, session_id: str) -> ConversationState:
        if session_id not in self._sessions:
            self._sessions[session_id] = ConversationState(session_id=session_id)
        return self._sessions[session_id]

    @staticmethod
    def _extract_related_images(result: dict[str, Any]) -> list[dict[str, str]]:
        images: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in result.get("selected_evidence", []):
            metadata = item.get("metadata", {})
            for img in metadata.get("linked_images", []) or []:
                if img not in seen:
                    images.append(
                        {
                            "image_path": img,
                            "filename": Path(img).name,
                            "reason": "用于辅助理解相关证据内容。",
                            "source_chunk_id": item.get("chunk_id", ""),
                        }
                    )
                    seen.add(img)
        return images

    def _save_chat_log(
        self,
        session_id: str,
        question: str,
        image_paths: list[str] | None,
        result: dict[str, Any],
        request_id: str | None = None,
    ) -> str | None:
        try:
            log_dir = ensure_dir(self._config.paths.eval_logs_dir / "api_chat_logs")
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            safe_session = session_id.replace("/", "_").replace("\\", "_")
            filename = f"{safe_session}_{ts}.json"
            log = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "session_id": session_id,
                "request_id": request_id,
                "query": question,
                "image_paths": image_paths or [],
                "intent": result.get("intent", {}),
                "search_queries": result.get("intent", {}).get("search_queries", []),
                "retrieved_chunks": result.get("retrieved_chunks", []),
                "selected_evidence": result.get("selected_evidence", []),
                "sub_question_results": result.get("sub_question_results", []),
                "guard_result": result.get("guard_result", {}),
                "related_images": result.get("related_images", []),
                "answer": result.get("answer", ""),
                "confidence": result.get("confidence", ""),
                "sources": result.get("sources", []),
                "timing_metrics": result.get("timing_metrics", {}),
            }
            write_json(log_dir / filename, log)
            return str(log_dir / filename)
        except Exception:
            return None
