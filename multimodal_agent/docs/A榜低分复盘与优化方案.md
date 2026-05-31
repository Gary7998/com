# A榜低分复盘与优化方案

更新时间：2026-05-31

## 1. 背景

本次提交 `submission_final.csv` 后，DF 平台 A 榜得分仅 0.09。该分数说明文件已经被平台成功解析并进入评分环节，问题已经不是“编码错误”或“重复行”，而是答案内容与 A 榜 400 道题的期望答案匹配度很低。

已确认 A 榜题目文件为：

```text
C:\Users\anhui\Downloads\question_public.csv
```

该文件结构：

```csv
id,question
1,"..."
2,"..."
...
```

总计 400 道题。提交答案文件必须严格为：

```csv
id,ret
1,答案
2,答案
...
```

## 2. 当前提交文件状态

当前新生成的文件：

```text
E:\com\multimodal_agent\提交\submission_final.csv
```

格式校验结果：

| 检查项 | 结果 |
|---|---|
| 编码 | UTF-8 无 BOM |
| 表头 | `id,ret` |
| 数据行 | 400 |
| 重复 id | 0 |
| 重复整行 | 0 |
| 重复 ret | 0 |
| 每行列数 | 2 |

因此，继续优化重点应转向答案质量，而不是 CSV 格式。

## 3. 0.09 分的主要原因

### 3.1 A 榜题目不是原来的 8 条验证题

之前用于生成答案的 `data/test_questions_full.csv` 只有 8 条，是工程验证集，不是 A 榜数据。

A 榜真正题目来自 `question_public.csv`，共有 400 道，覆盖：

- 大量通用客服政策题：退换货、发票、退款、投诉、破损、补发、虚假宣传、快递服务、售后范围。
- 中文产品手册题：吹风机、健身单车、发电机、烤箱、空调、冰箱、洗碗机等。
- 英文产品手册题：boat、jetski、camera、motherboard、pressure cooker、electric toothbrush 等。

### 3.2 政策知识库覆盖严重不足

当前 `src/policy_retriever.py` 只有 3 条政策：

1. 乡镇配送、运费和时效。
2. 物流待揽收。
3. 维修后短期复发。

但 A 榜前 60 题大量是客服政策和投诉处理题，例如：

- 7 天无理由退换货和运费。
- 售后维修范围、人为损坏、维修费用。
- 发票类型和开票时效。
- 包装破损、少件、补发。
- 退款到账、信用卡原路返回。
- 投诉、虚假宣传、质量问题、客服不响应。

结果是系统把大量政策题错误映射到 3 条已有政策，导致答案完全跑偏。例如：

| 题目 | 当前错误倾向 |
|---|---|
| 7天无理由退换货 | 回答乡镇配送和运费 |
| 发票类型和时效 | 回答乡镇配送 |
| 包装破损是否影响退换货 | 检索到人体工学椅安装手册 |
| 投诉快递员辱骂 | 回答待揽收 |

这是低分的第一主因。

### 3.3 手册路由能力不足

A 榜题目覆盖 20 多类产品和英文汇总手册。当前系统主要依赖向量检索，缺少稳定的“题目 -> 手册”路由。

典型风险：

- 中文题没有明确产品名时，容易误命中无关手册。
- 英文题集中在 `汇总英文手册.txt`，但检索需要先识别 product domain，例如 boat、jetski、motherboard、pressure cooker。
- 同类操作题大量出现，例如 install、remove、clean、charge、maintain，单靠通用向量检索容易命中相似但错误产品。

### 3.4 阶段 B 的答案质量增强未完整进入当前 `src/agent.py`

当前 `src/agent.py` 中仍有较早版本逻辑：

- 没有稳定的子问题逐项检索。
- `answer_guard` 未真正接入主流程。
- `related_images` 仍偏模板化。
- 没有问题类型与证据类型匹配检查。
- 政策证据优先逻辑过粗，容易把所有政策相关词都映射到少数政策模板。

这会导致复杂题、多问句题、投诉题和英文题整体偏低。

### 3.5 为避免重复行做过度清洗，损失答案结构

为了避免平台报“重复行”，之前生成 `submission_final.csv` 时清理了较多符号和 Markdown 结构。虽然格式更安全，但答案可读性下降：

