# 学术文献智能审查系统

前后端分离的学术文献智能审查系统。上传 PDF 文献后，三个 AI Agent 通过 **ReAct 推理循环**、**工具调用**和**反馈机制**协同完成文献分析，结果通过 SSE 实时流式推送到前端。

## 核心架构

```
用户提问
    │
    ▼
┌─────────────────────────────────────────────┐
│  Agent A（资料搜集员）                        │
│  ┌──────────────────────────────────┐       │
│  │ ReAct Loop:                      │       │
│  │   Think → search_documents()     │       │
│  │        → 评估结果                 │       │
│  │        → search_by_topic()       │       │
│  │        → ... (多轮)              │       │
│  └──────────────────────────────────┘       │
└─────────────────┬───────────────────────────┘
                  │
                  ▼
┌─────────────────────────────────────────────┐
│  Agent B（批判审查员）                        │
│  - 审查 Agent A 的输出                       │
│  - 使用工具自行验证关键声明                    │
│  - 输出 NEEDS_REVISION 标记                  │
└─────────┬──────────────────┬────────────────┘
          │                  │
    [需要修订]          [审查通过]
          │                  │
          ▼                  │
   Agent A 补充检索 ←────┘   │
   (最多 2 轮反馈)           │
                             ▼
┌─────────────────────────────────────────────┐
│  Agent C（综述撰写者）                        │
│  - 综合 A 的事实 + B 的批判                   │
│  - 输出标准学术综述                            │
└─────────────────────────────────────────────┘
```

### 与传统 Prompt Chain 的区别

| 特性 | 传统 Prompt Chain | 本系统 |
|------|-------------------|--------|
| 工具调用 | ✗ | ✓ Agent 自主调用向量搜索工具 |
| 推理循环 | ✗ 单次调用 | ✓ ReAct 多轮迭代 |
| 反馈机制 | ✗ | ✓ Agent B → A 反馈修订循环 |
| 质量门控 | ✗ | ✓ NEEDS_REVISION 判定 |
| 错误中断 | ✗ 错误传播 | ✓ 每步检查，失败即停止 |
| 来源追踪 | ✗ | ✓ 每个事实标注文件名+页码 |

## 功能特性

- **PDF 上传**：拖拽上传，支持多文件，单文件最大 50 MB
- **智能分块**：RecursiveCharacterTextSplitter + 中文分隔符
- **中文嵌入**：使用 `BAAI/bge-base-zh-v1.5`（针对中文优化）
- **向量检索**：FAISS + MMR 去重
- **ReAct Agent**：基于 OpenAI Function Calling 的自主工具调用
- **软提醒 + 硬兜底**：6 次工具调用后引导总结，16 次强制总结，不会无限循环
- **反馈循环**：批判审查不通过时自动补充检索
- **来源溯源**：检索结果标注文件名和页码
- **SSE 流式推送**：Agent 状态、工具调用、内容生成实时可见
- **Agent 状态面板**：可视化 A→B→C 工作流程，刷新后持久保留
- **工具调用可视化**：展开/折叠卡片查看每次检索详情
- **智能滚动**：生成时仅在底部时自动跟随，不打断回看

---

## 环境要求

| 工具 | 最低版本 | 检查命令 |
|------|---------|---------|
| **Python** | 3.10+ | `python --version` |
| **pip** | 最新 | `python -m pip --version` |
| **Node.js** | 18+ | `node --version` |
| **npm** | 9+ | `npm --version` |
| **Git** | 任意 | `git --version` |

> **Windows 用户**：如果 `pip` 命令不可用，请始终使用 `python -m pip` 代替。

---

## 从零部署（完整步骤）

### 1. 克隆项目

```bash
git clone <仓库地址>
cd agent
```

### 2. 安装后端依赖

```bash
# 建议使用虚拟环境（可选但推荐）
python -m venv .venv

# 激活虚拟环境
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Windows CMD:
.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

# 安装依赖
python -m pip install -r requirements.txt
```

> **首次运行**会自动下载嵌入模型 `BAAI/bge-base-zh-v1.5`（约 400 MB），需要联网。下载后缓存在本地，后续启动无需再下载。

### 3. 安装前端依赖

```bash
cd frontend
npm install
cd ..
```

### 4. 启动服务

需要**两个终端窗口**，分别运行后端和前端：

**终端 1 — 后端（端口 8000）**

