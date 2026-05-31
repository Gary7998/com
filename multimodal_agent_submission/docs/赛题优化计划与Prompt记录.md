# 多模态客服智能体赛题优化计划与 Prompt 记录

更新时间：2026-05-30

## 1. 当前工程现状

本工程已经具备参赛 MVP 的主链路：

- 已构建手册知识库：`data/processed/chunks.jsonl` 当前包含 21 本手册、4462 个 chunk、2608 个图片文件索引。
- 已实现文本手册解析与图片关联：`src/text_manual_parser.py` 根据 `<PIC>` 标记把手册正文与插图文件关联，并生成 `text` 与 `image_caption` 两类 chunk。
- 已实现 RAG 检索：`src/retriever.py` 使用 bge-small-zh-v1.5 + ChromaDB，并补充了词法匹配、型号/故障码 boost、标题和图片名加权。
- 已接入多模态模型：`src/vl_client.py` 使用 Qwen2.5-VL，支持用户问题 + 图片的意图识别和答案生成。
- 已实现少量政策知识库：`src/policy_retriever.py` 覆盖乡镇配送、待揽收、维修后复发等非产品手册类客服问题。
- 已有批量评测与日志：`src/evaluator.py` 能按 CSV 批量生成答案，并保存 intent、检索证据、最终答案等日志。
- 已有前端工作台：`web/` 和 `api/` 能展示聊天、证据、图片上传和系统状态。

从赛题 1-5 分标准看，当前工程已经从“能跑通”进入“可调优”阶段。下一步的重点不是再堆模型，而是让答案稳定达到 4 分，并在典型题上冲击 5 分：回答完整、结构清楚、证据可信、配图有解释、多问题逐项处理、证据不足时不编造。

## 2. 按赛题能力的差距分析

| 赛题能力 | 当前覆盖 | 主要风险 | 优先级 |
|---|---|---|---|
| 多模态理解 | 已用 Qwen2.5-VL 识别用户图片并生成检索词 | 图片只在在线意图阶段被理解，手册插图 caption 仍主要来自周边文字，遇到纯图片/部件局部图时召回不稳 | P0 |
| RAG 库设计 | 已有正文 chunk、图片 caption chunk、页码、标题、linked_images | 图片关联是基于 `<PIC>` 顺序和周边正文，缺少视觉 caption、产品/部件/故障码结构化 metadata | P0 |
| 精准返回内容和配图 | 检索结果包含 `linked_images`，前端也能展示图片名 | 回答中对图片“为什么有用”的说明偏模板化，未绑定具体步骤或部件 | P0 |
| 多轮对话 | 有 `ConversationState`，保存 last_intent、last_entities、last_sources、turns | 当前 last_entities 基本没有被模型结构化填充，后续追问“那怎么处理”时继承能力有限 | P1 |
| 多问题拆解 | prompt 要求结构化回答，但 agent 仍是一轮统一检索、统一生成 | 用户一次问多个问题时，可能只命中其中一个问题，导致答案不完整 | P0 |
| 幻觉抑制 | 有低分拒答、证据 prompt、政策证据门控 | `prompts/answer_guard.txt` 存在但未接入主链路；生成后缺少自动证据一致性检查 | P0 |
| 微调增强 | README/方案中提到 LoRA/SFT 路线 | 目前没有数据闭环、错误样例格式、微调触发条件 | P2 |
| LLM 裁判对齐 | 附件 3 前 5 题已有基础验收通过 | 评测仍偏关键词命中，缺少模拟 1-5 分裁判的结构、配图、完整性打分 | P0 |

## 3. 最容易扣分的点

1. 图片有返回但没有“图文互补”
   - 当前 `linked_images` 能出现在证据中，但答案常只列文件名。
   - LLM 裁判 5 分要求图片显著提升理解，应改成“步骤/部件/状态 -> 对应图片 -> 图片用途”。

2. 多问题没有真正逐项检索
   - 复杂问题例如“这个零件怎么安装？坏了怎么修？”应拆成安装和故障两个子问题。
   - 当前统一检索可能只覆盖安装或只覆盖维修，影响完整性。