- 标题层级消失。
- 列表结构变弱。
- “参考来源”字段被压成普通文本。
- 中英文中的部分符号被替换为空格。

这不一定影响编码，但会影响 LLM 裁判对结构性的评分。

## 4. 优化目标

下一版 A 榜提交目标：

| 指标 | 当前问题 | 目标 |
|---|---|---|
| CSV 格式 | 已基本解决 | 继续保持无 BOM、400 行、无重复 |
| 政策题 | 大量跑偏 | 前 60 题政策类问题回答准确、完整 |
| 手册题 | 误检索多 | 先路由到正确手册，再检索 |
| 英文题 | 覆盖不稳 | 英文题用英文回答，命中英文手册对应产品 |
| 多问题 | 易漏答 | 拆分并逐项回答 |
| 答案结构 | 清洗后变弱 | 保留朴素编号结构，避免特殊符号 |
| 评分目标 | 0.09 | 先提升到 1.5-2.5，再冲 3+ |

## 5. 优先级计划

### P0：先修政策题，提升基础分

目标：覆盖 A 榜前 60 道通用客服政策和投诉题。

新增政策知识库类别：

| 类别 | 覆盖问题 |
|---|---|
| `return_7day_policy` | 7天无理由、退货运费、商品完好、配件包装 |
| `invoice_policy` | 是否开发票、电子/纸质发票、开票时间、发票抬头 |
| `refund_policy` | 退款到账时间、原路退回、信用卡/余额/第三方支付 |
| `package_damage_policy` | 包装破损、签收拍照、拒收、退换货影响 |
| `missing_item_policy` | 少件、漏发、补发、补偿、超过承诺时效 |
| `complaint_policy` | 投诉、客服不响应、快递员态度、虚假宣传 |
| `quality_problem_policy` | 到货损坏、一次就坏、功能不符、质量争议 |
| `manual_damage_policy` | 人为损坏能否维修、费用评估、保外维修 |
| `warranty_scope_policy` | 售后维修范围、保修期、非保范围、维修周期 |
| `food_expiry_policy` | 保质期临近、过期商品、食品类退换货 |

实现建议：

1. 扩展 `src/policy_retriever.py`，把政策条目从 3 条扩展到 30-50 条。
2. 每条政策包含：
   - `chunk_id`
   - `category`
   - `title`
   - `keywords`
   - `text`
   - `answer_template`
3. 政策题不要再进入产品手册检索，或只作为补充证据。
4. 对政策题输出固定结构：
   - 结论
   - 处理方式
   - 需要用户提供的信息
   - 注意事项

验收：

- 对 `question_public.csv` 前 60 题逐题抽查。
- 不再出现“发票题回答乡镇配送”“投诉题回答待揽收”等错误。

### P1：建立 A 榜问题路由器

目标：先判定题目属于政策还是哪本手册，再检索。

新增文件建议：

```text
src/question_router.py
```

路由字段：

```json
{
  "route": "policy|manual|english_manual",
  "manual_hint": "吹风机手册|健身单车手册|汇总英文手册|...",
  "policy_category": "invoice_policy|refund_policy|...",
  "language": "zh|en",
  "question_type": "install|clean|charge|maintenance|troubleshooting|spec|complaint|policy"
}
```

路由规则：

- 命中退换、发票、退款、投诉、客服、快递、包装、少件、人为损坏等关键词时，走政策。
- 命中具体产品词时，限定对应手册。
- 英文题先按 product 词限定英文手册：
  - boat
  - jetski
  - camera
  - motherboard
  - pressure cooker
  - electric toothbrush
- 中文题按产品名限定：
  - 吹风机、健身单车、发电机、烤箱、空调、冰箱、洗碗机等。

验收：

- 输出日志中每题都有 `route/manual_hint/policy_category`。
- 抽查 100 道题，路由准确率目标大于 90%。

### P2：修复检索准入与证据门控

当前问题：向量检索可能召回语义相似但产品错误的手册。

改造：

1. `ChromaRetriever.search()` 支持 metadata filter：
   - `manual_id == manual_hint`
   - `language == en/zh`
2. 先按路由过滤候选，再做向量和关键词排序。
3. 对英文题强制保留英文原文关键词：
   - install
   - remove
   - charge
   - clean
   - warning
   - connector
