# A榜逐步优化执行计划

更新时间：2026-05-31

本文不是复盘文档，而是后续可以逐条喂给 Codex 执行的明确步骤。建议严格按顺序执行，不要跳步。

## 总目标

基于 A 榜题目文件：

```text
C:\Users\anhui\Downloads\question_public.csv
```

生成一个符合平台格式、覆盖 400 道题、答案不跑偏、结构清晰的：

```text
E:\com\multimodal_agent\提交\submission_final.csv
```

当前最低目标：从 0.09 提升到 1.5-2.5。

后续目标：稳定冲 3 分以上。

## 执行总顺序

1. 备份当前状态。
2. 固定 A 榜输入文件和提交文件生成脚本。
3. 增加 A 榜问题分析脚本。
4. 扩展客服政策知识库。
5. 增加问题路由器。
6. 改造 Agent，使政策题优先走政策库。
7. 改造手册题检索，按产品/语言过滤。
8. 恢复安全的结构化答案模板。
9. 增加提交前质量检查脚本。
10. 生成新版 400 行提交文件并本地验收。
11. 小批量人工抽查。
12. 提交 A 榜。

## Step 1：备份当前状态

你可以这样对我说：

```text
执行 A榜优化 Step 1：备份当前状态
```

目标：

- 保存当前低分版本，避免后续改坏无法对比。

输入：

- `提交/submission_final.csv`
- `data/processed/submission_public_raw.csv`
- 当前源码

要做的事：

1. 创建目录：

```text
data/processed/public_ablation/baseline_0_09/
```

2. 复制当前文件：

```text
提交/submission_final.csv
data/processed/submission_public_raw.csv
data/question_public.csv
```

3. 记录当前提交结果：

```text
score = 0.09
error = none
platform = A榜
```

验收标准：

- baseline 目录存在。
- 当前低分提交文件可回溯。

不要做：

- 不要改生成逻辑。
- 不要重跑答案。

## Step 2：固定 A 榜输入与提交生成脚本

你可以这样对我说：

```text
执行 A榜优化 Step 2：固定 A榜输入与提交生成脚本
```

目标：

- 不再手写或临时脚本生成 CSV。
- 以后统一用脚本从 raw answer 转成平台格式。

新增文件：

```text
scripts/make_public_submission.py
```

输入：

```text
data/processed/submission_public_raw.csv
```

输出：

```text
提交/submission_final.csv
```

脚本要求：

1. 输出 UTF-8 无 BOM。
2. 表头严格为：

```csv
id,ret
```

3. 保留 400 行。
4. 按 `question_public.csv` 的 id 顺序输出。
5. 清理危险字符，但不要过度清洗。
6. 检查：
   - 重复 id 为 0。
   - 重复整行为 0。
   - 空答案为 0。
   - 每行列数为 2。

允许保留的安全结构：

```text
结论：
处理步骤：
1.
2.
注意事项：
参考来源：
```

禁止字符：

