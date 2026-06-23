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
    "route",
    "policy_category",
    "manual_hint",
    "hard_error",
    "suspected_wrong_answer",
    "notes",
]


POLICY_REQUIRED_TERMS = {
    "return_7day": ("退", "换", "7天"),
    "invoice": ("发票",),
    "refund": ("退款", "退回", "到账"),
    "package_damage": ("破损", "包装", "售后"),
    "missing_item": ("补发", "补寄", "少", "漏发"),
    "complaint": ("投诉", "平台", "证据"),
    "quality_problem": ("质量", "退货", "换货", "维修", "退款"),
    "after_sales_scope": ("售后", "维修"),
    "manual_damage_repair": ("人为", "维修", "费用"),
    "logistics": ("物流", "快递", "配送", "发货", "运费"),
    "warranty": ("质保", "保修", "售后"),
    "expiry": ("保质期", "临期", "过期"),
    "trade_in": ("以旧换新", "活动规则", "旧机"),
    "trial": ("试用", "活动规则"),
    "coupon": ("优惠券", "券面规则", "适用"),
}


ALL_MANUAL_NAMES = (
    "吹风机手册",
    "健身单车手册",
    "发电机手册",
    "烤箱手册",
    "空调手册",
    "冰箱手册",
    "洗碗机手册",
    "电钻手册",
    "健身追踪器手册",
    "人体工学椅手册",
    "功能键盘手册",
    "空气净化器手册",
    "蒸汽清洁机手册",
    "可编程温控器手册",
    "VR头显手册",
    "儿童电动摩托车手册",
    "蓝牙激光鼠标手册",
    "摩托艇手册",
    "水泵手册",
    "相机手册",
    "汇总英文手册",
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Check A榜 public submission before upload.")
    parser.add_argument("--questions", required=True)
    parser.add_argument("--submission", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    questions_path = Path(args.questions)
    submission_path = Path(args.submission)
    output_path = Path(args.output)

    questions = _read_questions(questions_path)
    submission, file_errors = _read_submission(submission_path)
    duplicate_ret_ids = _duplicate_ret_ids(submission)
    expected_ids = [row["id"] for row in questions]

    rows = []
    missing_ids = set(expected_ids) - set(submission)
    extra_ids = set(submission) - set(expected_ids)
    duplicate_ret_set = set(duplicate_ret_ids)

    for question_row in questions:
        question_id = question_row["id"]
        question = normalize_question(question_row["question"])
        route = route_question(question)
        answer = submission.get(question_id, "")
        hard_notes: list[str] = []
        suspected_notes: list[str] = []

        if question_id in missing_ids:
            hard_notes.append("missing_id")
        if not answer.strip():
            hard_notes.append("empty_answer")
        if question_id in duplicate_ret_set:
            hard_notes.append("duplicate_ret")
        _check_answer_quality(answer, route, hard_notes, suspected_notes)

        rows.append(
            {
                "id": question_id,
                "route": route["route"],
                "policy_category": route["policy_category"],
                "manual_hint": route["manual_hint"],
                "hard_error": 1 if hard_notes else 0,
                "suspected_wrong_answer": 1 if suspected_notes else 0,
                "notes": ";".join([*hard_notes, *suspected_notes]),
            }
        )

    if missing_ids:
        file_errors.append(f"missing_ids={len(missing_ids)}")
    if extra_ids:
        file_errors.append(f"extra_ids={len(extra_ids)}")
    if len(submission) != len(expected_ids):
        file_errors.append(f"row_count={len(submission)},expected={len(expected_ids)}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    hard_error = sum(int(row["hard_error"]) for row in rows) + len(file_errors)
    suspected = sum(int(row["suspected_wrong_answer"]) for row in rows)
    suspected_rate = suspected / max(1, len(rows))
    print(f"Checked {len(rows)} rows: {output_path}")
    print(f"hard_error={hard_error}")
    print(f"suspected_wrong_answer={suspected} ({suspected_rate:.2%})")
    if file_errors:
        print("file_errors=" + ";".join(file_errors))
    if hard_error:
        raise SystemExit(1)


def _read_questions(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    return [{"id": str(row.get("id", "")).strip(), "question": row.get("question", "")} for row in rows]


def _read_submission(path: Path) -> tuple[dict[str, str], list[str]]:
    errors: list[str] = []
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append("has_bom")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, [])
        if header != ["id", "ret"]:
            errors.append(f"bad_header={header}")
        rows = list(reader)
    submission: dict[str, str] = {}
    seen: set[str] = set()
    for line_number, row in enumerate(rows, start=2):
        if len(row) != 2:
            errors.append(f"bad_column_count_line_{line_number}")
            continue
        question_id, answer = row[0].strip(), row[1]
        if question_id in seen:
            errors.append(f"duplicate_id={question_id}")
        seen.add(question_id)
        submission[question_id] = answer
    return submission, errors


def _duplicate_ret_ids(submission: dict[str, str]) -> list[str]:
    by_answer: dict[str, list[str]] = {}
    for question_id, answer in submission.items():
        normalized = " ".join(answer.split())
        by_answer.setdefault(normalized, []).append(question_id)
    duplicate_ids: list[str] = []
    for ids in by_answer.values():
        if len(ids) > 1:
            duplicate_ids.extend(ids)
    return duplicate_ids


def _check_answer_quality(
    answer: str,
    route: dict[str, object],
    hard_notes: list[str],
    suspected_notes: list[str],
) -> None:
    route_name = str(route["route"])
    category = str(route["policy_category"])
    manual_hint = str(route["manual_hint"])
    if route_name == "policy":
        required = POLICY_REQUIRED_TERMS.get(category, ("政策", "售后"))
        if not any(term in answer for term in required):
            suspected_notes.append(f"missing_policy_terms:{category}")
        if category == "invoice" and "发票" not in answer:
            suspected_notes.append("invoice_without_invoice")
        if category == "refund" and "退款" not in answer:
            suspected_notes.append("refund_without_refund")
        if category == "return_7day" and not any(term in answer for term in ("退", "换")):
            suspected_notes.append("return_without_return_or_exchange")
    elif route_name == "manual_en":
        ascii_letters = sum(1 for char in answer if char.isascii() and char.isalpha())
        cjk = sum(1 for char in answer if "\u4e00" <= char <= "\u9fff")
        if ascii_letters <= max(30, cjk):
            suspected_notes.append("english_question_non_english_answer")
        if "汇总英文手册" not in answer and "English Manual" not in answer:
            suspected_notes.append("english_manual_source_missing")
    elif route_name == "manual_zh":
        if not any(term in answer for term in ("步骤", "说明", "操作", "注意", "结论")):
            suspected_notes.append("manual_answer_without_steps")
        wrong_manuals = [name for name in ALL_MANUAL_NAMES if name != manual_hint and name in answer]
        if manual_hint and manual_hint not in answer:
            suspected_notes.append("manual_source_missing")
        if wrong_manuals:
            suspected_notes.append(f"possible_wrong_manual:{'|'.join(wrong_manuals[:3])}")


if __name__ == "__main__":
    main()