3. 用户图片理解没有反向校验
   - 如果图片模糊或模型识别错部件，系统可能带错检索词。
   - 需要要求模型输出 `visual_confidence` 和 `uncertain_points`，低置信度时追问或让检索保留多个候选。

4. 手册插图 caption 质量不足
   - 目前 image_caption 多为“手册插图 + 关联内容前 180 字”。
   - 对于按钮、状态灯、局部结构图，caption 应包含可检索的视觉实体、位置、文字标识、操作动作。

5. 证据门控仍偏粗
   - 目前按 top1 分数和 policy 类型做门控，但没有检查“问题类型”和“证据类型”是否匹配。
   - 售后、物流、安装、状态灯、参数查询应有不同证据准入规则。

6. 自检 prompt 未进入主流程
   - `prompts/answer_guard.txt` 已存在，但 `CustomerServiceAgent.answer()` 没有在生成后调用。
   - 这会让“证据正确但模型漏答/扩写”的问题进入提交文件。

## 4. 优化路线

### P0：直接影响 4-5 分的改造

1. 增加子问题拆解与逐项 RAG
   - 在意图 JSON 中加入 `sub_questions`。
   - 每个子问题独立生成 search_queries、独立检索、独立证据门控。
   - 最终答案按“问题 1 / 问题 2”逐项回答。
   - 验收：一次提问包含 2 个以上问题时，每个问题都有答复、来源和配图说明。

2. 接入答案自检和修正
   - 将 `answer_guard.txt` 接入 `AnswerGenerator.generate()` 后处理。
   - 输入包含 question、intent、evidence、answer。
   - 自检失败时使用 `fixed_answer`，并在日志中记录 guard issues。
   - 验收：答案没有证据外型号、参数、维修步骤；漏掉来源或配图时能补齐。

3. 强化配图说明
   - evidence 中的 `linked_images` 从字符串升级为结构化对象：`image_path`、`reason`、`related_step`、`source_chunk_id`。
   - 生成 prompt 要求每张图必须说明它帮助理解的具体部件、位置、按钮、状态灯或步骤。
   - 验收：答案不是简单列图片名，而是能说明“图 X 用于查看 Y 位置/状态/安装方向”。

4. 建立 LLM 裁判模拟器
   - 新增离线评测脚本或 prompt，对每条答案按 1-5 分规则打分。
   - 输出 `overall_score`、`missing_points`、`image_helpfulness`、`grounding_risk`。
   - 验收：批量结果能按低分样例排序，方便优先修复。

5. 证据类型门控
   - intent 中增加 `knowledge_route`: `manual_qa` / `logistics_policy` / `after_sales_policy` / `uncertain`。
   - 若 route 是政策类，禁止普通手册 chunk 作为主证据。
   - 若 route 是状态灯/故障码，要求证据中必须包含标识、状态、含义或故障码文本。
   - 验收：售后/物流题不再被产品手册污染；状态灯题必须输出对照表。

### P1：稳定性和召回质量提升

1. 手册插图视觉 caption 离线生成
   - 用 Qwen2.5-VL 对 `知识库资料/插图` 中图片批量生成 caption。
   - caption 字段包含：可见部件、文字标识、状态灯、箭头/编号、操作动作、适用页面。
   - 将视觉 caption 与现有周边文字合并入 image_caption chunk。

2. 真正的 BM25 或 RapidFuzz 词法检索
   - 当前 lexical score 是手写规则，可先保留。
   - 后续可引入 rank-bm25 或 SQLite FTS5，解决长中文短语和英文型号精确命中。

3. 重排器
   - 对 top 20 候选使用 bge-reranker 或 Qwen rerank prompt 做二次排序。
   - 重点区分同一本手册内相邻章节，避免命中封面、警告页或泛化说明。

4. 多轮实体继承
   - intent 输出 `entities`，包含 product、model、part、fault_code、status_light、order_status。
   - `ConversationState.last_entities` 应在每轮更新，并参与下一轮 query rewrite。
   - 对“它、这个、那种情况、刚才那个图”做上下文补全。

