# 多模态客服智能体 RAG 知识库设计

## 1. 设计目标

参赛系统需要同时处理顾客文字问题和图片，并从“使用手册 + 手册插图”中返回准确内容和相关配图。

RAG 库不是只存文本，而是要把手册中的文本、图片、页码、标题、坐标和图文关系统一建模，保证答案能做到：

1. 回答内容来自手册证据。
2. 能返回对应页码和标题。
3. 能返回相关配图。
4. 每张配图说明它帮助用户理解什么。
5. 低置信度时追问或拒答，避免幻觉。

## 2. 数据来源

| 数据 | 来源 | 用途 |
|---|---|---|
| 手册正文 | PDF 文本解析 | 安装步骤、故障说明、参数解释、注意事项 |
| 手册插图 | PDF 图片提取 | 展示部件位置、操作动作、状态灯、结构示意 |
| 图片周边文字 | 图片所在页附近文本 | 生成图片 caption，辅助图片检索 |
| 页码 | PDF 页索引 | 答案引用来源 |
| 标题层级 | 目录/字号/版面规则 | 提升检索命中和答案可读性 |
| 坐标 bbox | PDF block/image 坐标 | 建立图文邻近关系 |

## 3. 知识库条目结构

每个知识库条目统一称为 chunk。正文和图片都会进入索引，但图片以 caption 文本形式进入向量库。

### 3.1 正文 chunk

```json
{
  "chunk_id": "manualA_p12_t003",
  "manual_id": "manualA",
  "page": 12,
  "type": "text",
  "title_path": "安装 > 更换墨盒",
  "text": "打开前盖，等待墨盒停在更换位置...",
  "bbox": [72.1, 120.0, 520.3, 180.5],
  "linked_images": ["manualA_p12_img002.png"]
}
```

### 3.2 图片 caption chunk

```json
{
  "chunk_id": "manualA_p12_img002_caption",
  "manual_id": "manualA",
  "page": 12,
  "type": "image_caption",
  "title_path": "安装 > 更换墨盒",
  "text": "图片显示墨盒仓打开后的卡扣位置，红色箭头指向释放按钮。",
  "image_path": "data/images/manualA/manualA_p12_img002.png",
  "bbox": [80.0, 220.0, 500.0, 420.0],
  "linked_images": ["manualA_p12_img002.png"]
}
```

## 4. 图文关联策略

图片必须和手册正文建立关系，否则无法满足“精准返回相关配图”。

关联规则：

1. 同页优先：正文 chunk 默认关联同页图片。
2. 坐标邻近：图片上方、下方或旁边的文本优先作为图片说明。
3. 标题一致：图片所在页的标题路径继承给图片 caption。
4. 步骤保护：如果图片附近是步骤说明，不切断步骤，整段绑定图片。
5. 多图去重：同一答案中同一图片只返回一次。

## 5. 建库流程

```text
PDF 使用手册
  |
  v
PyMuPDF 解析
  |-- 提取正文、页码、bbox
  |-- 提取图片、页码、bbox、image_path
  v
图文关联
  |-- 同页关联
  |-- 坐标邻近关联
  |-- 标题路径继承
  v
chunk 生成
  |-- 正文 chunk
  |-- 图片 caption chunk
  v
bge-small-zh-v1.5 embedding
  |
  v
ChromaDB 持久化
  |
  v
manifest.json 记录版本、手册 hash、chunk 数、图片数
```

## 6. 检索流程

用户输入可能是纯文本，也可能是文本 + 图片。

```text
用户问题 + 用户图片
  |
  v
Qwen2.5-VL 意图识别
  |-- 用户真实意图
  |-- 图片描述
  |-- 问题类型
  |-- 检索短句
  v
多路检索
  |-- 原问题检索
  |-- 图片描述检索
  |-- 改写关键词检索
  v
候选合并去重
  |
  v
重排打分
  |-- 向量相似度
  |-- 标题关键词匹配
  |-- 图片 caption 匹配
  |-- 同页上下文加权
  v
top 3-5 证据块
  |
  v
答案生成 + 来源页码 + 相关配图
```

## 7. 重排评分

```text
final_score =
  0.70 * vector_similarity
+ 0.15 * title_keyword_match
+ 0.10 * image_caption_match
+ 0.05 * same_page_context_bonus
```

解释：

| 因子 | 作用 |
|---|---|
| vector_similarity | 保证语义相关 |
| title_keyword_match | 提升章节命中，例如“安装”“状态灯”“故障码” |
| image_caption_match | 让图片相关问题能召回手册插图 |
| same_page_context_bonus | 图片和正文在同页时互相增强 |

## 8. 返回结果格式

检索模块返回给生成模块的证据应包含：

```json
{
  "chunk_id": "manualA_p12_t003",
  "score": 0.82,
  "manual_id": "manualA",
  "page": 12,
  "title_path": "安装 > 更换墨盒",
  "text": "打开前盖，等待墨盒停在更换位置...",
  "linked_images": [
    {
      "image_path": "data/images/manualA/manualA_p12_img002.png",
      "reason": "用于查看墨盒仓卡扣位置"
    }
  ]
}
```

## 9. 答案约束

生成答案时必须遵守：

1. 每个结论必须来自检索证据。
2. 不能编造手册没有的型号、参数、故障原因和维修步骤。
3. 安装、拆卸、维修、用电相关内容必须加安全提醒。
4. 必须列出参考来源：手册名、第 N 页、标题。
5. 如有相关图片，必须列出“相关图示”，并说明图片帮助用户理解什么。
6. 证据不足时追问或拒答。

推荐答案结构：

```text
结论：...

处理步骤：
1. ...
2. ...
3. ...

相关图示：
- manualA_p12_img002.png：用于查看墨盒仓卡扣位置。

注意事项：
- ...

参考来源：
- manualA，第 12 页，安装 > 更换墨盒
```

## 10. 低置信度策略

| 条件 | 处理 |
|---|---|
| top1 分数低于阈值 | 明确说明手册中未找到足够相关内容 |
| top1 和 top2 主题分散 | 追问产品型号、故障码、部件名称或图片角度 |
| 涉及安全/维修但证据不足 | 给安全提示，并建议人工客服 |
| 用户图片模糊 | 说明无法确认图片细节，要求补拍或补充文字 |

## 11. MVP 实现对应文件

| 模块 | 文件 |
|---|---|
| PDF 解析与图片提取 | `src/pdf_parser.py` |
| 知识库构建 | `src/build_kb.py` |
| Chroma metadata 转换 | `src/build_kb.py::to_chroma_metadata` |
| 检索与证据选择 | `src/retriever.py` |
| 多模态意图识别 | `prompts/intent.txt` |
| RAG 答案生成 | `prompts/rag_answer.txt` |
| Agent 编排 | `src/agent.py` |
| 批量评测日志 | `src/evaluator.py` |

## 12. 后续增强

第一阶段先实现文本化多模态 RAG，不直接做图片向量检索。

后续可以增强：

1. OCR：处理扫描版手册。
2. 图片 caption 质量：用 Qwen2.5-VL 为手册插图生成更准确说明。
3. BM25 + 向量混合检索：提升精确关键词命中。
4. reranker：对 top 20 候选做更精细排序。
5. answer guard：生成后检查是否有证据外内容。

