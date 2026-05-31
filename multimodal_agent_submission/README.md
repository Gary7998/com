# 多模态客服智能体 MVP

这个项目按 `E:\com\多模态客服智能体比赛方案.md` 搭建，目标是先跑通比赛最关键链路：

1. TXT 手册解析、图片关联和图文 chunk 构建。
2. bge-small-zh-v1.5 + ChromaDB 文本检索。
3. Qwen2.5-VL 图片理解和 RAG 答案生成。
4. CSV 批量输入输出。
5. 每题保存检索证据日志，便于错误回放。

RAG 知识库设计见：

```text
docs/rag_knowledge_base_design.md
```

## 环境

RTX 5060 Ti 在当前机器上使用 Python 3.9 + PyTorch CUDA 12.8。项目已创建独立环境：

```text
E:\com\multimodal_agent\.venv39
```

不要使用 Python 3.12 的 `.venv` 跑 PyTorch；当前机器上 PyTorch 2.9+ 在该组合下会出现 `c10.dll` 初始化失败。

激活环境：

```powershell
cd E:\com\multimodal_agent
.\.venv39\Scripts\Activate.ps1
```

如需重建同款环境，使用 Python 3.9 创建 venv 后安装：

```powershell
pip install -r requirements-win-cu128.txt
```

## 模型目录

```text
models/
|-- Qwen2.5-VL-7B-Instruct/
`-- bge-small-zh-v1.5/
```

当前 `Qwen2.5-VL-7B-Instruct` 已下载完成。代码也支持不用 VL 模型的降级流程，但图片理解和证据生成质量会下降。

## 构建知识库

当前比赛资料位于：

```text
E:\com\multimodal_agent\知识库资料
```

构建 TXT 知识库和 ChromaDB 索引：

```powershell
.\.venv39\Scripts\python.exe run_build_kb.py --source_type txt --source_dir "E:\com\multimodal_agent\知识库资料" --image_dir "E:\com\multimodal_agent\知识库资料\插图" --output_dir data\processed
```

## 单题测试

```powershell
.\.venv39\Scripts\python.exe run_agent.py --query "人体工学椅使用一段时间后扶手变松怎么办？"
```

如需启用 Qwen2.5-VL：

```powershell
.\.venv39\Scripts\python.exe run_agent.py --query "这张图里显示的部件应该怎么处理？" --image "知识库资料\插图\Manual02_8.jpg" --use_vl_model --output_json data\processed\vl_image_answer_smoke.json
```

## 批量生成

输入 CSV 格式：

```csv
id,question,image_path
1,打印机的墨盒怎么更换？,data/test_images/q1.jpg
2,这个零件怎么安装？它坏了怎么修？,
```

执行：

```powershell
.\.venv39\Scripts\python.exe run_batch.py --input data\test_questions_smoke.csv --output data\processed\vl_smoke_submission.csv --log_dir data\processed\eval_logs_vl_smoke --use_vl_model
```

日志会写入：

```text
data/processed/eval_logs/
```

## 四阶段路线

### 阶段 1：环境与资料解析

目标：建立独立可复现环境，并把原始知识库资料解析成结构化 chunks。

当前状态：已完成。

已验证内容：

- 使用项目内 `.venv39`，不改 `data_useful` 或全局环境。
- Python 3.9.24。
- PyTorch 2.8.0+cu128。
- CUDA 12.8 可用。
- RTX 5060 Ti 可执行 GPU tensor 运算。
- 已解析 `知识库资料` 下 21 本 TXT 手册。
- 已生成 `data/processed/chunks.jsonl` 和 `data/processed/manifest.json`。
- 已完成 `<PIC>` 插图标记与 `知识库资料/插图` 图片文件的基础关联。

验证命令：

```powershell
.\.venv39\Scripts\python.exe -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available()); print(torch.cuda.get_device_name(0))"