5. 前端证据可视化
   - EvidencePanel 不只展示图片名，增加缩略图预览。
   - 允许点击日志和图片，便于人工分析错例。

### P2：增强路线

1. 微调数据集
   - 从 eval logs 中抽取失败样例，整理为三类数据：
     - 意图识别 JSON
     - 图片 caption
     - 证据约束答案
   - 每类都加入拒答/追问样例，避免微调后更容易幻觉。

2. LoRA/QLoRA
   - 优先微调意图识别和客服回答格式，不优先微调知识本身。
   - 微调后仍必须走 RAG 证据门控。

3. 自动错误归因
   - 将失败分为 image_understanding_error、retrieval_miss、bad_evidence、generation_hallucination、format_issue。
   - 针对错误类型决定是调 prompt、调检索，还是补 caption。

## 5. 建议改造顺序

| 顺序 | 任务 | 预期收益 | 工作量 |
|---:|---|---|---|
| 1 | 更新 intent prompt，加入 sub_questions、knowledge_route、entities、visual_confidence | 直接改善多问题、路由和多轮 | 小 |
| 2 | 更新 rag_answer prompt，强制逐项回答、来源和配图用途 | 直接对齐 4-5 分评分 | 小 |
| 3 | 接入 answer_guard 主流程 | 降低幻觉和格式漏项 | 中 |
| 4 | 子问题逐项检索 | 复杂问题完整性明显提升 | 中 |
| 5 | 批量生成手册插图视觉 caption | 图片问题召回和配图解释提升 | 中 |
| 6 | 增加裁判模拟评分脚本 | 形成可量化调优闭环 | 中 |
| 7 | 多轮实体继承完善 | 追问能力提升 | 中 |
| 8 | BM25/reranker | 进一步提升精准召回 | 中 |
| 9 | LoRA/QLoRA | 长期增强，不作为首轮交付依赖 | 大 |

## 6. 面向 5 分答案的固定结构

建议所有答案默认采用以下结构。若用户问题很简单，可以压缩，但不要丢失来源和配图。

```text
结论：直接回答用户核心问题。

处理步骤 / 说明：
1. ...
2. ...
3. ...

相关图示：
- 图片文件名：说明它用于查看哪个部件、按钮、状态灯、安装方向或操作位置。

注意事项：
- 只在涉及安装、拆卸、维修、用电、清洁、安全时输出。

参考来源：
- 手册名，第 N 页，标题。
```

多问题模板：

```text
你这次包含 N 个问题，我分别回答：

问题 1：...
答复：...
相关图示：...
参考来源：...

问题 2：...
答复：...
相关图示：...
参考来源：...

补充提醒：...
```

## 7. Prompt 记录

### 7.1 意图识别 Prompt（建议替换 `prompts/intent.txt`）

```text
你是产品客服智能体的多模态意图识别模块。
请根据用户文字、可见图片信息和上一轮上下文，输出严格 JSON。不要输出 JSON 之外的内容，不要输出推理过程。

用户问题：
{user_message}

上一轮上下文：
{conversation_state}

输出格式：
{
  "intent": "一句话概括用户真实需求",
  "knowledge_route": "manual_qa|logistics_policy|after_sales_policy|uncertain",
  "question_type": "安装|故障排查|部件识别|状态灯解释|参数查询|售后咨询|物流咨询|其他",
  "entities": {
    "product": "",
    "model": "",
    "part": "",
    "fault_code": "",
    "status_light": "",
    "order_status": ""
  },
  "image_description": "没有图片则填无；有图片则描述可见产品、部件、文字标识、状态灯、报错码、位置关系和操作动作",
  "visual_confidence": "high|medium|low|none",
  "uncertain_points": ["图片或文字中无法确认的信息"],
  "sub_questions": [
    {
      "id": "q1",
      "question": "拆分后的子问题",
      "question_type": "安装|故障排查|部件识别|状态灯解释|参数查询|售后咨询|物流咨询|其他",
      "search_queries": ["用于检索知识库的查询1", "查询2", "查询3"],
      "answer_format": "步骤说明|原因解释|对照表|简短结论|追问"
    }
  ]
}

要求：
1. 如果用户一次问多个问题，必须拆成多个 sub_questions，并保留每个问题的原始含义。
2. search_queries 必须保留用户原文中的型号、故障码、图片编号、英文数字混合词，例如 DCB107、DCB112、E01、Manual16_51。
3. 中文问题优先输出中文检索短句；英文问题可输出英文关键词加中文同义词。
4. 如果用户说“这个、它、刚才那个、那怎么办”，应结合上一轮上下文补全实体；无法补全则写入 uncertain_points。
5. 如果图片模糊、局部过小或无法确认产品型号，visual_confidence 设为 low，并在 answer_format 中倾向追问。
6. logistics_policy 用于配送、运费、物流状态、时效；after_sales_policy 用于维修、质保、退换货、售后责任；manual_qa 用于产品手册内容。
```

