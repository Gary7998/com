from __future__ import annotations

import re
from typing import Any


POLICY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "return_7day": ("7天", "七天", "无理由", "退换货", "退货", "换货", "能换", "尺寸差价", "更大的尺寸", "包装盒丢了", "超过7天"),
    "invoice": ("发票", "抬头", "公司抬头", "纸质发票", "电子发票", "重开"),
    "refund": ("退款", "到账", "原路返回", "信用卡", "取消订单", "全额退款"),
    "package_damage": ("包装破损", "包装损坏", "破损", "受潮", "签收", "当场验货", "拆开包装"),
    "missing_item": ("少发", "少了一件", "缺少", "漏发", "补发", "补寄", "配件缺失"),
    "complaint": ("投诉", "辱骂", "态度", "没人管", "客服不回复", "虚假宣传", "假货", "二手", "污渍", "翻新机"),
    "quality_problem": ("质量问题", "一次就坏", "瑕疵", "划痕", "颜色", "图片不一样", "详情页", "描述不一致", "不一致", "不支持", "功能不一致", "续航", "试用期间", "已经使用过"),
    "after_sales_scope": ("售后", "维修服务范围", "质保", "售后服务", "保障卡", "终身维修", "维修范围"),
    "manual_damage_repair": ("人为损坏", "维修费用", "保外", "配件费", "收费维修"),
    "logistics": ("物流", "快递", "配送", "送达", "乡镇", "国外", "运费", "丢失", "不在家", "发货"),
    "warranty": ("保修", "质保期", "质保", "售后保障卡", "三包"),
    "expiry": ("保质期", "过期", "临期", "生产日期", "食品"),
    "after_sales_delay": ("半个月", "15天", "维修时间", "还没修好", "超时", "超过承诺"),
    "installation_service": ("上门安装", "安装人员", "安装服务", "配件费", "操作不规范"),
    "manual_or_support": ("说明书", "电子版", "纸质版", "智能客服", "人工客服"),
    "trade_in": ("以旧换新", "旧换新"),
    "trial": ("试用装", "试用", "延长试用"),
    "coupon": ("优惠券", "优惠", "券"),
}


MANUAL_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("吹风机手册", ("吹风机", "化油器", "冷机", "热机")),
    ("健身单车手册", ("健身单车", "单车", "预设运动", "心率目标", "体能测试")),
    ("发电机手册", ("发电机", "燃油", "消音器", "交流电", "火花塞", "发动机机油")),
    ("烤箱手册", ("烤箱", "烤架", "烤盘", "催化侧面板", "油脂过滤器")),
    ("空调手册", ("空调", "遥控器", "等离子", "制冷", "自动重启", "3M多重防护")),
    ("冰箱手册", ("冰箱", "冰柜")),
    ("洗碗机手册", ("洗碗机", "专用盐", "洗涤剂", "亮碟剂", "餐具篮", "喷淋臂")),
    ("电钻手册", ("电钻", "DCB101", "DCB107", "DCB112", "夹头", "电池组", "腰带挂钩", "批头夹")),
    ("健身追踪器手册", ("健身追踪器", "表带", "皮肤温度", "运动应用", "锁屏", "消费支付")),
    ("人体工学椅手册", ("人体工学椅", "椅子", "扶手", "椅背", "头枕", "腰枕")),
    ("功能键盘手册", ("功能键盘", "键盘", "轴体", "CAM软件", "硬件模式")),
    ("空气净化器手册", ("空气净化器", "空气质量", "灰尘传感器")),
    ("蒸汽清洁机手册", ("蒸汽清洁机", "硬质地面")),
    ("可编程温控器手册", ("温控器", "热泵", "端子", "日程", "警报界面")),
    ("VR头显手册", ("VR头显", "遮光罩", "耳塞", "游玩区域", "处理器单元")),
    ("儿童电动摩托车手册", ("儿童电动摩托车", "挡泥板", "前轮")),
    ("蓝牙激光鼠标手册", ("蓝牙激光鼠标", "WIDCOMM", "快速配对", "鼠标")),
    ("摩托艇手册", ("摩托艇", "拖曳速度", "滑航速度", "水上", "深水")),
    ("水泵手册", ("水泵", "抽水", "油箱滤网")),
    ("相机手册", ("混合即时相机", "相纸盒", "自动打印", "手动打印")),
)


ENGLISH_PRODUCT_KEYWORDS = (
    "boat",
    "jetski",
    "camera",
    "motherboard",
    "pressure cooker",
    "air fryer",
    "electric toothbrush",
    "coffee",
    "earphones",
    "ereader",
    "fax",
    "grill",
    "landline",
    "lawn mower",
    "microwave",
    "vacuum",
    "snowmobile",
    "television",
    "antenna",
)