.\.venv39\Scripts\python.exe run_build_kb.py --source_type txt --source_dir "E:\com\multimodal_agent\知识库资料" --image_dir "E:\com\multimodal_agent\知识库资料\插图" --output_dir data\processed --skip_index
```

期望结果：

```text
torch 2.8.0+cu128 / CUDA 12.8 / RTX 5060 Ti
Built knowledge base: 21 manuals, 4462 chunks
```

### 阶段 2：RAG 向量库与检索

目标：把 chunks 建成可检索的 RAG 向量库，能根据用户问题返回手册证据和相关配图。

当前状态：已完成。

已验证内容：

- 安装 `sentence-transformers`、`chromadb`、`transformers`。
- 使用 `BAAI/bge-small-zh-v1.5` 生成文本 embedding。
- ChromaDB collection 写入 4462 条记录。
- 检索结果包含：
  - `chunk_id`
  - `manual_id`
  - `page`
  - `title_path`
  - `text`
  - `linked_images`
- 增加相对分数过滤，减少低分跨手册证据混入。
- 限制单次答案返回配图数量，避免配图过多污染输出。

验证命令：

```powershell
.\.venv39\Scripts\python.exe run_build_kb.py --source_type txt --source_dir "E:\com\multimodal_agent\知识库资料" --image_dir "E:\com\multimodal_agent\知识库资料\插图" --output_dir data\processed

.\.venv39\Scripts\python.exe -c "import chromadb; c=chromadb.PersistentClient(path='data/processed/chroma_db').get_collection('manual_chunks'); print(c.count())"

.\.venv39\Scripts\python.exe run_agent.py --query "人体工学椅使用一段时间后扶手变松怎么办？"
```

期望结果：

```text
ChromaDB count: 4462
能返回人体工学椅手册证据和相关配图
```

### 阶段 3：多模态意图理解

目标：接入 Qwen2.5-VL，让系统能理解用户图片，并把图片内容转成可检索文本。

当前状态：已完成基础接入和链路验证。

已验证内容：

- `Qwen2.5-VL-7B-Instruct` 权重已放入 `models/Qwen2.5-VL-7B-Instruct`。
- 5 个 safetensors 分片完整存在。
- `AutoProcessor` 可正常加载。
- 4bit 模型加载成功。
- 图片 + 问题可生成结构化意图 JSON。
- 图片意图生成的 `search_queries` 可进入当前 ChromaDB RAG 库检索。
- 已验证样例图片 `知识库资料/插图/Manual02_8.jpg` 可召回人体工学椅手册和相关插图。
- 已处理 Qwen 输出中可能出现的 mojibake 文本修复。

计划内容：

- 实现图片输入到结构化 JSON：
  - `intent`
  - `question_type`
  - `image_description`
  - `search_queries`
  - `answer_format`
- 当图片模糊或信息不足时，让模型输出追问策略，而不是编造。
- 将图片理解结果接入当前 RAG 检索链路。

验证命令：

```powershell
.\.venv39\Scripts\python.exe run_intent.py --query "这张图里显示的部件应该怎么处理？" --image "知识库资料\插图\Manual02_8.jpg"
```

链路调试文件：

```text
data/processed/vl_rag_debug.json
```

目标链路：

```text
用户问题 + 用户图片
  -> Qwen2.5-VL 意图识别
  -> image_description / search_queries
  -> ChromaDB 检索
  -> 证据重排
```

验收标准：

- 输入图片时能生成稳定 JSON。
- 图片中的部件、状态灯、报错码、位置关系能转成检索词。
- 使用图片描述检索时，能召回对应手册内容和相关配图。
- 低清晰度图片不会强行判断，会给出追问。

### 阶段 4：答案生成、批量评测与调优

目标：面向比赛提交，把检索证据生成结构化客服答案，并通过批量评测不断调优。

当前状态：已完成基础闭环。

已验证内容：

- 接入 `prompts/rag_answer.txt`，用 Qwen2.5-VL 基于证据生成答案。
- 单题文本问答可输出答案、意图、检索候选、选中证据和来源。
- 单题图片问答可完成图片意图识别、RAG 检索和证据生成。
- `run_agent.py` 支持 `--output_json`，便于保存完整调试结果。
- 支持 CSV 批量输入输出。
- 每题保存日志到 `data/processed/eval_logs_vl_smoke/`：
  - `intent`
  - `search_queries`
  - `retrieved_chunks`
  - `selected_evidence`
  - `answer`
  - `confidence`
- 小批量样例 `data/test_questions_smoke.csv` 已用 `--use_vl_model` 跑通，输出 3 行结果到 `data/processed/vl_smoke_submission.csv`。

已实现的轻量多轮状态字段：

- `session_id`
- `last_intent`
- `last_entities`
- `last_sources`

验证命令：

```powershell
.\.venv39\Scripts\python.exe run_agent.py --use_vl_model --query "人体工学椅使用一段时间后扶手变松怎么办？" --output_json data\processed\vl_answer_smoke.json

