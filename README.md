# Multimodal Customer Service Agent

基于 Qwen2.5-VL 与 RAG 的多模态客服智能体，支持文字和图片咨询，可针对产品使用、安装、故障排查、物流及售后问题生成带证据来源的结构化回答。

## 核心能力

- 多模态理解：使用 Qwen2.5-VL 识别用户意图、图片部件、状态灯和故障码。
- 混合检索：融合 bge-small-zh-v1.5、ChromaDB、BM25 和关键词精确匹配。
- 证据约束：基于手册和客服政策生成答案，支持低置信度拒答、来源引用和相关配图。
- 服务化部署：提供 FastAPI `/chat` 接口、React 调试工作台、会话状态和批量评测日志。

## 项目数据

- 产品手册：21 本
- 知识片段：4462 条
- 手册插图：2608 张
- 附件基础样例验证：5/5 通过

## 技术栈

Python、PyTorch、Qwen2.5-VL、Sentence-Transformers、ChromaDB、BM25、FastAPI、React、TypeScript。

## 目录结构

```text
.
|-- multimodal_agent/             # 完整开发与评测工程
|   |-- api/                      # FastAPI 接口
|   |-- src/                      # Agent、知识库、检索与模型模块
|   |-- prompts/                  # 意图识别和 RAG 回答提示词
|   |-- web/                      # React 调试工作台
|   |-- docs/                     # 技术文档、接口文档和验证报告
|   `-- 知识库资料/                # 产品手册文本与插图
|-- multimodal_agent_submission/  # 比赛提交版本
`-- 多模态客服智能体比赛方案.md      # 系统设计方案
```

## 环境准备

推荐使用 Python 3.9，并根据设备安装对应版本的 PyTorch。

```powershell
cd multimodal_agent
python -m venv .venv39
.\.venv39\Scripts\Activate.ps1
pip install -r requirements.txt
```

模型权重未上传到 GitHub，请自行下载并放置到：

```text
multimodal_agent/models/
|-- Qwen2.5-VL-7B-Instruct/
`-- bge-small-zh-v1.5/
```

## 构建知识库

```powershell
python run_build_kb.py `
  --source_type txt `
  --source_dir "知识库资料" `
  --image_dir "知识库资料\插图" `
  --output_dir "data\processed"
```

## 运行问答

文本问答：

```powershell
python run_agent.py --query "人体工学椅扶手变松应该怎么办？"
```

多模态问答：

```powershell
python run_agent.py `
  --query "图片中的部件应该如何安装？" `
  --image "知识库资料\插图\Manual02_8.jpg" `
  --use_vl_model
```

## 启动 Web 服务

```powershell
$env:KAFU_API_TOKEN="dev-token"
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

启动后访问 `http://127.0.0.1:8000`。

## 文档

- [技术文档](multimodal_agent/docs/技术文档.md)
- [接口说明](multimodal_agent/docs/接口说明文档.md)
- [验证报告](multimodal_agent/docs/验证报告.md)
- [RAG 知识库设计](multimodal_agent/docs/rag_knowledge_base_design.md)

