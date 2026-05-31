from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from .agent import CustomerServiceAgent
from .config import AppConfig
from .utils import ensure_dir, write_json


class BatchEvaluator:
    def __init__(self, config: AppConfig | None = None, use_vl_model: bool = False):
        self.config = config or AppConfig()
        self.agent = CustomerServiceAgent(self.config, use_vl_model=use_vl_model)

    def run_csv(self, input_path: str | Path, output_path: str | Path, log_dir: str | Path | None = None) -> int:
        input_path = Path(input_path)
        output_path = Path(output_path)
        log_dir = ensure_dir(log_dir or self.config.paths.eval_logs_dir)
        rows = self._read_rows(input_path)
        ensure_dir(output_path.parent)

        with output_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=["id", "answer", "sources", "confidence"])
            writer.writeheader()
            for row in rows:
                question_id = str(row.get("id", ""))
                question = row.get("question", "")
                image_path = row.get("image_path", "").strip()
                image_paths = [image_path] if image_path else None
                result = self.agent.answer(question, image_paths=image_paths)
                writer.writerow(
                    {
                        "id": question_id,
                        "answer": result["answer"],
                        "sources": ";".join(result["sources"]),
                        "confidence": result["confidence"],
                    }
                )
                self._write_log(log_dir, question_id, row, result)
        return len(rows)

    def _read_rows(self, input_path: Path) -> list[dict[str, str]]:
        with input_path.open("r", newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))

    def _write_log(self, log_dir: Path, question_id: str, row: dict[str, Any], result: dict[str, Any]) -> None:
        safe_id = question_id or "unknown"
        log = {
            "id": question_id,
            "question": row.get("question", ""),
            "image_path": row.get("image_path", ""),
            "intent": result.get("intent", {}),
            "search_queries": result.get("intent", {}).get("search_queries", []),
            "retrieved_chunks": result.get("retrieved_chunks", []),
            "selected_evidence": result.get("selected_evidence", []),
            "answer": result.get("answer", ""),
            "confidence": result.get("confidence", ""),
        }
        write_json(log_dir / f"{safe_id}.json", log)