4. 对中文手册题强制保留产品名和操作词：
   - 如何清洁烤箱外部
   - 发电机燃油排空
   - 健身单车控制台

验收：

- 对 400 题生成 `route_eval.csv`：
  - id
  - question
  - route
  - manual_hint
  - top1_manual
  - top1_score
  - pass_route

### P3：恢复并加强答案结构

当前提交为了避免特殊字符，结构被清洗过度。

下一版答案应保留安全但清晰的纯文本结构：

```text
结论：...
处理步骤：
1. ...
2. ...
需要提供的信息：
1. ...
注意事项：...
参考来源：...
```

允许使用：

- 中文标点
- 数字编号
- 普通冒号
- 普通逗号句号

避免使用：

- Markdown 标题符号 `#`
- 表格符号 `|`
- 代码符号 ```
- 方括号、尖括号、花括号
- 特殊箭头、项目符号

验收：

- CSV 无 BOM。
- 400 行。
- 无重复 id。
- 无重复整行。
- 无异常控制字符。
- 答案仍保留编号结构。

### P4：接入批量自检与低分归因

新增脚本：

```text
run_public_eval.py
```

输出：

```text
data/processed/public_eval_report.csv
```

字段：

- id
- question
- route
- manual_hint
- answer_len
- has_conclusion
- has_steps
- has_source
- low_confidence
- duplicate_answer
- suspected_wrong_route

规则：

- 政策题答案不得出现无关产品手册名。
- 发票题必须出现“发票”。
- 退款题必须出现“退款”或“原路退回”。
- 包装破损题必须出现“拍照”“拒收”或“联系客服”。
- 英文题答案优先英文。
- 产品手册题必须出现对应产品或操作步骤。

验收：

- 提交前 `suspected_wrong_route=0` 或低于 5%。
- `duplicate_answer=0`。
- `has_conclusion=100%`。

## 6. 推荐实施顺序

| 顺序 | 任务 | 预期收益 |
|---:|---|---|
| 1 | 扩展政策知识库到 30-50 条 | 直接修复前 60 题，提升最快 |
| 2 | 实现 `question_router.py` | 防止政策题和手册题互相污染 |
| 3 | 检索器支持 manual filter | 大幅降低手册题误召回 |
| 4 | 恢复安全的结构化答案模板 | 提升 LLM 裁判结构分 |
| 5 | 生成 public eval 报告 | 提交前批量发现跑偏题 |
| 6 | 再生成 A 榜 400 行 submission | 用数据闭环替代盲交 |

## 7. 下一版提交文件生成流程

```powershell
cd E:\com\multimodal_agent

# 1. 确认 A 榜题目
copy C:\Users\anhui\Downloads\question_public.csv data\question_public.csv

# 2. 批量生成答案
.\.venv39\Scripts\python.exe run_batch.py --input data\question_public.csv --output data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public

# 3. 执行质量自检
.\.venv39\Scripts\python.exe run_public_eval.py --input data\processed\submission_public_raw.csv --questions data\question_public.csv --output data\processed\public_eval_report.csv

# 4. 转换为平台格式
.\.venv39\Scripts\python.exe scripts\make_submission.py --input data\processed\submission_public_raw.csv --output 提交\submission_final.csv
```

最终提交：

```text
E:\com\multimodal_agent\提交\submission_final.csv
```

## 8. 当前最需要避免的错误

1. 不要再用 8 条验证题生成 A 榜提交。
2. 不要把政策题强行映射到 3 条旧政策。
3. 不要让政策题进入产品手册检索后直接采用无关手册证据。
4. 不要为了去重把答案变成模板句或过度清洗到没有结构。
5. 不要提交 ZIP 到答案评分入口。
6. 不要用 Excel 打开后保存 CSV。

## 9. 结论

0.09 分说明当前系统已解决了“可提交”问题，但没有解决“A 榜 400 题答案质量”问题。最优先的提升路径不是继续调大模型，而是做三件事：

1. 补全客服政策知识库。
2. 增加 A 榜问题路由器。
3. 对检索结果做手册和政策门控。

完成 P0-P2 后，预期分数会明显高于当前 0.09；完成 P3-P4 后，再进入多模态 caption、reranker 和 LLM 裁判模拟等进一步优化。