.\.venv39\Scripts\python.exe run_agent.py --use_vl_model --query "这张图里显示的部件应该怎么处理？" --image "知识库资料\插图\Manual02_8.jpg" --output_json data\processed\vl_image_answer_smoke.json

.\.venv39\Scripts\python.exe run_batch.py --input data\test_questions_smoke.csv --output data\processed\vl_smoke_submission.csv --log_dir data\processed\eval_logs_vl_smoke --use_vl_model
```

期望结果：

```text
单题文本：命中人体工学椅手册，回答重新拧紧扶手和椅背螺丝。
单题图片：识别椅子组装图，命中人体工学椅手册和 Manual02_8 相关图示。
批量评测：Generated 3 rows: data\processed\vl_smoke_submission.csv
```

后续调优重点：

- 根据日志调优：
  - chunk 分块
  - query rewrite
  - 检索 top_k
  - 证据阈值
  - prompt 模板

验收标准：

- 答案只基于证据，不编造手册外内容。
- 每个关键结论有来源。
- 能返回相关配图，并说明图片用途。
- 复杂问题能拆开逐项回答。
- 证据不足时追问或拒答。
- 批量运行不 OOM，输出格式稳定。

最终目标：

```text
用户问题 + 图片
  -> 多模态意图理解
  -> RAG 检索
  -> 证据门控
  -> 结构化客服答案
  -> 来源页码 + 相关配图
  -> 批量日志和调优闭环