```text
` * # | < > { } [ ]
```

验收标准：

- 运行以下命令能生成提交文件：

```powershell
.\.venv39\Scripts\python.exe scripts\make_public_submission.py --questions data\question_public.csv --input data\processed\submission_public_raw.csv --output 提交\submission_final.csv
```

## Step 3：增加 A 榜问题分析脚本

你可以这样对我说：

```text
执行 A榜优化 Step 3：增加 A榜问题分析脚本
```

目标：

- 先把 400 道题分清楚：政策题、中文手册题、英文手册题、投诉题。

新增文件：

```text
scripts/analyze_public_questions.py
```

输入：

```text
data/question_public.csv
```

输出：

```text
data/processed/public_question_analysis.csv
```

输出字段：

```csv
id,question,language,route,policy_category,manual_hint,question_type,keywords
```

路由类别：

```text
policy
manual_zh
manual_en
unknown
```

政策类别至少包括：

```text
return_7day
invoice
refund
package_damage
missing_item
complaint
quality_problem
after_sales_scope
manual_damage_repair
logistics
warranty
expiry
```

中文手册 hint 至少包括：

```text
吹风机手册
健身单车手册
发电机手册
烤箱手册
空调手册
冰箱手册
洗碗机手册
电钻手册
健身追踪器手册
人体工学椅手册
功能键盘手册
```

英文手册 hint：

```text
汇总英文手册
```

英文产品关键词：

```text
boat
jetski
camera
motherboard
pressure cooker
electric toothbrush
```

验收标准：

- `public_question_analysis.csv` 有 400 行。
- 前 60 题大部分应为 `policy`。
- 英文题应为 `manual_en`。
- 抽查 50 道，路由明显错误少于 5 道。

## Step 4：扩展客服政策知识库

你可以这样对我说：

```text
执行 A榜优化 Step 4：扩展客服政策知识库
```

目标：

- 修复 A 榜前 60 道通用客服政策题。
- 防止发票题回答物流、退货题回答乡镇配送。

修改文件：

```text
src/policy_retriever.py
```

新增政策条目数量：

```text
至少 30 条，最好 40-50 条
```

必须覆盖的政策：

1. 7天无理由退货。
2. 退货运费承担。
3. 换货流程。
4. 退款到账时间。
5. 信用卡原路退回。
6. 发票类型。
7. 发票开具时间。
8. 包装破损处理。
9. 签收后发现破损。
10. 少件漏发。
11. 补发超时。
12. 商品与图片不一致。
13. 虚假宣传投诉。
14. 质量问题一次就坏。
15. 客服不回复。
16. 快递员态度差。
17. 售后维修范围。
18. 人为损坏维修。
19. 保外维修费用。
20. 维修超时。
21. 维修后同故障复发。
22. 保质期临近。
23. 过期商品。
24. 缺少配件。
25. 商品功能与描述不符。
26. 退货需要保留包装。
27. 拒收场景。
28. 赔偿与补偿说明。
29. 投诉升级处理。
30. 订单发货延迟。

每条政策结构：

```python
PolicyEntry(
    chunk_id="policy_xxx",
    category="xxx",
    title="xxx",
    keywords=(...),
    text="可直接用于回答的政策文本"
)
```

要求：

- 每条 `text` 要能直接回答问题。
- 不要写泛泛的“请等待客服处理”。
- 能给步骤就给步骤。
- 能说明需要用户提供什么信息就说明。

验收标准：

- 单测前 30 道政策题，不再出现明显跑偏。
- `policy_retriever.search()` 对发票题返回 invoice 政策。
- 对退款题返回 refund 政策。
- 对包装破损题返回 package_damage 政策。

## Step 5：增加问题路由器

你可以这样对我说：

```text
执行 A榜优化 Step 5：增加问题路由器
```

目标：

- 在检索前明确题目属于政策、中文手册还是英文手册。

新增文件：

```text
src/question_router.py
```

核心函数：

```python
def route_question(question: str) -> dict:
    return {
        "route": "policy|manual_zh|manual_en|unknown",
        "policy_category": "",
        "manual_hint": "",
        "language": "zh|en",
        "question_type": "",
        "keywords": []
    }
