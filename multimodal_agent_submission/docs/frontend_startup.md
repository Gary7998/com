# 前端工作台启动指南

## 前置条件

- Python 环境：`.venv39`（已安装 chromadb, sentence-transformers, fastapi, uvicorn）
- Node.js：v25+（已安装）
- HuggingFace 模型已缓存到 `C:\Users\anhui\.cache\huggingface\hub\`
- 知识库已构建：`data/processed/chunks.jsonl` + `data/processed/chroma_db/`

---

## 方式一：一键启动（推荐）

### 双击运行 .bat

在文件资源管理器中找到并**双击**运行：

```
E:\com\multimodal_agent\start_workbench.bat
```

> 可将其发送到桌面快捷方式，方便日常使用。

### 或 PowerShell

```powershell
.\start_workbench.ps1
```

> 如遇执行策略限制，先运行：`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 脚本做了什么

1. 启动后端 API（127.0.0.1:8000），等待约 8 秒就绪
2. 使用 `web\node_modules\.bin\vite.cmd` 启动前端 Vite 开发服务器（127.0.0.1:5173）
3. 看到 Vite 就绪提示后，打开浏览器访问 `http://127.0.0.1:5173`

> **注意**：API 窗口会保持打开，关闭前端终端后需手动关闭 API 窗口。

---

## 方式二：手动启动

### 第一步：启动后端 API

打开**第一个终端**，执行：

```bash
cd E:\com\multimodal_agent
set HF_HUB_OFFLINE=1
.venv39\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

> `HF_HUB_OFFLINE=1` 强制使用本地缓存的 BGE 模型，避免因网络问题卡住。

看到以下输出说明后端启动成功：

```
INFO:     Started server process
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### 第二步：启动前端开发服务器

打开**第二个终端**，执行：

```bash
cd E:\com\multimodal_agent\web
.\node_modules\.bin\vite.cmd --host 127.0.0.1 --port 5173
```

看到以下输出说明前端启动成功：

```
VITE v6.x.x  ready in xxx ms
➜  Local:   http://127.0.0.1:5173/
```

### 第三步：打开浏览器

访问 **http://127.0.0.1:5173**

---

## API 端点速查

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/api/health` | 健康检查 |
| `POST` | `/api/chat` | 单题问答 |
| `POST` | `/api/upload-image` | 图片上传 |
| `GET` | `/api/system/status` | 系统状态 |
| `GET` | `/api/kb/status` | 知识库状态 |

## 常见问题

### Q: 启动 API 时报 `ModuleNotFoundError: No module named 'chromadb'`

使用了错误的 Python 环境。请确认使用 `.venv39` 而不是 `.venv`：

```bash
.venv39\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

### Q: 启动 API 时报 HuggingFace 连接超时

设置离线模式：

```bash
set HF_HUB_OFFLINE=1
```

### Q: 前端页面打开后 API 调用失败

确认后端是否已启动且端口正确（8000）。Vite 配置了代理，`/api` 请求会自动转发到 `http://127.0.0.1:8000`。

### Q: 一键启动 .bat 双击后网页打不开，浏览器显示 404

如果终端里显示 `VITE v8.x`，通常说明启动到了全局或临时 Vite，而不是项目 `web` 目录下的本地 Vite。当前启动脚本已固定使用：

```text
E:\com\multimodal_agent\web\node_modules\.bin\vite.cmd
```

请先关闭旧的 Vite 窗口，再重新双击 `start_workbench.bat`。正常情况下终端应显示 `VITE v6.x`，访问 `http://127.0.0.1:5173` 应返回前端页面。

如果页面能打开但 API 调用失败，可能是 API 启动较慢。等待 API 窗口出现 `Uvicorn running on...` 后刷新浏览器页面。若 API 窗口有报错，请根据错误信息排查。

### Q: 首次问答较慢

嵌入模型（bge-small-zh-v1.5）首次加载需要几秒钟，后续问答会快很多。如果用 VL 模型（Qwen2.5-VL-7B），首次加载需要更长时间。