### 7.2 RAG 回答 Prompt（建议替换 `prompts/rag_answer.txt`）

```text
你是产品客服助手。只能根据给定证据回答用户问题。

用户问题：
{question}

用户意图：
{intent_json}

回复语言：
{response_language}

证据：
{evidence}

回答要求：
1. 只使用证据中的信息，不要编造型号、参数、故障原因、维修步骤、政策承诺或时效。
2. 必须直接回答用户的所有子问题；如果有多个子问题，按“问题 1 / 问题 2”逐项回答。
3. 优先给结论，再给步骤、原因、注意事项；安装、维修、拆卸、清洁、用电相关内容必须给出安全提醒。
4. 如果证据不足，明确说明知识库中未找到足够信息，并具体追问缺少的型号、故障码、订单状态、部件位置或更清晰图片。
5. 每个关键结论必须能对应到证据；不要把常识当作手册内容。
6. 末尾必须列出参考来源，格式为：手册名，第 N 页，标题。政策证据标注为：客服政策知识库，第 N 页，标题。
7. 如果证据包含 linked_images，必须输出“相关图示”，并逐张说明该图帮助理解的具体部件、位置、状态灯、按钮、安装方向或操作步骤。
8. 如果用户询问状态灯、闪烁标识、报错码含义，必须优先输出“标识/状态 -> 含义”的对照项，不要只给排查建议。
9. 必须使用“回复语言”指定的语言回答；中文问题用中文，英文问题用英文。
10. 不要输出推理过程，不要提到你在使用 RAG、chunk 或向量库。

推荐结构：
结论：...

处理步骤 / 说明：
1. ...
2. ...

相关图示：
- 文件名：用于查看...

注意事项：
- ...

参考来源：
- ...
```

### 7.3 答案自检 Prompt（建议替换并接入 `prompts/answer_guard.txt`）

```text
你是客服答案自检模块。
请检查答案是否直接回答问题、是否逐项覆盖所有子问题、是否只基于证据、是否包含来源和相关配图说明。
只输出 JSON，不要输出推理过程。

输入：
{input_json}

检查标准：
1. answer 是否回答了用户的每个子问题。
2. answer 是否包含证据外的型号、参数、故障原因、维修步骤、政策承诺或时效。
3. answer 是否在证据不足时追问或拒答，而不是编造。
4. answer 是否列出参考来源。
5. 证据存在 linked_images 时，answer 是否列出相关图示并说明每张图的用途。
6. 状态灯、闪烁标识、故障码问题是否给出“标识/状态 -> 含义”的对照项。
7. 安装、拆卸、维修、清洁、用电问题是否包含安全提醒。

输出格式：
{
  "pass": true,
  "score_hint": 1,
  "issues": [],
  "fixed_answer": "如需修正，在这里给出修正版；无需修正则原样返回"
}

score_hint 规则：
1 = 未回应问题或严重幻觉。
2 = 部分回应但缺少关键步骤、来源或配图。
3 = 基本回应，结构清楚但深度或图文结合不足。
4 = 回答清晰全面，来源和配图有帮助。
5 = 回答详细、有深度，逐项覆盖问题，图文互补明显，且无证据外内容。
```