```

集成位置：

```text
src/agent.py
```

要求：

- `IntentAnalyzer._fallback_intent()` 中调用 router。
- intent 中保留 router 输出。
- 日志中写入 route 信息。

验收标准：

- 批量跑 400 题，日志里每题都有 route。
- 政策题不再进入默认手册优先链路。

## Step 6：政策题强制走政策库

你可以这样对我说：

```text
执行 A榜优化 Step 6：政策题强制走政策库
```

目标：

- route 为 `policy` 时，只用政策库主证据。

修改文件：

```text
src/agent.py
src/policy_retriever.py
```

逻辑要求：

1. 如果 `route == policy`：
   - 先调用 `PolicyRetriever.search()`。
   - 如果命中政策，直接用政策证据回答。
   - 不使用产品手册作为主证据。
2. 如果政策没命中：
   - 返回“需要补充订单号/商品信息/售后单号”等追问信息。
   - 不要编造。

验收样例：

| id | 问题 | 期望类别 |
|---|---|---|
| 1 | 7天无理由退换货 | return_7day |
| 2 | 售后维修范围、人为损坏 | after_sales_scope |
| 3 | 发票类型、多久收到 | invoice |
| 4 | 包装破损 | package_damage |
| 6 | 退款多久到账 | refund |
| 7 | 商品和图片不一样 | quality_problem |
| 10 | 维修半个月没修好 | after_sales_delay |

验收标准：

- 上表问题答案都与问题直接相关。
- 不出现无关手册内容。

## Step 7：手册题按 manual_hint 检索

你可以这样对我说：

```text
执行 A榜优化 Step 7：手册题按 manual_hint 检索
```

目标：

- 防止“烤箱题检索到人体工学椅”“英文 boat 题检索到 camera”。

修改文件：

```text
src/retriever.py
src/agent.py
```

新增能力：

```python
search(query, top_k=None, manual_hint=None)
search_many(queries, top_k=None, manual_hint=None)
```

过滤方式：

- 候选结果 metadata 中的 `manual_id` 必须等于 `manual_hint`。
- 如果 `manual_hint == 汇总英文手册`，则只检索英文汇总手册。

验收标准：

- 健身单车题 top evidence 来自 `健身单车手册`。
- 烤箱题 top evidence 来自 `烤箱手册`。
- 英文 boat/jetski/camera 题 top evidence 来自 `汇总英文手册`，且文本包含对应产品词。

## Step 8：恢复安全结构化答案模板

你可以这样对我说：

```text
执行 A榜优化 Step 8：恢复安全结构化答案模板
```

目标：

- 让答案更像 3-4 分结构，而不是一整段压缩文本。

修改文件：

```text
src/agent.py
prompts/rag_answer.txt
scripts/make_public_submission.py
```

答案模板：

```text
结论：...
处理步骤：
1. ...
2. ...
注意事项：...
参考来源：...
```

平台安全字符原则：

- 保留中文冒号、句号、逗号、分号。
- 保留数字编号。
- 不使用 Markdown 标题、表格、代码块。
- 不使用方括号、花括号、尖括号、反引号。

验收标准：

- `submission_final.csv` 能被平台解析。
- 答案中仍能看出结论和步骤。
- 不再是完全无结构长句。

## Step 9：提交前质量检查脚本

你可以这样对我说：

```text
执行 A榜优化 Step 9：增加提交前质量检查脚本
```

新增文件：

```text
scripts/check_public_submission.py
```

输入：

```text
data/question_public.csv
提交/submission_final.csv
```

输出：

```text
data/processed/public_submission_check.csv
```

检查项：

1. 是否 400 行。
2. 是否无 BOM。
3. 是否无重复 id。
4. 是否无重复 ret。
5. 是否无空答案。
6. 政策题答案是否包含政策关键词。
7. 发票题答案是否包含“发票”。
8. 退款题答案是否包含“退款”。
9. 退换货题答案是否包含“退”或“换”。
10. 英文题答案是否为英文。
11. 手册题答案是否包含步骤或操作说明。
12. 是否出现疑似错误手册。

验收标准：

- `hard_error = 0`
- `suspected_wrong_answer` 低于 5%

## Step 10：重新生成 A 榜 400 行提交

你可以这样对我说：

```text
执行 A榜优化 Step 10：重新生成 A榜 400 行提交文件
```

执行流程：

```powershell
copy C:\Users\anhui\Downloads\question_public.csv data\question_public.csv

.\.venv39\Scripts\python.exe run_batch.py --input data\question_public.csv --output data\processed\submission_public_raw.csv --log_dir data\processed\eval_logs_public

.\.venv39\Scripts\python.exe scripts\make_public_submission.py --questions data\question_public.csv --input data\processed\submission_public_raw.csv --output 提交\submission_final.csv

.\.venv39\Scripts\python.exe scripts\check_public_submission.py --questions data\question_public.csv --submission 提交\submission_final.csv --output data\processed\public_submission_check.csv
```

验收标准：

- `submission_final.csv` 400 行。
- `public_submission_check.csv` 无 hard error。
- 抽查前 20 题，政策类答案不跑偏。

## Step 11：人工抽查清单

你可以这样对我说：

```text
执行 A榜优化 Step 11：抽查关键题答案
```

必须抽查的 id：

```text
1,2,3,4,6,7,8,9,10,11,12,13,58,64,65,113,114,171,221,277,280,327,374,387,434
```

检查标准：

- 问什么答什么。
- 不答无关政策。
- 不答无关产品手册。
- 多问题逐项覆盖。
- 英文题用英文。
- 有操作步骤的问题必须有步骤。

验收标准：

- 25 道抽查题中，明显跑偏不超过 3 道。

## Step 12：提交

你可以这样对我说：

```text
执行 A榜优化 Step 12：最终提交前检查
```

最终只提交：

```text
E:\com\multimodal_agent\提交\submission_final.csv
```

不要提交：

```text
提交.zip
source_code.zip
submission_example.csv
旧的 8 行 submission.csv
```

提交后记录：

```text
提交时间：
文件名：
平台得分：
错误信息：
```

如果仍低分，下一轮只根据 `public_submission_check.csv` 和平台得分继续修，不再盲目改格式。

## 最推荐你接下来发给我的第一句话

```text
执行 A榜优化 Step 1：备份当前状态
```

然后按 Step 2、Step 3 继续。

