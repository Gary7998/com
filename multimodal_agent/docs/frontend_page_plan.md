# 多模态客服智能体前端页面计划书

## 1. 项目定位

当前项目是一个本地运行的多模态客服智能体，核心能力包括：

- TXT 手册解析、图片关联和图文 chunk 构建。
- bge-small-zh-v1.5 + ChromaDB 文本检索。
- Qwen2.5-VL 图片理解和 RAG 答案生成。
- CSV 批量输入输出。
- 每题保存检索证据日志，便于错误回放。
- 客服政策库路由，覆盖物流、售后和商品手册类问题。

前端页面的目标不是做营销官网，而是做一个类似 Codex 的本地工作台：

- 左侧管理会话、批量任务和知识库。
- 中间进行多模态客服对话。
- 右侧展示检索证据、来源页码、相关配图和调试日志。

建议产品名：

```text
多模态客服智能体工作台
```

## 2. 建设目标

### 2.1 核心目标

1. 支持用户输入文本问题和上传图片。
2. 调用现有智能体能力生成客服答案。
3. 展示答案置信度、引用来源和相关配图。
4. 展示 RAG 检索证据，证明答案来自知识库而不是编造。
5. 支持 CSV 批量评测和单题日志查看。
6. 支持知识库状态、模型状态和 GPU 状态检查。

### 2.2 第一版 MVP 目标

第一版优先完成：

- Web 页面启动后直接进入问答工作台。
- 能输入文本问题并得到答案。
- 能上传图片并启用 Qwen2.5-VL。
- 能在右侧看到来源、页码、证据文本和相关配图。
- 能查看系统状态。

批量评测和知识库管理可以作为第二阶段开发。

## 3. 推荐形态

建议先做 Web 前端，不建议一开始做桌面客户端。

原因：

- Web 开发速度更快。
- 更适合比赛演示。
- 后续可以用 Electron 或 Tauri 封装成客户端。
- 当前项目是 Python 工程，Web + FastAPI 接入成本最低。

推荐路线：

```text
React Web 前端 -> FastAPI 后端 -> 稳定后封装 Electron 客户端
```

## 4. 页面整体布局

整体参考 Codex 的工作台布局：

```text
+------------------------------------------------------+
| 顶部栏：项目名 / 模型状态 / GPU 状态 / 设置           |
+-------------+-------------------------+--------------+
| 左侧栏       | 主工作区                 | 右侧证据栏    |
| 会话列表     | 多模态客服对话            | 检索证据      |
| 批量任务     | 图片上传 + 问题输入        | 来源页码      |
| 知识库管理   | 回答结果                  | 相关配图      |
| 调试日志     |                           | JSON 日志     |
+-------------+-------------------------+--------------+
```

## 5. 页面模块设计

### 5.1 顶部状态栏

用途：展示当前系统状态和主要操作入口。

展示内容：

- 项目名：多模态客服智能体工作台
- 当前模型状态：未加载 / 加载中 / 已就绪 / 错误
- GPU 状态：CUDA 可用 / 不可用
- 当前知识库状态：已构建 / 未构建 / 构建中
- 设置按钮

建议交互：

- 点击模型状态可查看模型路径和加载日志。
- 点击知识库状态可跳转到知识库管理页。
- 状态异常时使用红色或黄色状态点提示。

### 5.2 左侧导航栏

用途：管理页面入口和历史任务。

导航项：

- 智能问答
- 批量评测
- 知识库管理
- 运行日志
- 系统设置

智能问答下可展示历史会话：

```text
今天
- 人体工学椅扶手松动
- DCB107 指示灯含义
- 表带尺寸咨询

昨天
- 乡镇配送问题
- 售后维修复发
```

### 5.3 智能问答页

这是启动后的默认页面。

核心功能：

- 文本输入框
- 图片上传区
- 启用 VL 模型开关
- 发送按钮
- 多轮会话展示
- 回答置信度展示
- 来源和相关配图展示

用户输入区：

```text
+------------------------------------------------+
| 输入客服问题，例如：人体工学椅扶手变松怎么办？ |
+------------------------------------------------+
| 上传图片 | 启用 VL 模型 | 发送                 |
+------------------------------------------------+
```

