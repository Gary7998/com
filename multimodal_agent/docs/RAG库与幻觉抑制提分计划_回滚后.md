# RAG 库与幻觉抑制提分计划（回滚后）

更新时间：2026-05-31

## 1. 当前基线

本计划基于已回滚强 evidence gate / parent-child 生成 / 低置信硬回退后的状态。

当前可复现基线：

- 知识库：21 manuals，7385 chunks。
- 生成链路：400 题可完整跑通。
- 格式检查：`hard_error=0`，`suspected_wrong_answer=0`。
- 归因表：`ok=363`，`low_keyword_coverage=36`，`caption_top1=1`。
- 已知重点样例：
  - 250 boat jet wash：当前可答，top1 product=boat。
  - 309 eReader photo viewer：当前可答，top1 product=ereader。
  - 328 jetski remove/install seat：当前低覆盖，疑似没有真正 seat evidence。
  - 363 lawn mower engine oil：当前可答，top1 product=lawn_mower。
  - 372 microwave charcoal filter：当前可答，top1 product=microwave。
  - 390 pressure cooker anti-block shield：当前可答，top1 product=pressure_cooker。
  - 429 television captions/on-screen text：当前低覆盖但 top1 product=television。

## 2. 这次回滚得到的教训

### 2.1 不要先上强 gate

强 evidence gate 会把“证据不完美但答案可得分”的题压成低置信模板，导致平台精度从约 0.20 降到 0.15。比赛环境下，保守模板不是无损回退，它可能比基于近似证据回答更差。

后续原则：

- gate 只能先做日志字段和软提示，不直接阻断答案。
- 只有在离线样例证明“硬回退收益大于误伤”后，才允许对极少数高风险模式启用。
- 对 manual_zh 不使用 keyword coverage 作为硬门槛。
- 对 manual_en 也不直接因 keyword coverage 低而拒答，先改检索和答案聚焦。

### 2.2 parent-child 不能直接替换生成 evidence

将 parent section 回填为生成文本后，容易引入长上下文噪声，让答案重复、跑题或包含非核心段落。

后续原则：

- small chunk 仍作为默认生成 evidence。
- parent section 只作为 rerank / 邻近补充 / debug 字段。
- 如果使用 parent，只抽取其中命中 query phrase 的 1-3 句，不整段替换。

### 2.3 caption 不能硬过滤，只能降权和条件提升

caption 抢 top1 的问题只有 1 个，硬过滤 caption 对整体收益有限，还可能损失 image/photo/figure 题。

后续原则：

- 普通文本题：caption 降权，不完全删除。
- image/figure/diagram/picture/photo 类问题：caption 允许加权。
- caption 只有在同 product_id 且与文本 chunk 同页/同 section 时才可进入 top evidence。

### 2.4 低覆盖不等于错答

`low_keyword_coverage` 是启发式指标，不是平台真实标签。通过在答案里复述问题关键词可以降低该指标，但不一定提升真实精度。

后续原则：

- coverage 只用于定位候选样例，不作为唯一优化目标。
- 同时看 top1 product、top1 section、答案是否含目标动作、是否明显跑题。
- 每个优化必须抽查重点样例答案文本。

## 3. 总体策略

目标仍然是优化 RAG 知识库和幻觉抑制，但采取“软约束优先、硬规则后置、小步 A/B”的策略。

优先级：

1. 修召回和排序，而不是先修生成。
2. 修英文汇总手册的产品边界和章节边界，而不是强行拒答。
3. 幻觉抑制先用答案压缩、事实句抽取、禁止外延扩写，不用低置信模板大面积替换。
4. 每次只改一个变量，保存对比产物。

## 4. 评估闭环先行

### 4.1 保留当前基线产物

每轮优化前复制一份基线文件，避免无法回滚：

```powershell
Copy-Item data\processed\submission_public_raw.csv data\processed\submission_public_raw.baseline.csv
Copy-Item 提交\submission_final.csv 提交\submission_final.baseline.csv
Copy-Item data\processed\public_error_analysis.csv data\processed\public_error_analysis.baseline.csv
```

### 4.2 新增对比脚本或扩展归因表

建议字段：

- `id`
- `question`
- `route`
- `product_hint`
- `top1_chunk`
- `top1_product`
- `top1_type`
- `top1_score`
- `top2_chunk`
- `top2_product`
- `same_product_top2`
- `answer_len`
- `keyword_coverage`
- `has_required_action`
- `caption_top1`
- `product_mismatch`
- `changed_answer`
- `old_answer_len`
- `new_answer_len`
- `notes`

注意：这些字段只用于观察，不直接驱动硬回退。

### 4.3 每次优化必须输出四类对比

- `low_keyword_coverage` 数量。
- `caption_top1` 数量。
- `product_mismatch` 数量。
- 重点样例答案质量。

附加观察：

- 英文答案 P90 长度是否超过 850。
- 是否新增大量重复答案。
- 是否新增低置信模板或“没有明确证据”类答案。