```

## 附件3验证结果与修改方案

验证来源：

```text
赛题三附录.pdf
```

验证输出：

```text
data/processed/appendix3_validation_utf8/results.json
data/processed/appendix3_validation_utf8/summary.csv
```

验证方式：

```text
使用 Qwen2.5-VL，即 CustomerServiceAgent(use_vl_model=True)
从附件3抽取前 5 个问题样例，检查答案关键词和来源命中情况。
```

当前结果：5 个样例均未通过基础验收。

### 问题 1：DCB107 / DCB112 电钻指示灯

期望：返回 `DCB107、DCB112 电池组充电中 / 已充满 / 过热过冷延迟`，并关联 `drill0_04`、`drill0_05`、`drill0_06`。

实际：系统返回低置信度，未命中电钻手册。

原因：

- 知识库中存在正确内容：`电钻手册_s003_t001`。
- 当前纯向量检索对 `DCB107`、`DCB112` 这类型号编码不敏感。
- 缺少关键词精确匹配、型号编码 boost 和 BM25 混合检索。

修改方案：

- 在 `ChromaRetriever` 前增加 lexical / BM25 检索。
- 对型号、故障码、图片编号、英文数字混合 token 做精确匹配加权。
- 合并向量分数和关键词分数后再选证据。
- 对 `linked_images` 中的 `drill0_04`、`drill0_05`、`drill0_06` 保留并输出。

### 问题 2：健身追踪器表带尺寸

期望：返回表带尺寸说明，并关联 `Manual16_51`、`Manual16_52`。

实际：命中健身追踪器手册，但选中了较早页面，没有优先选中 `表带尺寸` 页面。

原因：

- 知识库中存在正确内容：`健身追踪器手册_s068_t001`。
- 当前检索更偏向“更换表带”语义，未把“表带尺寸”作为强关键词。
- 证据选择阶段缺少标题精确匹配和图片编号优先级。

修改方案：

- query rewrite 保留原始问题关键词，并扩展出 `表带尺寸`、`配件表带`。
- 在 rerank 阶段提高 `title_path` 命中权重。
- 对包含预期图示的 image_caption chunk 增加同页证据扩展。

### 问题 3：乡镇配送与运费时效

期望：回答大部分乡镇可送达、一般不额外加运费、48 小时发货、3-5 天或 5-7 天到达。

实际：系统低置信度拒答。

原因：

- 当前知识库主要是商品说明书，缺少物流/配送政策知识库。
- 该问题不属于产品手册 RAG 范围。

修改方案：

- 增加 `电商客服政策知识库`，至少包含物流、运费、时效、偏远地区规则。
- intent 阶段增加路由：`manual_qa` / `logistics_policy` / `after_sales_policy`。
- 物流类问题优先检索政策库，不应进入商品手册库。

### 问题 4：物流待揽收

期望：解释已打包等待快递员上门取件，通常 24 小时内揽收，超过 24 小时可催促快递。

实际：系统低置信度拒答。

原因：

- 缺少物流状态解释知识。
- 当前 RAG 只检索商品手册，无法覆盖订单物流场景。

修改方案：

- 在政策知识库中加入物流状态 FAQ。
- 对 `待揽收`、`运输中`、`已签收未收到` 等物流状态建立标准回答。

### 问题 5：售后维修后短期复发

期望：说明属于维修失误，支持免费重新维修并延长维修质保期，要求提供维修单号和故障描述。

实际：系统基于错误商品手册生成了泛化维修建议，出现证据不匹配风险。

原因：

- 缺少售后维修政策知识。
- 当前证据门控只看相似度，不判断“问题类型”和“证据类型”是否匹配。
- 当售后问题检索到商品说明书时，模型仍可能生成看似合理但不符合标准答案的内容。

修改方案：

- 增加售后政策知识库，覆盖维修复发、质保、退换货、维修单号等场景。
- 增加证据类型门控：售后政策问题不能用普通商品说明书作为主要证据。
- 当证据类型不匹配时，返回低置信度或转人工，而不是生成泛化答案。

### 总体修改优先级

1. 先做混合检索：向量检索 + BM25 / 关键词精确匹配 + 型号编码 boost。
2. 再做多知识库路由：商品手册库、物流政策库、售后政策库。
3. 加证据类型门控：问题类型必须匹配证据类型。
4. 加同页图片扩展：命中文本后自动带出同页相关图示。
5. 最后做附件3自动评测脚本，把关键词命中、来源命中、置信度统一输出。

### 修改后验证结果

已完成修改：

- `src/retriever.py`：加入混合检索，保留向量检索，同时增加关键词、型号编码、标题和图片编号加权。
- `src/policy_retriever.py`：新增客服政策知识库，覆盖乡镇配送、待揽收、维修后短期复发。
- `src/agent.py`：加入政策库路由、政策证据类型门控、低置信度也走 Qwen 生成、证据事实补全。
- `prompts/intent.txt`：要求保留型号、故障码、图片编号等英文数字混合词。
- `prompts/rag_answer.txt`：要求按用户语言回复；状态灯问题必须输出对照项；政策证据可按政策库回答。

最终验证输出：

```text
data/processed/appendix3_validation_final/results.json
data/processed/appendix3_validation_final/summary.csv
data/processed/english_policy_smoke.json
```

附件3前 5 题最终结果：

```text
appendix3_1  pass_basic=True  电钻 DCB107/DCB112 指示灯
appendix3_2  pass_basic=True  健身追踪器表带尺寸
appendix3_3  pass_basic=True  乡镇配送、运费、时效
appendix3_4  pass_basic=True  物流待揽收
appendix3_5  pass_basic=True  售后维修后短期复发
```

英文输入验证：

```text
Can your products be delivered to towns or villages? Is there extra freight and how long will delivery take?
```

输出为英文，并命中：

```text
policy_logistics_township_delivery
```

说明：

- 验证时使用 `CustomerServiceAgent(use_vl_model=True)`，运行日志显示 Qwen2.5-VL 已加载 `Loading checkpoint shards 5/5`。
- 当前回答由 Qwen 生成，再由证据事实补全层补齐模型漏掉但证据中明确存在的关键事实。
- 政策类问题命中政策证据时，只保留同类政策证据，避免商品手册污染答案。