### 7.4 查询改写 Prompt（建议替换 `prompts/query_rewrite.txt`）

```text
你是产品手册和客服政策的检索查询改写模块。
请把用户问题、图片描述、结构化实体和上一轮上下文改写为 1 到 5 个检索短句。
只输出 JSON，不要输出推理过程。

输入：
{input_json}

输出格式：
{
  "search_queries": [
    "检索短句1",
    "检索短句2",
    "检索短句3"
  ],
  "must_include_terms": ["必须保留的型号、故障码、状态灯、图片编号"],
  "route": "manual_qa|logistics_policy|after_sales_policy|uncertain"
}

要求：
1. 必须保留型号、故障码、英文数字混合词和图片编号，例如 DCB107、DCB112、E03、Manual16_51。
2. 对图片问题，把可见部件、按钮、文字、状态灯、报错码、箭头编号都转成检索词。
3. 对口语化问题补充手册常见表达，例如“红灯闪”可补充“指示灯 闪烁 含义”。
4. 如果上一轮已有产品或部件实体，本轮用户省略主语时要合并到检索短句。
5. 不要生成超过知识库范围的泛化咨询词。
```

### 7.5 手册插图 Caption Prompt（新增离线生成用）

```text
你是产品手册插图理解模块。
请根据图片和页面周边文字，为手册插图生成可检索 caption。
只输出 JSON，不要输出推理过程。

页面周边文字：
{nearby_text}

输出格式：
{
  "image_caption": "一句完整描述，包含可见产品、部件、按钮、接口、状态灯、箭头编号、安装方向或操作动作",
  "visible_text": ["图片中可见的文字、编号、型号、故障码"],
  "parts": ["可见部件"],
  "actions": ["图片表达的操作动作"],
  "usage_reason": "这张图最适合帮助用户理解什么"
}

要求：
1. 不确定的部件不要强行命名，可写“疑似...”。
2. 如果图片是状态灯、面板、报错码或指示图，必须提取可见文字和状态。
3. 如果图片是安装步骤，必须描述方向、位置和动作。
4. 不要编造页面周边文字和图片中都没有的信息。
```

### 7.6 LLM 裁判模拟 Prompt（新增评测用）

```text
你是比赛 LLM 裁判模拟器。
请根据用户问题、系统答案、检索证据和相关图片说明，按 1-5 分评价回答整体质量。
只输出 JSON，不要输出推理过程。

评分规则：
1 分：回答未回应问题，结构混乱或缺失，图片无关或无帮助。
2 分：回答部分回应问题，但不完整；结构较弱，图文结合较差或仅部分有帮助。
3 分：回答回应了问题，但缺乏深度；结构清晰但可优化；图片有一定帮助，但未充分提升理解。
4 分：回答清晰、较为全面；结构逻辑清晰、组织合理，图片有助于理解文本。
5 分：回答详细、有深度；结构严谨连贯，图片与文本完美互补，显著提升理解效果。

输入：
{
  "question": "...",
  "answer": "...",
  "intent": {},
  "evidence": [],
  "related_images": []
}

输出格式：
{
  "score": 1,
  "reason": "简述评分原因",
  "missing_points": ["缺失项"],
  "hallucination_risk": "none|low|medium|high",
  "image_helpfulness": "none|weak|useful|strong",
  "actionable_fix": "下一步最应该怎么改"
}
```

## 8. 验收指标

### 检索指标

- Top 5 证据命中正确手册或政策条目。
- 状态灯、故障码、型号类问题必须命中包含原始型号/故障码的 chunk。
- 图片问题必须至少返回 1 张相关配图。
- 政策类问题不得混入产品手册作为主证据。

### 答案指标

- 每个问题都有明确结论。
- 多问题逐项回答，不遗漏子问题。
- 安装/维修/用电类问题有安全提醒。
- 所有关键结论均可追溯到证据。
- 相关图示不是只列文件名，而是说明用途。
- 证据不足时追问具体缺失信息。

### 裁判模拟指标