```bash
# 开发模式（文件变化自动重启）
python -m uvicorn app:app --reload --port 8000

# 或者生产模式（稳定，推荐实际使用）
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

**终端 2 — 前端（端口 3000）**

```bash
cd frontend
npm run dev
```

### 5. 访问应用

打开浏览器访问 **http://localhost:3000**

> 如果 3000 端口被占用，Next.js 会自动尝试 3001，终端会显示实际端口号。

### 6. 首次配置

1. 在左侧边栏展开「核心引擎配置」
2. 填入你的 **API Key**、**Base URL** 和**模型名称**
   - 支持任何 OpenAI 兼容 API（OpenAI、DeepSeek、通义千问、本地 Ollama 等）
   - 示例：DeepSeek → Base URL: `https://api.deepseek.com`，模型: `deepseek-chat`
3. 点击「保存配置」
4. 拖拽上传 PDF 文献 → 点击「处理文件」
5. 在底部输入框提问，观察三个 Agent 的协同分析过程

---

## 常见问题

### `pip` / `python` 命令不可用

- Windows：确认 Python 已安装，使用 `python -m pip` 代替 `pip`
- 如果 `python` 不可用，尝试 `python3` 或 `py`

### 嵌入模型下载失败

首次启动时需下载 `BAAI/bge-base-zh-v1.5`。如果网络不佳：

```bash
# 方法 1：设置 HuggingFace 镜像（中国大陆推荐）
# Windows PowerShell:
$env:HF_ENDPOINT="https://hf-mirror.com"
# macOS / Linux:
export HF_ENDPOINT=https://hf-mirror.com

# 然后正常启动后端
python -m uvicorn app:app --reload --port 8000
```

### 端口被占用

```bash
# 后端改用其他端口
python -m uvicorn app:app --port 8001

# 前端会自动适配，但需要设置环境变量指向新端口
# Windows PowerShell:
$env:NEXT_PUBLIC_API_URL="http://localhost:8001"
# macOS / Linux:
NEXT_PUBLIC_API_URL=http://localhost:8001 npm run dev
```

### Agent 管道中断

如果提问后无响应或中途断开：
- 检查后端终端是否有报错
- 确认 API Key 和 Base URL 配置正确
- 开发模式下编辑后端代码会触发自动重启，中断当前请求是正常行为

---

## API 端点

| 方法 | 路径 | 功能 |
|------|------|------|
| `POST` | `/api/config` | 配置 API Key / Base URL / 模型 |
| `GET` | `/api/config/status` | 检查就绪状态 |
| `POST` | `/api/upload` | 上传并处理 PDF 文件 |
| `GET` | `/api/documents` | 列出已处理文献 |
| `DELETE` | `/api/documents/{name}` | 删除单个文献 |
| `DELETE` | `/api/documents` | 清空知识库 |
| `POST` | `/api/ask` | 提问（SSE 流式返回） |
| `GET` | `/api/history` | 获取对话历史 |
| `DELETE` | `/api/history` | 清空对话历史 |

## 项目结构

```
├── app.py                  # FastAPI 后端 + SSE 流式推送 + Agent 编排
├── config.py               # 全局配置常量
├── utils.py                # PDF 处理、文本分块、向量库管理
├── agents/
│   ├── base.py             # BaseAgent: ReAct 循环 + Function Calling
│   ├── researcher.py       # Agent A: 资料搜集（带工具）
│   ├── critic.py           # Agent B: 批判审查（带工具 + 修订判定）
│   └── synthesizer.py      # Agent C: 综述撰写
├── tools/
│   └── vector_search.py    # 向量搜索工具定义与实现
├── tests/
│   └── test_core.py        # 单元测试
├── requirements.txt        # Python 依赖
├── frontend/               # Next.js 前端
│   ├── src/
│   │   ├── app/            # 页面与全局样式
│   │   ├── components/     # Sidebar / ChatMessage / AgentPipeline
│   │   └── lib/            # 类型定义 + API 配置
│   ├── package.json
│   └── next.config.mjs     # API 代理配置 → localhost:8000
└── .gitignore
```

## 技术栈

**后端**
- **FastAPI** + **Uvicorn** — REST API + SSE 流式推送
- **pypdf** — PDF 文本提取
- **LangChain** — 文本分块 + FAISS 集成
- **FAISS** — 向量相似度搜索
- **BAAI/bge-base-zh-v1.5** — 中文文本嵌入
- **OpenAI SDK** — LLM API + Function Calling（支持兼容 API）

**前端**
- **Next.js 14** — React 框架
- **TypeScript** — 类型安全
- **Tailwind CSS** — 样式
- **react-markdown** — Markdown 渲染
- **Lucide React** — 图标
