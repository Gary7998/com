from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.question_router import normalize_question, route_question  # noqa: E402


FIELDNAMES = [
    "id",
    "route",
    "policy_category",
    "manual_hint",
    "product_hint",
    "top1_chunk",
    "top1_manual",
    "top1_product",
    "top1_type",
    "top1_score",
    "answer_len",
    "keyword_coverage",
    "error_type",
    "notes",
]


STOPWORDS = {
    "about",
    "after",
    "before",
    "correct",
    "could",
    "does",
    "during",
    "follow",
    "from",
    "have",
    "into",
    "know",
    "manual",
    "please",
    "proper",
    "should",
    "steps",
    "tell",
    "that",
    "their",
    "there",
    "these",
    "this",
    "using",
    "what",
    "when",
    "where",
    "which",
    "with",
    "would",
    "your",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze public question answers and logs for retrieval/generation issues.")
    parser.add_argument("--questions", required=True)
    parser.add_argument("--answers", required=True)
    parser.add_argument("--log_dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    questions = _read_questions(Path(args.questions))
    answers = _read_answers(Path(args.answers))
    log_dir = Path(args.log_dir)
    rows = []

    for question in questions:
        question_id = question["id"]
        question_text = normalize_question(question["question"])
        route = route_question(question_text)
        answer = answers.get(question_id, "")
        log = _read_log(log_dir / f"{question_id}.json")
        selected = log.get("selected_evidence", []) if log else []
        top1 = selected[0] if selected else {}
        meta = top1.get("metadata", {}) if isinstance(top1, dict) else {}
        answer_len = len(answer)
        coverage = _keyword_coverage(question_text, answer)
        error_type, notes = _classify_issue(question_text, answer, route, meta, answer_len, coverage, bool(log))
        rows.append(
            {
                "id": question_id,
                "route": route["route"],
                "policy_category": route["policy_category"],
                "manual_hint": route["manual_hint"],
                "product_hint": route["product_hint"],
                "top1_chunk": top1.get("chunk_id", ""),
                "top1_manual": meta.get("manual_id", ""),
                "top1_product": meta.get("product_id", ""),
                "top1_type": meta.get("type", ""),
                "top1_score": round(float(top1.get("score", 0.0) or 0.0), 4),
                "answer_len": answer_len,
                "keyword_coverage": f"{coverage:.2f}",
                "error_type": error_type,
                "notes": ";".join(notes),
            }
        )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(row["error_type"] or "ok" for row in rows)
    print(f"Wrote {len(rows)} rows: {output_path}")
    for name, count in counts.most_common():
        print(f"{name}={count}")


def _read_questions(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [{"id": str(row.get("id", "")).strip(), "question": row.get("question", "")} for row in csv.DictReader(f)]


def _read_answers(path: Path) -> dict[str, str]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return {}
    column = "answer" if "answer" in rows[0] else "ret"
    return {str(row.get("id", "")).strip(): str(row.get(column, "") or "") for row in rows}


def _read_log(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def _classify_issue(
    question: str,
    answer: str,
    route: dict[str, Any],
    top1_meta: dict[str, Any],
    answer_len: int,
    coverage: float,
    has_log: bool,
) -> tuple[str, list[str]]:
    notes: list[str] = []
    route_name = str(route.get("route", ""))
    if not has_log:
        return "missing_log", ["no_eval_log"]
    if not answer.strip():
        return "empty_answer", ["empty_answer"]
    if route_name == "manual_en":
        expected = _normalize_product(route.get("product_hint", ""))
        actual = _normalize_product(top1_meta.get("product_id", ""))
        if expected and actual and expected != actual:
            notes.append(f"product_mismatch:{expected}->{actual}")
        if top1_meta.get("type") == "image_caption" and not _is_image_question(question):
            notes.append("caption_top1")
        if coverage < 0.50:
            notes.append("low_keyword_coverage")
        if answer_len > 900:
            notes.append("long_english_answer")
        if "汇总英文手册" in answer:
            notes.append("chinese_source_name_in_english")
    elif route_name == "manual_zh":
        manual_hint = str(route.get("manual_hint", ""))
        actual_manual = str(top1_meta.get("manual_id", ""))
        if manual_hint and actual_manual and manual_hint != actual_manual:
            notes.append(f"manual_mismatch:{manual_hint}->{actual_manual}")
        if answer_len > 1300:
            notes.append("long_zh_answer")
    elif route_name == "policy":
        if answer_len > 1400:
            notes.append("long_policy_answer")
    return (";".join(notes[:3]) if notes else "", notes)


def _keyword_coverage(question: str, answer: str) -> float:
    terms = _focus_terms(question)
    if not terms:
        return 1.0
    answer_lower = answer.lower()
    hits = 0
    for term in terms:
        lowered = term.lower()
        if lowered in answer_lower or lowered.rstrip("s") in answer_lower:
            hits += 1
    return hits / max(1, len(terms))


def _focus_terms(question: str) -> list[str]:
    lowered = question.lower()
    terms = []
    for phrase in (
        "quick release",
        "jet wash",
        "photo viewer",
        "charcoal filter",
        "anti-block shield",
        "float valve",
        "silicone cap",
        "steering system",
        "on-screen text",
        "engine oil",
        "intensity settings",
        "pci express",
    ):
        if phrase in lowered:
            terms.append(phrase)
    for token in re.findall(r"[a-z][a-z0-9'-]+|[\u4e00-\u9fff]{2,}", lowered):
        if len(token) < 4 and not re.search(r"[\u4e00-\u9fff]", token):
            continue
        if token in STOPWORDS:
            continue
        terms.append(token)
    return list(dict.fromkeys(terms))[:12]


def _normalize_product(value: Any) -> str:
    text = str(value or "").strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "air_fryer": "pressure_cooker",
        "pressure_cooker": "pressure_cooker",
        "multi_use_pressure_cooker_and_air_fryer": "pressure_cooker",
        "toothbrush": "electric_toothbrush",
        "electric_toothbrush": "electric_toothbrush",
        "lawn_mower": "lawn_mower",
        "tv": "television",
        "e_reader": "ereader",
    }
    return aliases.get(text, text)


def _is_image_question(question: str) -> bool:
    lowered = question.lower()
    if "photo viewer" in lowered:
        return False
    return any(term in lowered for term in ("image", "figure", "diagram", "picture", "photo", "图", "图片", "图示", "插图"))


if __name__ == "__main__":
    main()