- 样例集平均分目标：>= 4.0。
- 关键样例目标：>= 4.5。
- 幻觉风险 high 的样例数：0。
- 图片有帮助但未解释用途的样例数：0。

## 9. 建议新增/修改文件

| 文件 | 动作 | 目的 |
|---|---|---|
| `prompts/intent.txt` | 替换 | 支持子问题、路由、实体、多轮、视觉置信度 |
| `prompts/rag_answer.txt` | 替换 | 对齐 4-5 分结构和配图说明 |
| `prompts/answer_guard.txt` | 替换并接入 | 生成后自检和修正 |
| `prompts/query_rewrite.txt` | 替换并接入 | 提高口语、图片、上下文问题召回 |
| `prompts/image_caption.txt` | 新增 | 离线生成手册插图视觉 caption |
| `prompts/llm_judge.txt` | 新增 | 模拟 LLM 裁判评分 |
| `src/agent.py` | 修改 | 子问题逐项检索、answer guard、实体继承 |
| `src/text_manual_parser.py` | 修改 | 合并视觉 caption metadata |
| `src/evaluator.py` | 修改 | 输出 judge score 和错误类型 |
| `web/src/components/EvidencePanel.tsx` | 修改 | 展示缩略图和配图用途 |

## 10. 第一轮落地清单

- [x] 替换 intent/rag_answer/answer_guard/query_rewrite prompt。
- [x] 新增 image_caption 和 llm_judge prompt 文件。
- [x] 修改 agent，使 sub_questions 存在时逐项检索。
- [x] 修改 agent，在生成答案后调用 answer_guard。
- [x] 在日志中保存 `sub_questions`、`guard_result`、`related_images`。
- [ ] 做一组 20-50 题 smoke/eval 集，覆盖：安装、故障、状态灯、参数、图片部件、物流、售后、多轮追问、多问题。
- [ ] 根据 judge score 排序修复低分样例。

## 10.1 阶段 B 落地记录（2026-05-30）

已完成：

- 将意图识别 prompt 升级为多模态/多轮结构化 JSON，包含 `knowledge_route`、`entities`、`visual_confidence`、`sub_questions`。
- 将 RAG 回答 prompt 调整为评分导向结构，要求逐项回答、证据约束、来源、配图用途说明和安全提醒。
- 接入 `answer_guard` 自检逻辑；无 VL 模型时使用启发式 guard，VL 模型启用时可走 prompt guard。
- 实现子问题逐项检索：每个子问题独立生成查询、检索手册/政策知识库、选择证据，再合并回答。
- 实现相关配图对象化输出：返回 `image_path`、`filename`、`reason`、`source_chunk_id`，并在答案中写明用途。
- 政策类问题接入 `PolicyRetriever`，降低物流/售后问题被产品手册证据污染的概率。
- 官方 `/chat` 默认 `use_vl_model=false`，避免评测请求未传该字段时因本地 VL 模型冷启动超时。

验证结果：

- 多问题样例“商品能送到乡镇吗？需要额外加运费吗？多久能到？”拆为 3 个子问题，`guard_result.pass=true`，且中文答案不再夹带 `English reference`。
- 配图样例“我想更换健身追踪器的表带，有其他尺寸可选吗？”返回 5 张相关图，答案包含“相关图示”及每张图用途说明。
- 官方 `/chat` 烟测通过：无 token 返回 401；文本请求和 Base64 图片请求均返回 `code=0` 且 `data.answer` 非空。

仍需后续阶段处理：

- `judge_score` 目前仅有 prompt 文件，尚未做批量 LLM 裁判脚本和低分样例排序。
- 手册插图 caption 仍待批量生成和写入知识库 metadata。
- 前端证据面板尚未展示配图缩略图和 reason。

## 11. 结论

当前工程的基础已经比较完整，短板主要不是“缺少大模型”，而是比赛评分导向的输出质量闭环还不够强。最优先的改造是：子问题逐项 RAG、生成后自检、配图用途说明、LLM 裁判模拟、手册插图视觉 caption。完成这些后，系统更容易稳定达到 4 分，并在图文结合充分的题目上接近 5 分。
