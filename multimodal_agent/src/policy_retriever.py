from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .retriever import SearchResult


@dataclass(frozen=True)
class PolicyEntry:
    chunk_id: str
    category: str
    title: str
    keywords: tuple[str, ...]
    text: str


POLICY_ENTRIES: tuple[PolicyEntry, ...] = (
    PolicyEntry(
        chunk_id="policy_logistics_township_delivery",
        category="logistics_policy",
        title="乡镇配送、运费和时效",
        keywords=("乡镇", "配送", "送达", "运费", "多久", "时效", "delivery", "shipping", "town", "village", "freight"),
        text=(
            "您好，我们的商品支持送到大部分乡镇，具体能否送达取决于收货地址。"
            "送到乡镇一般不需要额外加运费，和市区运费一致。正常情况下下单后48小时发货，"
            "乡镇地区3-5天可收到，偏远乡镇可能需要5-7天。"
            "\nEnglish reference: Most products can be delivered to many towns or villages, depending on the exact address. "
            "Township delivery usually does not require extra freight. Orders are normally shipped within 48 hours; "
            "delivery usually takes 3-5 days, or 5-7 days for remote areas."
        ),
    ),
    PolicyEntry(
        chunk_id="policy_logistics_waiting_pickup",
        category="logistics_policy",
        title="物流待揽收",
        keywords=("待揽收", "揽收", "物流", "快递", "快递员", "24小时", "pickup", "collected", "courier", "tracking"),
        text=(
            "您好，物流显示待揽收，大概率是商品已打包完成，等待快递员上门取件。"
            "一般24小时内会完成揽收；若超过24小时仍未揽收，可以联系客服催促快递方尽快上门。"
            "\nEnglish reference: If tracking shows waiting for pickup, the parcel is usually packed and waiting for the courier. "
            "Pickup is normally completed within 24 hours. If it remains uncollected after 24 hours, contact customer service to urge the courier."
        ),
    ),
    PolicyEntry(
        chunk_id="policy_after_sales_repeat_repair_failure",
        category="after_sales_policy",
        title="维修后短期复发",
        keywords=("售后", "维修", "10天", "同样故障", "不彻底", "免费", "质保", "repair", "same fault", "warranty", "after-sales"),
        text=(
            "您好，非常抱歉给您带来困扰。维修后短期内出现同样故障，且确认是上次维修不彻底导致的，"
            "属于维修失误，支持免费重新维修，并延长维修质保期。请提供维修单号和商品故障描述，"
            "客服会安排专业维修人员处理。"
            "\nEnglish reference: If the same fault recurs shortly after repair and is confirmed to be caused by incomplete previous repair, "
            "it is treated as a service error. We support free re-repair and an extended repair warranty. Please provide the repair order number and fault description."
        ),
    ),
)


class PolicyRetriever:
    def search(self, question: str, intent: dict[str, Any] | None = None, top_k: int = 3) -> list[SearchResult]:
        category_hint = self._category_hint(question, intent or {})
        rows: list[SearchResult] = []
        for entry in POLICY_ENTRIES:
            score = self._score_entry(question, entry, category_hint)
            if score <= 0:
                continue
            rows.append(
                SearchResult(
                    chunk_id=entry.chunk_id,
                    text=entry.text,
                    score=score,
                    metadata={
                        "manual_id": "客服政策知识库",
                        "page": 1,
                        "title_path": entry.title,
                        "type": "policy",
                        "policy_category": entry.category,
                        "linked_images": [],
                        "retrieval_source": "policy",
                    },
                )
            )
        return sorted(rows, key=lambda row: row.score, reverse=True)[:top_k]

    def _category_hint(self, question: str, intent: dict[str, Any]) -> str:
        text = f"{question} {intent.get('intent', '')} {intent.get('question_type', '')}".lower()
        if any(term in text for term in ("待揽收", "物流", "配送", "乡镇", "运费", "delivery", "shipping", "courier", "pickup")):
            return "logistics_policy"
        if any(term in text for term in ("售后", "维修", "质保", "退换", "repair", "warranty", "after-sales")):
            return "after_sales_policy"
        return ""

    def _score_entry(self, question: str, entry: PolicyEntry, category_hint: str) -> float:
        text = question.lower()
        hits = 0
        for keyword in entry.keywords:
            if keyword.lower() in text:
                hits += 1
        if hits == 0:
            return 0.0
        score = 2.00 + min(0.30, hits * 0.08)
        if category_hint and category_hint == entry.category:
            score += 0.30
        if re.search(r"\b(10|24|48)\b", text) and any(num in entry.text for num in ("10", "24", "48")):
            score += 0.10
        return score