回答展示格式：

```text
答案
根据手册说明，扶手变松时应检查扶手和椅背连接处的螺丝是否松动，并使用配套工具重新拧紧。

置信度：0.88

来源：
- 人体工学椅手册 / 第 8 页 / 扶手安装说明
- Manual02_8.jpg：展示扶手与椅背连接位置
```

### 5.4 右侧证据栏

用途：展示 RAG 检索证据和调试信息。

建议固定在页面右侧，可折叠。

展示内容：

- 意图识别结果
- 检索 query
- 命中的知识库类型
- 选中证据
- 来源页码
- 相关图片
- 原始 JSON 日志入口

证据卡片字段：

```text
manual_id: 人体工学椅手册
page: 8
title_path: 安装说明 / 扶手安装
score: 0.86
evidence_type: manual_qa
linked_images:
- Manual02_8.jpg
```

### 5.5 批量评测页

用途：把现有 CSV 批量流程前端化。

功能：

- 上传 CSV
- 选择是否启用 VL 模型
- 设置输出任务名
- 开始批量运行
- 显示进度条
- 展示每题结果
- 查看单题日志
- 下载输出 CSV

表格字段：

```text
id | question | image_path | answer | confidence | status | log
```

对应当前命令：

```powershell
.\.venv39\Scripts\python.exe run_batch.py --input data\test_questions_smoke.csv --output data\processed\vl_smoke_submission.csv --log_dir data\processed\eval_logs_vl_smoke --use_vl_model
```

### 5.6 知识库管理页

用途：展示和重建知识库。

展示内容：

- 手册数量
- chunk 数量
- ChromaDB collection count
- 政策库状态
- 最近构建时间
- 最近构建日志

操作：

- 重建知识库
- 仅解析资料
- 仅重建向量索引
- 查看 manifest

对应当前命令：

```powershell
.\.venv39\Scripts\python.exe run_build_kb.py --source_type txt --source_dir "E:\com\multimodal_agent\知识库资料" --image_dir "E:\com\multimodal_agent\知识库资料\插图" --output_dir data\processed
```

### 5.7 运行日志页

用途：集中查看每题运行日志和错误信息。

展示内容：

- 最近问答日志
- 批量评测日志
- 错误日志
- 原始 JSON 查看器

日志字段：

```text
timestamp
query
image_path
intent
search_queries
retrieved_chunks
selected_evidence
answer
confidence
error
```

### 5.8 系统设置页

用途：管理本地路径和运行参数。

配置项：

- Python 环境路径
- Qwen2.5-VL 模型路径
- bge-small-zh-v1.5 模型路径
- ChromaDB 路径
- 默认 top_k
- 是否启用 VL 模型
- 最大输出 token
- 图片输入大小限制

## 6. 推荐技术栈

### 6.1 前端

```text
React
Vite
TypeScript
Tailwind CSS
shadcn/ui
lucide-react
```

理由：

- React + Vite 启动快，适合本地工具。
- TypeScript 便于维护接口类型。
- Tailwind CSS 适合快速搭建工作台界面。
- shadcn/ui 适合构建简洁、克制的工具型组件。
- lucide-react 提供常用图标。

### 6.2 后端 API

```text
FastAPI
uvicorn
pydantic
```

理由：

- 当前项目是 Python 工程，FastAPI 接入成本最低。
- 可以直接调用现有 `CustomerServiceAgent`。
- 适合封装同步和异步任务接口。

## 7. 推荐目录结构

```text
multimodal_agent/
|-- api/
|   |-- main.py
|   |-- schemas.py
|   |-- services/
|       |-- agent_service.py
|       |-- batch_service.py
|       |-- kb_service.py
|       |-- system_service.py
|
|-- web/
|   |-- package.json
|   |-- index.html
|   |-- vite.config.ts
|   |-- src/
|       |-- App.tsx
|       |-- main.tsx
|       |-- pages/
|       |   |-- ChatPage.tsx
|       |   |-- BatchPage.tsx
|       |   |-- KnowledgeBasePage.tsx
|       |   |-- LogsPage.tsx
|       |   |-- SettingsPage.tsx
|       |-- components/
|       |   |-- AppShell.tsx
|       |   |-- Sidebar.tsx
|       |   |-- TopStatusBar.tsx
|       |   |-- ChatComposer.tsx
|       |   |-- MessageList.tsx
|       |   |-- EvidencePanel.tsx
|       |   |-- ImageUploader.tsx
|       |   |-- JsonViewer.tsx
|       |-- api/
|       |   |-- client.ts
|       |   |-- types.ts
|       |-- styles/
|           |-- globals.css
```

