from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.question_router import normalize_question, route_question  # noqa: E402


FIELDNAMES = [
    "id",
    "question",
    "language",
    "route",
    "policy_category",
    "manual_hint",
    "question_type",
    "keywords",
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyze A榜 public questions and assign routes.")
    parser.add_argument("--input", default="data/question_public.csv")
    parser.add_argument("--output", default="data/processed/public_question_analysis.csv")
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)
    with input_path.open("r", encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))

    rows = []
    for row in questions:
        question = normalize_question(row.get("question", ""))
        route = route_question(question)
        rows.append(
            {
                "id": str(row.get("id", "")).strip(),
                "question": question,
                "language": route["language"],
                "route": route["route"],
                "policy_category": route["policy_category"],
                "manual_hint": route["manual_hint"],
                "question_type": route["question_type"],
                "keywords": ";".join(route["keywords"]),
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    counts: dict[str, int] = {}
    for row in rows:
        counts[row["route"]] = counts.get(row["route"], 0) + 1
    print(f"Analyzed {len(rows)} rows: {output_path}")
    print("Route counts:", counts)


if __name__ == "__main__":
    main()