def route_question(question: str) -> dict[str, Any]:
    normalized = normalize_question(question)
    language = "en" if _is_english(normalized) else "zh"
    manual_hint = _manual_hint(normalized, language)
    product_hint = _product_hint(normalized, language, manual_hint)
    policy_category = "" if manual_hint else _policy_category(normalized)

    if manual_hint:
        route = "manual_en" if language == "en" else "manual_zh"
    elif policy_category:
        route = "policy"
    else:
        route = "unknown"

    return {
        "route": route,
        "policy_category": policy_category,
        "manual_hint": manual_hint,
        "product_hint": product_hint,
        "language": language,
        "question_type": _question_type(normalized, route, policy_category),
        "keywords": _matched_keywords(normalized, manual_hint, policy_category),
    }


def normalize_question(question: str) -> str:
    text = str(question or "")
    text = text.replace("\\n", " ").replace("\n", " ")
    text = text.replace('\\"', '"').replace('"', " ")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" ,，。")


def _is_english(text: str) -> bool:
    ascii_letters = sum(1 for char in text if char.isascii() and char.isalpha())
    cjk = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return ascii_letters > max(12, cjk * 2)


def _manual_hint(text: str, language: str) -> str:
    lowered = text.lower()
    if language == "en":
        if any(keyword in lowered for keyword in ENGLISH_PRODUCT_KEYWORDS):
            return "汇总英文手册"
        return "汇总英文手册"
    for manual_id, keywords in MANUAL_KEYWORDS:
        if any(keyword.lower() in lowered for keyword in keywords):
            return manual_id
    return ""


def _product_hint(text: str, language: str, manual_hint: str) -> str:
    lowered = text.lower()
    if language == "en":
        explicit_aliases = (
            ("snowmobile", ("snowmobile",)),
            ("electric toothbrush", ("electric toothbrush", "toothbrush")),
            ("pressure cooker", ("pressure cooker", "air fryer", "multi-use pressure cooker")),
            ("motherboard", ("motherboard",)),
            ("jetski", ("jetski", "personal watercraft")),
            ("ereader", ("ereader", "e-reader")),
            ("lawn mower", ("lawn mower", "mower")),
            ("television", ("television", "tv")),
            ("microwave", ("microwave", "over-the-range")),
            ("camera", ("camera",)),
            ("earphones", ("earphones", "earbuds", "headphones")),
            ("fax", ("fax", "facsimile")),
            ("boat", ("boat", "jet boat")),
        )
        for product, terms in explicit_aliases:
            if any(term in lowered for term in terms):
                return product
        aliases = (
            ("electric toothbrush", ("electric toothbrush", "toothbrush", "brushsync", "oral care")),
            ("pressure cooker", ("pressure cooker", "air fryer", "quick release", "pressure cooking")),
            ("motherboard", ("motherboard", "pci express", "bios", "asus", "slot")),
            ("jetski", ("jetski", "personal watercraft", "watercraft", "vessels")),
            ("snowmobile", ("snowmobile",)),
            ("boat", ("boat", "jet thrust nozzle", "pre-operation", "jet wash", "bimini")),
            ("camera", ("camera", "battery pack", "lens", "shutter", "eos")),
            ("earphones", ("earphones", "earbuds", "headphones")),
            ("ereader", ("ereader", "e-reader", "kindle")),
            ("fax", ("fax", "facsimile")),
            ("television", ("television", "tv")),
            ("vacuum", ("vacuum", "cleaner")),
            ("microwave", ("microwave",)),
            ("lawn mower", ("lawn mower", "mower")),
        )
        for product, terms in aliases:
            if any(term in lowered for term in terms):
                return product
        return ""
    return manual_hint.replace("手册", "") if manual_hint else ""


def _policy_category(text: str) -> str:
    lowered = text.lower()
    best_category = ""
    best_score = 0
    for category, keywords in POLICY_KEYWORDS.items():
        score = sum(max(1, len(keyword)) for keyword in keywords if keyword.lower() in lowered)
        if score > best_score:
            best_category = category
            best_score = score
    return best_category


def _question_type(text: str, route: str, policy_category: str) -> str:
    if route == "policy":
        return policy_category or "policy"
    if route.startswith("manual"):
        if any(term in text for term in ("如何", "步骤", "安装", "拆卸", "清洁", "更换", "设置", "操作")):
            return "operation_steps"
        if any(term in text for term in ("哪些", "什么", "介绍", "含义", "功能", "部件")):
            return "manual_explanation"
        return "manual"
    return "unknown"


def _matched_keywords(text: str, manual_hint: str, policy_category: str) -> list[str]:
    lowered = text.lower()
    matches: list[str] = []
    if manual_hint:
        if manual_hint == "汇总英文手册":
            matches.extend(keyword for keyword in ENGLISH_PRODUCT_KEYWORDS if keyword in lowered)
        else:
            for current_manual, keywords in MANUAL_KEYWORDS:
                if current_manual == manual_hint:
                    matches.extend(keyword for keyword in keywords if keyword.lower() in lowered)
                    break
    if policy_category:
        matches.extend(keyword for keyword in POLICY_KEYWORDS.get(policy_category, ()) if keyword.lower() in lowered)
    return matches[:12]