## 8. API 设计

### 8.1 问答接口

```text
POST /api/chat
```

请求：

```json
{
  "query": "人体工学椅使用一段时间后扶手变松怎么办？",
  "image_path": null,
  "use_vl_model": true,
  "session_id": "demo-session"
}
```

响应：

```json
{
  "answer": "根据手册说明，扶手变松时应检查扶手和椅背连接处的螺丝是否松动，并使用配套工具重新拧紧。",
  "confidence": 0.88,
  "intent": {},
  "search_queries": [],
  "selected_evidence": [],
  "related_images": [],
  "sources": [],
  "log_path": "data/processed/eval_logs/demo.json"
}
```

### 8.2 图片上传接口

```text
POST /api/upload-image
```

响应：

```json
{
  "image_path": "data/uploads/demo.jpg",
  "preview_url": "/static/uploads/demo.jpg"
}
```

### 8.3 批量评测接口

```text
POST /api/batch/run
GET /api/batch/{task_id}
```

批量任务响应：

```json
{
  "task_id": "batch-20260529-001",
  "status": "running",
  "progress": 0.35,
  "output_csv": "data/processed/batch-20260529-001.csv",
  "log_dir": "data/processed/eval_logs_batch-20260529-001"
}
```

### 8.4 知识库状态接口

```text
GET /api/kb/status
POST /api/kb/build
```

响应：

```json
{
  "manual_count": 21,
  "chunk_count": 4462,
  "chroma_count": 4462,
  "policy_kb_ready": true,
  "last_build_time": "2026-05-29 18:00:00"
}
```

### 8.5 系统状态接口

```text
GET /api/system/status
```

响应：

```json
{
  "python_env": "E:\\com\\multimodal_agent\\.venv39",
  "cuda_available": true,
  "gpu_name": "RTX 5060 Ti",
  "vl_model_ready": true,
  "embedding_model_ready": true,
  "chroma_ready": true
}
```

## 9. 数据结构建议

### 9.1 前端消息结构

```ts
type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  text: string;
  imageUrl?: string;
  createdAt: string;
  confidence?: number;
  sources?: Source[];
  evidence?: Evidence[];
};
```

### 9.2 证据结构

```ts
type Evidence = {
  chunkId: string;
  manualId: string;
  page?: number;
  titlePath?: string;
  text: string;
  score?: number;
  evidenceType: "manual_qa" | "logistics_policy" | "after_sales_policy";
  linkedImages: string[];
};
```

### 9.3 来源结构

```ts
type Source = {
  label: string;
  manualId?: string;
  page?: number;
  imagePath?: string;
  description?: string;
};
```

## 10. 视觉设计规范

### 10.1 风格定位

这是比赛演示和调试工作台，不是营销落地页。

设计关键词：

- 深色工作台
- 高信息密度
- 清晰分栏
- 证据可追踪
- 状态明确
- 少装饰
- 少大段说明文字

### 10.2 配色建议

```text
页面背景：#0f1115
主面板：#171a21
次级面板：#1f2430
边框：#2a2f3a
主色：#5b8cff
成功：#35c759
警告：#ffcc00
错误：#ff453a
主文本：#f4f6fa
次文本：#a8b0bd
弱文本：#6f7887
```

### 10.3 组件规范

- 按钮使用图标 + 文本。
- 工具按钮使用 lucide 图标。
- 状态使用小圆点或 Badge。
- 证据卡片保持紧凑。
- 图片预览使用固定比例，避免布局跳动。
- 日志 JSON 使用等宽字体。

## 11. 开发阶段计划