## 5. 第一阶段：只做 RAG 软重排，不改答案模板

目标：尽量提升 top1/top2 evidence 准确率，不改变生成行为，降低误伤风险。

### 5.1 英文产品识别修补

当前 Chroma metadata 已有 `product_id`，应继续用它做软 rerank。

保留策略：

- `product_hint == product_id`：加分。
- `product_hint != product_id`：轻微扣分。
- 无 `product_id`：不重罚。

避免：

- 不因 product mismatch 直接拒答。
- 不把 top_k 限死到单 product，因为部分 OCR section 可能 product_id 继承不准。

建议检查点：

```powershell
.venv39\Scripts\python.exe run_batch.py --input question_public.csv --output data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public
.venv39\Scripts\python.exe scripts\analyze_public_results.py --questions question_public.csv --answers data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public --output data\processed\public_error_analysis.csv
```

通过标准：

- `product_mismatch` 不上升。
- `caption_top1` 不上升。
- 250、309、363、372、390 top1 product 保持正确。
- 328 如果仍找不到 seat evidence，可以先不修，不要误伤 jetski 其它题。

### 5.2 caption 软规则

普通文本题：

- caption 分数降低 0.15-0.25。
- 如果 caption 与同页 text chunk 同时命中，优先选 text chunk。
- 不从候选集中删除 caption。

图像类问题：

- query 包含 `image/figure/diagram/picture/photo` 时，caption 可加分。
- 但 caption 必须满足同 product_id 或同 manual_id。

通过标准：

- `caption_top1` 从 1 降到 0 或保持 1。
- 309 photo viewer 不被误伤，因为 `photo viewer` 不是视觉提问，而是产品功能提问。

### 5.3 section title / phrase bonus 精修

重点 phrase：

- `jet wash`
- `photo viewer`
- `remove/install seat`
- `engine oil`
- `charcoal filter`
- `anti-block shield`
- `captions`
- `on-screen text`

策略：

- phrase 出现在 title_path：加较高 bonus。
- phrase 出现在正文：加中等 bonus。
- phrase 只出现在 image name：加低 bonus。

注意：

- `caption` 和 `captions` 需要区分电视字幕功能，不要和 image caption 混淆。
- `photo viewer` 是 eReader 功能，不应触发 image-caption 路径。

## 6. 第二阶段：英文汇总手册结构改良

目标：改知识库质量，而不是靠生成补救。

### 6.1 产品边界映射表

建立轻量 product boundary debug 文件，例如：

`data/processed/manual_en_product_sections.csv`

字段：

- `section_index`
- `chunk_id`
- `title_path`
- `inferred_product_id`
- `top_keywords`
- `linked_images`

用途：

- 人工查看英文汇总手册中产品切换是否合理。
- 找到 jetski seat 这类疑似缺失/错分内容。

### 6.2 不立刻物理拆 collection

先不拆成多个 Chroma collection。理由：

- 当前 route + manual_hint 已稳定。
- 物理拆 collection 会增加查询合并复杂度。
- 上次结构改动过大，真实分下降。

先做逻辑字段：

- `product_id`
- `manual_id`
- `section_title`

但只作为 debug 和 soft rerank，不改变生成 evidence 形态。

### 6.3 chunk 粒度小步试验

当前英文 chunks 约 7385。可试两个 ablation：

- A：保持当前 chunk。
- B：仅英文手册 chunk_max_chars 从当前值降 10%-15%。

不要同时改：

- caption 规则。
- answer 模板。
- rerank 权重。

通过标准：

- B 的 `ok` 至少不低于 A。
- 已知样例不退化。
- 英文答案 P90 不上升。

## 7. 第三阶段：幻觉抑制改为“答案聚焦”，不做硬拒答

### 7.1 事实句抽取只用于压缩，不用于低置信替换

从 evidence 中抽取 answer_facts 的思路可以保留，但使用方式要改：

- answer_facts 只作为 `_manual_answer_lines` 的输入。
- 如果 facts 少，不返回“没有明确证据”，而是回退到原 evidence excerpt。
- 不把 `facts_count == 0` 作为拒答条件。

推荐逻辑：

```text
if focused_facts:
    answer with focused_facts
else:
    answer with original focused excerpt
```

### 7.2 self-check 只做答案清洗

self-check 不直接改成低置信模板，只做以下轻量处理：

- 删除 evidence 中没有的金额。
- 删除 evidence 中没有的具体时效。
- 删除中文来源名在英文答案中的出现。
- 删除重复句。

禁止：

- 因 action mismatch 直接整体拒答。
- 因 product mismatch 直接整体拒答。

### 7.3 低置信模板只用于极窄场景

允许低置信模板的场景：

- 完全无 evidence。
- top1 是明显错误产品，且 top2/top3 也无法匹配 product_hint。
- policy 问题无 policy evidence。

不允许低置信模板的场景：

- 仅 keyword coverage 低。
- 仅 top2 跨产品。
- 仅缺少某个动作词。
- 中文 manual 题。

