from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .question_router import POLICY_KEYWORDS, normalize_question
from .retriever import SearchResult


@dataclass(frozen=True)
class PolicyEntry:
    chunk_id: str
    category: str
    title: str
    keywords: tuple[str, ...]
    text: str


def _policy(chunk_id: str, category: str, title: str, keywords: tuple[str, ...], text: str) -> PolicyEntry:
    return PolicyEntry(chunk_id=chunk_id, category=category, title=title, keywords=keywords, text=text)


POLICY_ENTRIES: tuple[PolicyEntry, ...] = (
    _policy(
        "policy_return_7day_conditions",
        "return_7day",
        "7天无理由退换货条件",
        ("7天", "七天", "无理由", "退换货", "退货", "换货", "条件"),
        "支持7天无理由退换货。处理步骤：1. 确认签收时间仍在7天内。2. 保持商品、配件、赠品、发票和外包装完整，不影响二次销售。3. 在订单售后入口提交退货或换货申请，填写原因并上传商品照片。4. 审核通过后按售后地址寄回，仓库验收后办理退款或换货。",
    ),
    _policy(
        "policy_return_shipping_fee",
        "return_7day",
        "退换货运费承担",
        ("运费", "承担", "退货运费", "换货运费", "质量问题", "无理由"),
        "运费按原因区分：因商品质量问题、错发、漏发、运输破损导致的退换货，由商家承担合理运费；因个人不喜欢、拍错、尺寸颜色主观原因申请7天无理由退换货，寄回运费通常由买家承担。寄回前请保留快递单号和运费凭证。",
    ),
    _policy(
        "policy_exchange_process",
        "return_7day",
        "换货流程",
        ("换货", "其他款式", "更大尺寸", "差价", "换成"),
        "换货流程：1. 在订单售后入口选择换货并说明目标款式、颜色或尺寸。2. 如存在差价，按页面或客服确认结果补差价或退差价。3. 将原商品按审核地址寄回。4. 仓库验收无误后安排新商品发出。若原商品影响二次销售，可能无法按无理由换货处理。",
    ),
    _policy(
        "policy_return_without_package",
        "return_7day",
        "退换货包装要求",
        ("包装盒", "包装丢了", "原包装", "包装费", "外包装"),
        "退换货建议保留原包装。原包装丢失时，仍可提交售后申请，但需保证商品、配件、赠品和发票完整，并使用牢固包装寄回。若因包装缺失导致商品运输损坏或影响二次销售，可能影响退款、换货或需要承担相应损失。",
    ),
    _policy(
        "policy_over_7day_return",
        "return_7day",
        "超过7天后的退货",
        ("超过7天", "过了7天", "还能退", "已经使用过", "用过"),
        "超过7天无理由期限后，不能按无理由退货处理。若商品存在质量问题，可按售后质保申请维修、换货或退货；若只是个人原因或已正常使用后不想要，一般不支持退货。建议提交故障照片、视频和订单号，由售后按质量问题规则判定。",
    ),
    _policy(
        "policy_invoice_types",
        "invoice",
        "发票类型",
        ("发票", "发票类型", "电子发票", "纸质发票", "专票", "普票"),
        "商品支持开具发票，常见类型包括电子普通发票、纸质普通发票；如需增值税专用发票，以店铺和订单支持范围为准。处理步骤：1. 下单或付款后在订单发票入口申请。2. 填写个人或公司抬头、税号、邮箱等信息。3. 发票开具后会通过订单页或邮箱提供。",
    ),
    _policy(
        "policy_invoice_time",
        "invoice",
        "发票开具和收到时间",
        ("多久能收到", "开票时间", "收到发票", "多久开", "发票多久"),
        "发票通常在订单完成或商品发出后进入开具流程。电子发票一般1-3个工作日内开具并发送到订单页或邮箱；纸质发票需要开具后随包裹或另行寄出，时效以物流为准。若超过时效未收到，请提供订单号和发票抬头查询。",
    ),
    _policy(
        "policy_invoice_title_correction",
        "invoice",
        "公司发票抬头和重开",
        ("公司", "抬头", "税号", "写错", "重新开具", "重开"),
        "公司抬头发票需填写准确的公司名称、纳税人识别号和接收邮箱。抬头或税号写错时，若发票未开具可直接修改；若已开具，需先确认原发票是否可红冲或作废，再按正确信息重新开具。请提供订单号、错误发票信息和正确开票资料。",
    ),
    _policy(
        "policy_refund_time",
        "refund",
        "退款到账时间",
        ("退款", "到账", "多久", "几天", "全额退款"),
        "退款会在售后审核通过、退货入库验收或订单取消成功后发起。通常原支付渠道1-7个工作日到账，具体以银行、支付平台或信用卡机构处理时间为准。可在订单售后详情查看退款状态。",
    ),
    _policy(
        "policy_refund_original_route",
        "refund",
        "信用卡和原路退回",
        ("信用卡", "原路返回", "原路退回", "银行卡", "支付渠道"),
        "退款原则上按原支付渠道退回。信用卡支付会退回原信用卡账户，到账时间受发卡行入账周期影响，可能比普通支付更慢。若原渠道异常，平台会按支付机构规则处理或联系用户补充收款信息。",
    ),
    _policy(
        "policy_cancel_paid_order",
        "refund",
        "付款后取消订单",
        ("取消订单", "已经付款", "全额退款", "未发货"),
        "已付款订单能否取消取决于发货状态。未发货时可在订单页申请取消，取消成功后通常全额退款；已发货时需等待包裹拦截成功或签收后按退货流程处理，退款会在拦截或退货验收后发起。",
    ),
    _policy(
        "policy_package_damage_before_sign",
        "package_damage",
        "签收前发现包装破损",
        ("包装破损", "拒收", "签收前", "破损", "运输"),
        "签收前发现包装明显破损、受潮或变形，建议当场拍照并拒收，同时联系商家客服登记。客服会根据物流责任安排补发、换货或退款。请保留外包装照片、快递面单照片和物流异常说明。",
    ),
    _policy(
        "policy_package_damage_after_sign",
        "package_damage",
        "签收后发现破损",
        ("签收后", "拆开包装", "快递员已经离开", "商品损坏", "包装破损"),
        "签收后发现包装或商品破损仍可申请售后。处理步骤：1. 立即拍摄外包装、快递面单、破损部位和商品全貌。2. 保留原包装和所有配件。3. 在订单售后入口提交破损说明。4. 客服核实后安排退换货、补寄或赔付。不要自行丢弃包装，以免影响物流责任判定。",
    ),
    _policy(
        "policy_package_damage_return_effect",
        "package_damage",
        "包装破损对退换货的影响",
        ("影响退换货", "包装破损", "退换货", "商品完好"),
        "单纯外包装运输破损不应直接影响因质量问题或物流原因产生的售后权利；若商品本体完好且申请无理由退换货，仍需尽量保证商品和配件完整。若破损导致商品损坏，按物流破损售后处理。",
    ),
    _policy(
        "policy_missing_item",
        "missing_item",
        "少件漏发处理",
        ("少发", "少了一件", "漏发", "缺少", "配件缺失", "少件"),
        "收到商品少件或漏发时，请先核对订单明细、包裹数量和装箱清单。处理步骤：1. 拍摄外包装、面单、箱内物品和缺少清单。2. 在售后入口选择少件漏发并提交凭证。3. 客服核实仓库发货记录后安排补发或退款。确认漏发时补发运费由商家承担。",
    ),
    _policy(
        "policy_missing_item_delay",
        "missing_item",
        "补发超时",
        ("补发", "补寄", "一周", "还没补发", "超时"),
        "已承诺补发但长时间未发出时，可要求客服升级处理。请提供订单号、售后单号和客服承诺补发的记录。客服应核查补发单状态，若缺货需明确预计时间；无法补发时应提供退款、换货或其他可接受方案。",
    ),
    _policy(
        "policy_quality_once_broken",
        "quality_problem",
        "使用一次就坏",
        ("质量问题", "一次就坏", "刚用就坏", "坏了", "故障"),
        "商品正常使用一次就出现故障，优先按质量问题处理。处理步骤：1. 停止继续使用，避免扩大损坏。2. 拍摄故障视频、商品序列号和订单信息。3. 提交售后申请并说明使用场景。4. 经检测确认非人为损坏后，可按规则维修、换货或退款。",
    ),
    _policy(
        "policy_not_as_described",
        "quality_problem",
        "商品与图片或描述不一致",
        ("图片不一样", "颜色偏差", "详情页", "描述不一致", "不一致", "不支持", "功能不一致", "实际不支持", "续航"),
        "商品实物与页面图片、颜色、功能或详情描述明显不一致，可按描述不符提交售后或投诉。请保留详情页截图、实物照片或功能测试视频。核实属实后，可申请退货退款、换货或差价补偿；涉及虚假宣传的，可要求平台介入。",
    ),
    _policy(
        "policy_minor_defect_exchange",
        "quality_problem",
        "轻微瑕疵换货",
        ("轻微划痕", "瑕疵", "不影响使用", "换货"),
        "商品有轻微划痕或瑕疵时，可以提交换货或补偿申请。是否支持换货取决于瑕疵程度、是否影响二次销售以及库存情况。请上传清晰照片，客服核实后给出换货、维修、补偿或退货方案。",
    ),
    _policy(
        "policy_fake_or_used_goods",
        "complaint",
        "疑似假货、二手或污渍商品投诉",
        ("假货", "二手", "拆封", "污渍", "验证", "正品", "翻新机"),
        "收到疑似假货、二手、拆封、污渍或翻新商品时，请立即停止使用并保留证据。处理步骤：1. 拍摄外包装、封签、商品细节、序列号和检测结果。2. 在售后入口申请退货退款并选择商品问题。3. 同步发起投诉，要求平台核验商家资质和商品来源。核实属实后可要求退货退款及合理补偿。",
    ),
    _policy(
        "policy_false_advertising_complaint",
        "complaint",
        "虚假宣传投诉",
        ("虚假宣传", "宣传功能", "实际不一样", "投诉", "功能和实际"),
        "如页面宣传功能与实际商品不一致，可按虚假宣传或描述不符投诉。请提供宣传页面截图、订单信息、实际测试视频和沟通记录。平台核实后，可要求商家退货退款、换货、补偿或修改宣传信息。",
    ),
    _policy(
        "policy_customer_service_no_response",
        "complaint",
        "客服不回复",
        ("客服没人管", "客服不回复", "没人管", "联系不上", "不处理"),
        "客服长期不回复时，可保留聊天记录并申请平台介入。处理步骤：1. 在订单售后页补充问题和证据。2. 截图客服未回复记录。3. 通过平台投诉入口升级。4. 要求给出明确处理时限、责任人和售后方案。",
    ),
    _policy(
        "policy_courier_bad_attitude",
        "complaint",
        "快递员态度差投诉",
        ("快递员", "态度", "辱骂", "送货", "投诉"),
        "快递员态度恶劣或辱骂用户，应保留快递单号、派送时间、录音或聊天记录，并向商家客服和快递公司同步投诉。商家客服应协助反馈物流方，要求道歉、核查处理结果；若影响签收或造成损失，再按物流异常处理。",
    ),
    _policy(
        "policy_complaint_escalation",
        "complaint",
        "投诉升级处理",
        ("我要投诉", "平台介入", "升级", "赔偿", "补偿"),
        "投诉升级时请集中提交订单号、售后单号、照片视频、聊天记录和诉求。客服应先确认事实，再给出可执行方案：退货退款、换货、补发、维修、补偿或平台介入。赔偿金额需依据实际损失、平台规则和责任认定确定，不能口头承诺无法执行的金额。",
    ),
    _policy(
        "policy_after_sales_scope",
        "after_sales_scope",
        "售后维修服务范围",
        ("售后维修", "维修服务范围", "售后服务", "维修范围", "售后"),
        "售后维修通常覆盖正常使用中出现的质量故障、性能故障、非人为损坏和符合质保规则的部件问题。申请时需提供订单号、商品型号、故障描述、照片或视频。售后会根据质保期、故障原因和检测结果提供维修、换货或退款方案。",
    ),
    _policy(
        "policy_human_damage_repair",
        "manual_damage_repair",
        "人为损坏和维修费用",
        ("人为损坏", "维修费用", "保外", "收费", "配件费"),
        "人为损坏通常不属于免费质保范围，但可申请付费维修。费用由检测结果、配件价格、人工费和往返物流费决定。处理步骤：1. 提交故障照片和订单号。2. 售后检测后报价。3. 用户确认费用后维修。4. 若不接受报价，可选择寄回或按平台规则处理。",
    ),
    _policy(
        "policy_warranty_card_lost",
        "warranty",
        "售后保障卡丢失",
        ("保障卡", "卡丢了", "售后保障", "质保凭证"),
        "售后保障卡丢失不一定影响售后。可使用订单记录、支付凭证、商品序列号和购买账号作为售后凭证。若商品仍在质保期内且故障符合规则，仍可申请售后服务。",
    ),
    _policy(
        "policy_warranty_in_period_fee",
        "warranty",
        "质保期内维修收费争议",
        ("质保期内", "免费维修", "配件费", "收取配件费", "更换配件"),
        "质保期内因非人为质量问题产生的维修和必要配件更换，原则上不应额外收费。若售后要求收取配件费，请要求提供检测报告、收费依据和费用明细；确认属于质保范围时，可要求免收费用并升级平台介入。",
    ),
    _policy(
        "policy_repair_delay",
        "after_sales_delay",
        "维修超时",
        ("维修", "半个月", "15天", "还没修好", "超时", "超过承诺"),
        "维修超过承诺时效时，可要求客服说明当前检测、配件、维修和发回节点。请提供维修单号和寄修物流单号。若无合理原因长期超时，可要求升级处理，选择继续维修并明确时限、换货、退款或其他补偿方案。",
    ),
    _policy(
        "policy_repeat_repair_failure",
        "after_sales_delay",
        "维修后同故障复发",
        ("同样故障", "复发", "不彻底", "重新维修", "维修失误"),
        "维修后短期内同一故障复发，且确认与上次维修不彻底有关，应按维修服务问题处理。可要求免费重新维修、优先处理，并记录新的维修质保期。请提供前次维修单号、故障视频和复发时间。",
    ),
    _policy(
        "policy_expiry_near",
        "expiry",
        "临期商品处理",
        ("保质期", "临期", "1个月", "15天", "快过期", "生产日期"),
        "收到临期商品时，先核对页面是否明确标注临期、保质期和生产日期。若页面未标注或与承诺不符，可申请退货退款；食品受潮、包装破损或影响食用安全时，应停止食用并提交照片、批次号和订单信息。补偿需按平台规则和实际损失处理。",
    ),
    _policy(
        "policy_expired_goods",
        "expiry",
        "过期商品处理",
        ("过期", "已过期", "无法食用", "食品安全"),
        "收到过期商品应立即停止使用或食用，保留包装、生产日期、保质期、批次号和订单信息。可申请退货退款并投诉商品安全问题。若已食用后身体不适，建议及时就医并保留诊断记录，再按平台规则主张合理损失。",
    ),
    _policy(
        "policy_logistics_township_delivery",
        "logistics",
        "乡镇配送、运费和时效",
        ("乡镇", "配送", "送达", "运费", "多久", "时效"),
        "大部分商品支持配送到乡镇，是否可达以具体收货地址和物流线路为准。一般不因乡镇地址额外加收运费，偏远地区可能延长时效。下单前可提供省市区县乡镇地址给客服确认，发货后以物流轨迹为准。",
    ),
    _policy(
        "policy_international_delivery",
        "logistics",
        "海外配送",
        ("国外", "海外", "国际", "寄到国外", "国际运费"),
        "是否支持寄到国外取决于商品类型、目的地国家和物流渠道。国际订单可能涉及额外运费、清关、税费和更长运输时效。下单前请提供目的地国家、邮编和商品清单，由客服确认是否可发、运费和预计时效。",
    ),
    _policy(
        "policy_lost_package",
        "logistics",
        "快递丢失",
        ("快递丢失", "物流丢失", "没收到", "赔偿", "丢件"),
        "快递疑似丢失时，请先提供订单号和物流单号，客服会联系快递核查。确认丢件后，可按用户选择安排补发或退款。赔偿以商品金额、平台规则和物流责任认定为准，处理期间请不要自行确认收货。",
    ),
    _policy(
        "policy_delivery_when_absent",
        "logistics",
        "派送时不在家",
        ("不在家", "送达时", "派送", "改派", "自提"),
        "派送时不在家，可联系快递员改约派送时间、放置代收点或到站点自提。贵重或易损商品不建议随意放门口。若物流显示已签收但本人未收，请及时联系快递和客服核查签收凭证。",
    ),
    _policy(
        "policy_shipping_delay",
        "logistics",
        "订单发货延迟",
        ("发货延迟", "还没发货", "发货", "延迟", "催发"),
        "订单超过承诺时间未发货时，可先查看订单状态和预计发货时间。若无明确原因，可联系客服催发；缺货或无法按时发货时，应告知预计时间，并允许用户选择继续等待、换货或取消订单退款。",
    ),
    _policy(
        "policy_manual_request",
        "manual_or_support",
        "纸质说明书和电子说明书",
        ("说明书", "纸质版", "电子版", "哪里可以找到"),
        "商品说明书以包装内随附和电子版为准。若需要电子版，可在商品详情页、订单页附件、品牌官网或联系客服获取。若纸质说明书缺失，可提交订单号和商品型号，客服核实后补发电子版或协助补寄纸质版。",
    ),
    _policy(
        "policy_smart_customer_service_scope",
        "manual_or_support",
        "智能客服解答范围",
        ("智能客服", "解答不了", "人工客服", "哪些问题"),
        "智能客服可解答商品使用、说明书操作、售后流程、物流、退款、发票等常见问题。若涉及复杂投诉、金额补偿、检测结论、订单异常或智能客服无法判断的问题，应转人工客服，并提供订单号、问题描述和相关证据。",
    ),
    _policy(
        "policy_installation_service",
        "installation_service",
        "上门安装和安装收费",
        ("上门安装", "安装服务", "配件费", "安装人员", "额外收取"),
        "是否提供上门安装以商品页面和订单服务为准。若页面承诺免费安装，安装人员额外收费需提供收费项目、配件清单和票据；未经确认的额外收费可拒绝。若安装操作导致商品损坏，请拍照留证并要求安装服务方和商家共同处理维修、换货或赔偿。",
    ),
    _policy(
        "policy_home_repair_large_item",
        "after_sales_scope",
        "大型设备上门检修",
        ("大型设备", "上门检修", "拉回仓库", "现场修复", "运输损坏"),
        "大型设备上门检修后需拉回维修时，应先确认故障原因、预计维修周期、运输方式和风险责任。拉回前拍摄设备外观、序列号和包装状态，并要求售后出具取件或维修单。运输中新增损坏由责任方按记录处理。",
    ),
    _policy(
        "policy_trial_fault",
        "quality_problem",
        "试用期故障",
        ("试用", "试用装", "试用期间", "延长试用", "故障商品"),
        "试用服务是否支持以活动规则为准。试用期间若出现非人为故障，应停止使用并提交故障证据；可按活动规则申请更换、维修或终止试用。是否延长试用期需看活动条款，不能默认承诺延长。",
    ),
    _policy(
        "policy_trade_in",
        "trade_in",
        "以旧换新服务",
        ("以旧换新", "旧换新"),
        "是否支持以旧换新以商品页面和活动规则为准。若页面有以旧换新入口，可按流程提交旧机信息、估价、回收地址和新订单；若页面未标注该服务，通常不能直接承诺支持。旧机回收价格、补贴和验机结果以活动规则为准。",
    ),
    _policy(
        "policy_trial_sample",
        "trial",
        "试用装和试用服务",
        ("试用装", "试用", "延长试用"),
        "是否提供试用装或试用服务以商品页面和活动规则为准。若页面未展示试用入口，一般不默认提供。申请试用时请确认试用期限、押金、退回方式、损坏责任和是否支持延长。试用期间出现非人为故障，可按活动规则申请更换或终止试用。",
    ),
    _policy(
        "policy_coupon_scope",
        "coupon",
        "优惠券适用范围",
        ("优惠券", "优惠", "券", "所有商品"),
        "优惠券是否适用于所有商品，以券面规则为准。使用前请查看适用品类、店铺范围、满减门槛、有效期、是否可叠加和排除商品。若结算页无法使用，通常说明商品、金额、时间或账号条件不满足。",
    ),
)


class PolicyRetriever:
    def search(self, question: str, intent: dict[str, Any] | None = None, top_k: int = 3) -> list[SearchResult]:
        normalized = normalize_question(question)
        intent = intent or {}
        category_hint = str(intent.get("policy_category") or self._category_hint(normalized, intent))
        rows: list[SearchResult] = []
        for entry in POLICY_ENTRIES:
            score = self._score_entry(normalized, entry, category_hint)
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
        best_category = ""
        best_score = 0
        for category, keywords in POLICY_KEYWORDS.items():
            score = sum(max(1, len(keyword)) for keyword in keywords if keyword.lower() in text)
            if score > best_score:
                best_category = category
                best_score = score
        return best_category

    def _score_entry(self, question: str, entry: PolicyEntry, category_hint: str) -> float:
        text = question.lower()
        hits = sum(1 for keyword in entry.keywords if keyword.lower() in text)
        if hits == 0 and category_hint != entry.category:
            return 0.0
        score = 1.0 + min(0.75, hits * 0.15)
        if category_hint and category_hint == entry.category:
            score += 1.25
        if re.search(r"\b(7|15|24|48)\b", text) and re.search(r"\b(7|15|24|48)\b", entry.text):
            score += 0.10
        return score