### 阶段一：后端 API 封装

目标：把现有 CLI 能力封装成 FastAPI。

交付内容：

- `POST /api/chat`
- `POST /api/upload-image`
- `GET /api/system/status`
- `GET /api/kb/status`
- 能返回完整证据 JSON

验收标准：

- 不通过命令行也能完成单题问答。
- 图片上传后能传入智能体。
- API 返回答案、置信度、证据和来源。

### 阶段二：问答工作台

目标：完成默认启动页面。

交付内容：

- AppShell 布局
- 左侧导航
- 中间问答区
- 右侧证据栏
- 图片上传
- VL 模型开关

验收标准：

- 页面打开后直接可提问。
- 回答能显示来源和相关配图。
- 证据栏能展示 selected_evidence。

### 阶段三：批量评测页面

目标：把 CSV 批量流程前端化。

交付内容：

- CSV 上传
- 批量任务启动
- 进度展示
- 结果表格
- 单题日志查看
- CSV 下载

验收标准：

- 能跑通 3 条 smoke 数据。
- 能查看每题 answer、confidence 和 log。

### 阶段四：知识库管理和系统监控

目标：减少演示时对命令行的依赖。

交付内容：

- 知识库状态页
- 一键重建知识库
- 模型状态检查
- GPU / CUDA 状态检查
- 最近错误日志

验收标准：

- 页面能显示 ChromaDB count。
- 页面能显示 CUDA 是否可用。
- 知识库构建失败时有明确错误提示。

### 阶段五：客户端封装

目标：在 Web 稳定后封装成桌面客户端。

可选技术：

- Electron
- Tauri

建议只有在 Web 工作台稳定后再做。

## 12. MVP 验收清单

第一版完成时，应满足：

- [ ] 启动后进入智能问答页。
- [ ] 支持文本问题输入。
- [ ] 支持图片上传。
- [ ] 支持启用或关闭 VL 模型。
- [ ] 能展示答案。
- [ ] 能展示置信度。
- [ ] 能展示来源页码。
- [ ] 能展示相关配图。
- [ ] 能展示检索证据。
- [ ] 能查看系统状态。
- [ ] 出错时显示明确错误信息。

第二版完成时，应满足：

- [ ] 支持 CSV 批量评测。
- [ ] 支持批量进度显示。
- [ ] 支持下载输出 CSV。
- [ ] 支持查看每题 JSON 日志。
- [ ] 支持知识库状态查看。
- [ ] 支持一键重建知识库。

## 13. 风险与处理方案

### 13.1 模型加载时间长

风险：

- Qwen2.5-VL 加载较慢，页面可能误以为系统卡死。

处理：

- 后端启动时提供模型加载状态。
- 前端显示加载中状态。
- 首次调用时提示模型正在加载。

### 13.2 单次问答耗时较长

风险：

- VL 图片理解和答案生成可能耗时较长。

处理：

- 前端使用流式状态或 loading 步骤。
- 展示当前阶段：图片理解、检索、生成答案。
- 长任务允许取消。

### 13.3 路径和中文文件名问题

风险：

- Windows 下中文路径、空格路径和反斜杠可能导致前后端路径错误。

处理：

- API 内部统一使用绝对路径。
- 前端只保存服务端返回的文件 ID 或 URL。
- 不让浏览器直接拼接本地路径。

### 13.4 批量任务阻塞 API

风险：

- 批量评测耗时长，不能阻塞普通问答接口。

处理：

- 批量任务放到后台线程或任务队列。
- 前端轮询任务状态。

## 14. 推荐优先级

开发优先级：

1. FastAPI 单题问答接口。
2. React 问答主页面。
3. 右侧证据栏。
4. 图片上传。
5. 系统状态接口。
6. 批量评测页面。
7. 知识库管理页面。
8. Electron / Tauri 客户端封装。

第一阶段最小闭环：

```text
FastAPI /api/chat
  -> 调用 CustomerServiceAgent
  -> 返回 answer + confidence + evidence
  -> React 页面展示
```

完成这个闭环后，项目就能从命令行工具升级为可演示的多模态客服智能体工作台。