## 8. 重点样例处理方案

### 250 boat jet wash

当前可答，不要大改。

优化目标：

- 保持 top1=`jet wash` 相关 chunk。
- 答案保留：
  - water supply starts after switch pushed。
  - water flow has 3 levels。
  - move jet wash handle lever to discharge water。

风险：

- parent section 回填会混入 anchor light/hose fitting 等噪声，应避免。

### 309 eReader photo viewer

当前可答，但 photo 容易误判为图像题。

规则：

- `photo viewer` phrase 优先识别为 eReader 功能。
- 不触发 caption-only rerank。
- 答案应包含：
  - go to Photo。
  - press M button。
  - supports JPEG/BMP。
  - left/right navigation keys。

### 328 jetski remove/install seat

当前疑似证据不足或检索不到 seat。

处理顺序：

1. 在原始英文手册文本中搜索 `seat`、`saddle`、`seat lock`、`remove the seat`、`install the seat`。
2. 如果原文没有，接受该题难以通过 RAG 修复，不做强行 hallucination。
3. 如果原文有但 chunk 丢失，修英文手册解析。
4. 如果 chunk 存在但召回不到，加 phrase bonus。

禁止：

- 用 rules of road 或 boarding passenger 段落硬答 seat install/remove。

### 363 lawn mower engine oil

当前可答。

优化目标：

- 区分 `Changing the Engine Oil` 和 `Changing the Engine-Oil Filter`。
- 若问题问 engine oil，不要只答 oil filter。

可做：

- phrase bonus 中 `engine oil` 命中标题 `Changing the Engine Oil` 优先于 `Engine-Oil Filter`。

### 372 microwave charcoal filter

当前可答。

保留：

- unplug oven / turn off power。
- remove screws / grille。
- slide new charcoal filter into place。
- cannot be cleaned。
- replacement interval 6-12 months 如果 evidence 存在。

### 390 pressure cooker anti-block shield

当前可答。

保留：

- shield prevents food particles from coming through steam release pipe。
- install over prongs and press down until snaps。
- do not operate without shield。

### 429 television captions/on-screen text

当前低覆盖但可答。

优化方向：

- `captions` / `closed captions` / `on-screen text` 做同义词映射。
- 不要将 `caption` 误判为 image caption。
- 答案应包含启用和自定义设置，如 evidence 支持：
  - Caption Control。
  - Analog Caption / Digital Caption。
  - Caption Style。
  - text size/color/background 等。

## 9. 实验流程

每次只做一个改动，按以下命令完整跑：

```powershell
.venv39\Scripts\python.exe -m py_compile src\build_kb.py src\text_manual_parser.py src\retriever.py src\agent.py src\evaluator.py scripts\analyze_public_results.py run_build_kb.py run_batch.py
.venv39\Scripts\python.exe run_build_kb.py --source_type txt --source_dir 知识库资料 --image_dir 知识库资料\插图 --output_dir data\processed
.venv39\Scripts\python.exe run_batch.py --input question_public.csv --output data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public
.venv39\Scripts\python.exe scripts\make_public_submission.py --questions question_public.csv --input data\processed\submission_public_raw.csv --output 提交\submission_final.csv
.venv39\Scripts\python.exe scripts\check_public_submission.py --questions question_public.csv --submission 提交\submission_final.csv --output data\processed\public_submission_check.csv
.venv39\Scripts\python.exe scripts\analyze_public_results.py --questions question_public.csv --answers data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public --output data\processed\public_error_analysis.csv
```

每轮保存：

```powershell
Copy-Item data\processed\submission_public_raw.csv data\processed\ablation\<name>_raw.csv
Copy-Item 提交\submission_final.csv data\processed\ablation\<name>_final.csv
Copy-Item data\processed\public_error_analysis.csv data\processed\ablation\<name>_analysis.csv
```

## 10. 回滚条件

任一条件触发即回滚该轮：

- 平台分数下降。
- `hard_error > 0`。
- `suspected_wrong_answer > 0`。
- `caption_top1` 明显上升。
- `product_mismatch` 明显上升。
- 英文答案 P90 > 850。
- 重点样例中 250、309、363、372、390 任意一个明显退化。
- 低置信/无证据模板数量明显增加。

## 11. 推荐下一步最小改动

优先做一个最小、安全的 rerank patch：

1. 不改 `agent.py` 生成逻辑。
2. 不加 hard evidence gate。
3. 只在 `retriever.py` 增加少量 phrase bonus：
   - `Changing the Engine Oil` 优先于 `Engine-Oil Filter`。
   - `closed captions` / `caption style` / `on-screen text` 同义词加权。
   - `photo viewer` 绑定 ereader 功能，不触发 image caption。
4. 跑完整 400 题。
5. 如果平台分不升，立即回滚。

这一轮的目标不是一次冲到高分，而是先证明“软重排不降分”。只有这个成立，再继续做英文手册边界和答案聚焦。
