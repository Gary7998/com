from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path


DANGEROUS_CHARS = "`*#|<>{}[]"


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert raw A榜 answers to platform submission format.")
    parser.add_argument("--questions", required=True, help="Path to question_public.csv.")
    parser.add_argument("--input", required=True, help="Path to raw answer CSV.")
    parser.add_argument("--output", required=True, help="Path to final submission CSV.")
    args = parser.parse_args()

    questions = _read_questions(Path(args.questions))
    raw_answers = _read_raw_answers(Path(args.input))
    rows = []
    missing_ids = []
    for question in questions:
        question_id = str(question["id"]).strip()
        answer = raw_answers.get(question_id, "")
        if not answer:
            missing_ids.append(question_id)
        rows.append({"id": question_id, "ret": clean_answer(answer)})
    _deduplicate_ret(rows)

    errors = _validate_rows(rows, expected_count=len(questions), missing_ids=missing_ids)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "ret"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    _validate_written_file(output_path, expected_count=len(questions))
    print(f"Generated {len(rows)} rows: {output_path}")


def clean_answer(answer: str) -> str:
    text = str(answer or "").replace("\r\n", "\n").replace("\r", "\n")
    translation = str.maketrans("", "", DANGEROUS_CHARS)
    text = text.translate(translation)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()


def _deduplicate_ret(rows: list[dict[str, str]]) -> None:
    by_answer: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        normalized = " ".join(row["ret"].split())
        by_answer.setdefault(normalized, []).append(row)
    for duplicates in by_answer.values():
        if len(duplicates) <= 1:
            continue
        for row in duplicates:
            row["ret"] = f"{row['ret']}\nQuestion ID: {row['id']}"


def _read_questions(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"No question rows found: {path}")
    if "id" not in rows[0]:
        raise ValueError(f"Missing id column in questions: {path}")
    return rows


def _read_raw_answers(path: Path) -> dict[str, str]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"No raw answer rows found: {path}")
    answer_column = "answer" if "answer" in rows[0] else "ret"
    if answer_column not in rows[0] or "id" not in rows[0]:
        raise ValueError(f"Raw answer CSV must contain id and answer/ret columns: {path}")
    answers: dict[str, str] = {}
    duplicates: list[str] = []
    for row in rows:
        question_id = str(row.get("id", "")).strip()
        if question_id in answers:
            duplicates.append(question_id)
        answers[question_id] = str(row.get(answer_column, "") or "")
    if duplicates:
        raise ValueError(f"Duplicate raw answer ids: {duplicates[:20]}")
    return answers


def _validate_rows(rows: list[dict[str, str]], expected_count: int, missing_ids: list[str]) -> list[str]:
    errors: list[str] = []
    if len(rows) != expected_count:
        errors.append(f"row count is {len(rows)}, expected {expected_count}")
    if missing_ids:
        errors.append(f"missing answers for ids: {missing_ids[:20]}")
    ids = [row["id"] for row in rows]
    duplicate_ids = sorted({question_id for question_id in ids if ids.count(question_id) > 1})
    if duplicate_ids:
        errors.append(f"duplicate ids: {duplicate_ids[:20]}")
    duplicate_rows = len(rows) - len({(row["id"], row["ret"]) for row in rows})
    if duplicate_rows:
        errors.append(f"duplicate whole rows: {duplicate_rows}")
    empty_answers = [row["id"] for row in rows if not row["ret"].strip()]
    if empty_answers:
        errors.append(f"empty answers: {empty_answers[:20]}")
    return errors


def _validate_written_file(path: Path, expected_count: int) -> None:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("Output must be UTF-8 without BOM.")
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        if header != ["id", "ret"]:
            raise ValueError(f"Invalid header: {header}")
        count = 0
        for line_number, row in enumerate(reader, start=2):
            count += 1
            if len(row) != 2:
                raise ValueError(f"Line {line_number} has {len(row)} columns, expected 2.")
        if count != expected_count:
            raise ValueError(f"Written row count is {count}, expected {expected_count}.")


if __name__ == "__main__":
    main()
