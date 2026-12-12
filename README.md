# Agent Scope

基于 [AgentScope](https://github.com/agentscope-ai/agentscope) 的完整 Agent 平台：
底层是可复用的 `scope/` 框架，上层是 FastAPI 后端与 Vue 3 移动端适配前端。

> **当前版本：`v0.30.0`**
>
> 已从“框架层 + 基础账号”升级为可运行的 Agent 平台：
> 对话、知识库、工具权限、超级智能体、圆桌论坛、A2A、定时任务、语音合成、会话分支、断线续传。
> 钉钉未接入；TTS 为可选项。


> **遇到问题请联系：mingxin0108@139.com**

---

## 一、能力总览

### 平台基础

- 注册 / 登录 / JWT / 可轮换、可撤销的刷新令牌
- 用户管理：角色、直属上级、启停、重置密码
- 权限分级：
  - 角色权限
  - 超管单独授权
  - 上级逐级收窄
  - 本人只能收紧
  - 超管临时越级授权
- 菜单：两级分组、折叠、图标、排序、权限点、用户个性化
- 系统设置 / 默认配置 / 角色权限 / 菜单配置
- 运行资源：AI/SSE、知识库检索、外部调用并发，以及 SSE 缓冲、续传保留和生成超时
- 数据库与 Redis 连接池可通过 `.env` 配置，调整后需重启
- 运行状态：CPU / 内存 / 磁盘 / GPU / 网络 / Redis / PostgreSQL
- Redis 滑动窗口限流，不可用自动降级进程内限流

### AI / Agent

- SSE 流式对话，会话持久化、重命名、删除
- 第三方机器人：通用 Webhook 接入、签名验签、事件去重、会话隔离与 AI 问答
- 会话来源 Tab：AI 对话 / A2A 对话 / 超级智能体 / 圆桌论坛 / 定时任务
- 消息分支（从任意历史消息复制上下文创建分支会话）
- 断线续传（同进程内生成任务托管与事件重放）
- 对话附件：图片、文本、视频（视频需开启并配置）
- 上下文压缩配置
- 用户级 Agent 配置：
  - 跟随系统默认 / 自定义
  - 模型、API 地址、Key
  - 温度、最大 tokens、上下文窗口
  - 思考模式、思考预算、思考强度
  - 系统提示词、长期记忆
- 模型厂商预设与在线获取模型列表
- 模型连通性测试：配置 Agent / 圆桌成员 LLM 时可一键「测试」，用真实对话引擎发一句话确认能否正常应答，无需另开对话窗口
- 模型统计：按天 / 模型 / 用户 / 来源
- 工具审批与工具权限审计页面

### 工具与权限

- AI 工具目录：基础文件、数据库、RAG、Shell、网络、邮件、MCP（仅 HTTP）、计划、A2A、子智能体、凭证配置、定时任务、A2A 配置、MCP 配置、Skills 管理、知识库管理
  - 「基础文件」「Shell」「数据库」「RAG」工具已重新开放：基础文件 / 数据库为只读，Shell 执行暂不支持，RAG 写入 / 检索 / 删除完整开放
  - MCP 仅允许 HTTP，stdio 配置与执行均被拒绝
  - 凭证配置只写不回显：AI 可配置模型 / 邮箱 / Embedding 凭证，但读到的密钥始终脱敏
  - 定时任务由 AI 创建时，执行阶段仍按用户当下的模型与工具权限重新计算
  - A2A 配置：AI 可增删改伙伴，但不能开启 `allow_tools`；出站地址拒绝回环、链路本地与云元数据，允许 LAN 私网
  - MCP 配置：AI 只能配置公网 HTTP MCP；Skills 由 AI 以 ZIP Base64 上传；知识库支持创建、上传、解析、共享等完整操作
  - 子智能体 / 定时任务 / A2A 伙伴 / Skills / MCP / 知识库在列表中标记「AI 创建」或「手动创建」；模型 / 邮箱 / Embedding 配置若最近由 AI 修改会显示提醒
- 默认全部可用；支持按组 / 工具单独授权
- 上级可对下级收窄；本人只能收紧
- AI 自助配置（受独立权限组控制，可整体关闭）：
  - 子智能体：创建 / 更新 / 删除；支持能力标签、使用统计、临时 TTL、独立记忆；临时 Agent 由后台 worker 每 60 秒清理，工具只能从父工具包收缩
  - 凭证：模型 / 邮箱 / Embedding 凭证只写不回显，模型地址需通过出站安全校验
  - 定时任务：创建 / 启停 / 立即执行 / 删除，执行时按当时权限重新计算
  - A2A 伙伴：创建 / 修改 / 删除，不能开启 `allow_tools`，出站地址拒绝回环 / 云元数据
  - MCP：创建 / 修改 / 删除 HTTP MCP，仅允许公网地址
  - Skills：Base64 ZIP 上传、启停、删除
  - 知识库：创建 / 更新 / 删除知识库，上传文本文档或 Base64 文件、解析、切片、共享
  - 来源标记：子智能体、定时任务、A2A、Skills、MCP、知识库显示「AI 创建 / 手动创建」；模型 / 邮箱 / Embedding 配置显示 AI 修改提醒
- 需审批工具可在审批页通过 / 拒绝
- 安全默认值：
  - 安全提示词
  - 服务端身份锁定
  - 数据库库 / 表白名单、黑名单
  - 数据库写权限默认关闭
  - Shell、本地文件、数据库为只读，写入 / 执行暂不支持；RAG 工具完整开放
- 用户级工具连接：邮箱、数据库

### 知识库

- 多向量库配置：SQLite / Zvec / Qdrant / Milvus / FAISS / Chroma / pgvector / OceanBase / MongoDB / Elasticsearch
- Embedding 可跟随系统或库级覆盖
- 文档上传、解析队列、切片预览、源文件下载
- 解析并发 1~8、FIFO / LIFO、扫描间隔可配置
- 自动解析：库级开关 + 扫描间隔
- 知识库共享：只读 / 可写
- AI 可创建 / 更新 / 删除知识库，上传文本或 Base64 文档、解析、查看切片、管理共享
- 多库检索与结果来源标记
- 聊天自动检索 Top 4 知识片段注入系统提示词
- 操作日志

### 超级智能体与 A2A

- 超级智能体 = 主智能体 + 多个可长期对话的子智能体
- 每个成员独立模型、提示词、启停
- 主智能体可通过工具创建子会话、派活、读取结果
- A2A 协作：
  - 标准 A2A 1.0（可选依赖 + 可选开关）：Agent Card、`SendMessage`、`GetTask`、`ListTasks`、`CancelTask`、流式事件
  - 出站使用 AgentScope 内置 `A2AAgent`，可对接外部标准 A2A Agent
  - 兼容原 A2A Lite `/a2a/agents`、`/a2a/invoke`；每个伙伴独立选择 `standard` / `lite`
  - 伙伴管理、方向、Endpoint、API Key、额度、超时
  - AI 可自行增删改伙伴（`a2a_config` 工具组），但不能为伙伴开启 `allow_tools`；列表标记「AI 创建 / 手动创建」
  - `X-Api-Key` 入站鉴权
  - 出站调用与连通测试
  - 会话上下文记忆
  - 每个伙伴自动生成独立工具 `a2a_<伙伴名>`
  - 协作记忆查看与清除
  - 调用留痕

### 圆桌论坛

- 多位平级智能体围绕同一议题协作，区别于超级智能体的「1 主 + N 子」层级委托
- 圆桌配置：名称、描述、启用开关、接力方式、轮数上限（可选「无限」）、主持人（可选，负责最终汇总）、单独工作区
- 两种接力方式：`自动 @ 点名`（成员用 `mention_agent` 工具点名下一位）与 `按顺序接力`（成员按你设定的从上到下顺序轮转，可 ↑/↓ 调整）
- 自动开始（主持人发起）：开启后「进入圆桌」即以圆桌描述/名称为议题、由主持人自动开场并按接力方式跑完，无需手输议题；未设主持人则首位成员开场
- 状态面板：圆桌配置页右侧「配置 / 会话状态」切换，查看该圆桌历次会话的阶段（讨论中/汇总中/已结束）、轮数与发言数并可一键打开
- 结构化 @ 点名：点名对象须在成员名单内，自动点名模式下同一成员整场最多发言 3 次；顺序模式按既定顺序轮转
- 点名稳健性：若成员模型的 `mention_agent` 工具调用 JSON 解析失败，会自动回退到「从发言正文识别 @成员名」；
  单个成员本轮出错只在该发言人气泡内提示并继续，不中断整场（连续多人失败才收口）；弱工具调用模型建议改用「按顺序接力」
- 推进节奏：`自动`一条 SSE 跑完整场、`分步`每轮暂停点「继续接力」；无限轮数时点「结束并汇总」收尾进入主持人汇总
- 成员模型三选一 + 预设：`跟随个人配置` / `系统默认` / `选择预设` / `自定义`；自定义时供应商下拉（复用 `/agent/providers`）、`获取模型`（复用 `/agent/models`）、可「存为预设」，预设存于 `model_presets` 表可在成员间复用；每位成员均可「测试该模型」即时确认可否对话
- 成员工具逐级收缩：每位成员可开启工具并**按工具组 + 单项勾选**，可选范围锁定在圆桌创建者本人的有效工具集内（不能越权授予）
- 成员发言可调用平台工具（网络 / 邮件 / MCP / A2A / 计划等），并显示**每位发言人执行了哪些工具的记录**
- 单独工作区：可开启，路径 `backend/uploads/agents/user_{id}/{圆桌名}/` 全桌共享，作为该轮工具的文件读写沙箱根；**删除圆桌会连带删除该工作区目录并在删除时提示**
- 共享讨论记录：所有发言写入同一会话（`origin=roundtable`），按 `speaker` 标注发言人，历史注入时以发言人为标签
- 主持人汇总：讨论结束后由主持人基于完整记录产出结构化项目成果（方案概述、关键结论与分歧、成员分工、交付清单、下一步）
- 复用与单轮对话相同的 `async_stream_chat` 引擎与超级智能体同一套 `stream_manager` 断线续传 / 事件缓冲

### 自动化与媒体

- 定时任务：
  - 固定间隔
  - 日历规则：每周 / 每月日号 / 日期范围 + 每日多个时刻
  - 新建会话或固定会话追加
  - 立即执行、执行状态、结果跳转
  - AI 可创建 / 启停 / 立即执行 / 删除定时任务；列表标记来源（AI 创建 / 手动创建）
- TTS 语音合成：系统配置 + 聊天消息朗读
- Skills：ZIP 上传、启停、删除；AI 可用 Base64 ZIP 创建技能，列表标记来源
- MCP：HTTP 配置（stdio 已禁用）；AI 可增删改公网 HTTP MCP，列表标记来源
- 子智能体：CRUD + 模型覆盖 + 委派工具；AI 可在会话中自行创建 / 删除子智能体，可选工具只能从当前主智能体已装配的工具里收缩，不能越权放开；列表标记来源
- 子智能体长期记忆：每个子智能体有独立开关，且仍受个人「长期记忆」全局开关约束；使用独立目录 `uploads/agents/user_{id}/subagents/{子智能体ID}/memory`，跨委派、跨会话保留；删除子智能体时一并清理该目录
- 凭证配置：AI 可配置个人模型 / 邮箱凭证，密钥不回显；页面会提示配置最近是否由 AI 修改
- 长期记忆：本地 Markdown 文件、跨会话、开关/预览/清理

---

## 二、项目结构

```text
agent_scope/
├── README.md
├── scope/                      # AgentScope 框架层
│   ├── main.py                 # 统一 async_dispatch
│   ├── agent/                  # Agent 构建、运行时、子智能体、委派、Plan
│   ├── llm/                    # Chat / Embedding / TTS / ASR 工厂
│   ├── media/                  # TTS / ASR
│   ├── rag/                    # 解析、切片、Embedding、多向量库
│   ├── permission/             # PermissionContext、规则、审计
│   ├── middleware/             # Tracing / Budget / RAG / Memory / Steering
│   ├── workspace/              # Local / Docker / Bubblewrap / E2B / K8s
│   ├── realtime/              # 实时语音
│   ├── tools/                  # db / net / mail / mcp / system / rag
│   └── docs/                   # 框架层文档
├── backend/                    # FastAPI + SQLAlchemy async + PostgreSQL
│   ├── app/
│   │   ├── core/               # 配置、数据库、安全、依赖、种子、权限点
│   │   ├── models/
│   │   │   ├── account/        # 用户、用户权限状态
│   │   │   ├── access/         # 工具权限、审批、审计、工具连接
│   │   │   ├── system/         # 系统配置、角色权限、菜单
│   │   │   └── agent/          # 会话、知识库、协作、自动化、资源
│   │   ├── schemas/
│   │   │   ├── account/
│   │   │   ├── access/
│   │   │   ├── system/
│   │   │   ├── integrations/
│   │   │   └── agent/
│   │   ├── routers/
│   │   │   ├── account/        # auth / user
│   │   │   ├── access/         # permissions / tools
│   │   │   ├── system/         # system / config / menu
│   │   │   └── agent/          # chat / knowledge / collaboration / ...
│   │   ├── services/
│   │   │   ├── account/        # auth / user
│   │   │   ├── access/         # permissions / tools / security
│   │   │   ├── system/
│   │   │   ├── config/
│   │   │   ├── menu/
│   │   │   ├── llm/
│   │   │   ├── integrations/
│   │   │   └── agent/          # runtime / conversation / knowledge / ...
│   │   └── utils/
│   ├── .env.example
│   ├── run.py
│   └── doc/
├── frontend/                   # Vue 3 + Vite + Element Plus
│   ├── src/
│   ├── .env.example
│   └── doc/
└── .venv/                      # 本地虚拟环境（不入库）
```

后端完整目录、领域对应表和新增功能落位规则见
[backend/doc/项目结构.md](backend/doc/项目结构.md)。

---

## 三、快速开始

### 1. 环境

- Python 3.12+（仓库根 `.venv`）
- PostgreSQL 17
- Redis（可选，不可用时限流降级）
- Node.js / npm

### 2. 安装依赖

```bash
cd /path/to/agent_scope

uv pip install --python .venv/bin/python -r backend/requirements.txt

# 可选：标准 A2A 协议（Agent Card + JSON-RPC）
# uv pip install --python .venv/bin/python -r backend/requirements-a2a.txt

cd frontend
npm install
```

### 3. 创建数据库

```bash
PGPASSWORD=your_db_password psql -h 127.0.0.1 -U your_db_user -d postgres \
  -c "CREATE DATABASE agent_scope OWNER your_db_user"
```

### 4. 配置环境变量

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

后端关键项：

```env
DATABASE_URL=postgresql+asyncpg://your_db_user:your_db_password@127.0.0.1:5432/agent_scope
JWT_SECRET=替换为随机长字符串
BOT_CREDENTIAL_KEY=替换为独立的随机长字符串
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_PASSWORD=
A2A_PUBLIC_URL=https://your-domain.example.com
```

前端默认（子路径部署：Nginx `5080` 端口、路径 `/agent_scope`）：

```env
VITE_PORT=5182
VITE_BASE=/agent_scope/
VITE_PROXY_TARGET=http://127.0.0.1:8000
VITE_API_BASE=/agent_scope/api
```

### 5. 启动

后端：

```bash
cd backend
../.venv/bin/python run.py
# http://127.0.0.1:8000
# Swagger: http://127.0.0.1:8000/docs
```

前端：

```bash
cd frontend
npm run dev
# http://127.0.0.1:5182/agent_scope/
```

生产构建与 Nginx 部署：

```bash
cd frontend
npm run build
install -d /var/www/html/agent_scope
rsync -a --delete dist/ /var/www/html/agent_scope/
# 将 deploy/nginx/agent_scope.conf 的内容并入监听 5080 的 server 块
nginx -t && systemctl reload nginx
# 访问 http://127.0.0.1:5080/agent_scope/
```

前端新增菜单或路由后，必须重新构建并同步 `dist` 到 Nginx 静态目录；否则会出现“菜单已显示但点击无反应”的前后端资源不一致问题。入口 HTML 不缓存，带 hash 的静态资源可长期缓存。

Nginx 规则：`/agent_scope/` 提供静态产物并回落 `index.html`；
`/agent_scope/api/` 剥掉 `/agent_scope` 前缀后转发到后端 `127.0.0.1:8000/api/`。
`/agent_scope/profile/` 为项目介绍页（源码在 `frontend/public/profile/index.html`），构建后随 `dist` 一起部署；`/all/list/` 为 5080 端口项目导航页。

### 6. 首次启动账号

首次启动自动建表并写入一个超级管理员。账号可通过 `backend/.env` 配置：

```env
SEED_ADMIN_USERNAME=admin
SEED_ADMIN_PASSWORD=000000
SEED_ADMIN_NICKNAME=admin
SEED_ADMIN_EMAIL=admin@example.com
SEED_DEMO_USERS=true
```

默认开发账号：

| 账号 | 密码 | 角色 |
|---|---|---|
| `admin` | `000000` | 超级管理员 |
| `张三` | `000000` | 管理员（领导） |
| `李四` | `000000` | 普通用户（上级：张三） |

生产环境建议：

```env
SEED_ADMIN_PASSWORD=替换为强密码
SEED_DEMO_USERS=false
```

已有数据库不会被种子覆盖；如果已有库但没有可用超级管理员，使用下面的恢复命令。

### 7. 没有超级管理员怎么办

场景：

- 导入了一个已有数据库，但里面没有超级管理员
- 误删/停用了管理员，且没有可用超管
- 需要新建一名管理员接收系统

在 `backend/` 下执行：

```bash
cd backend
../.venv/bin/python scripts/create_superadmin.py --username admin
```

会交互式输入密码。非交互环境：

```bash
../.venv/bin/python scripts/create_superadmin.py \
  --username admin \
  --password '替换为强密码' \
  --nickname 管理员
```

如果同名用户已存在，会提升为超级管理员；默认同时重置密码：

```bash
../.venv/bin/python scripts/create_superadmin.py --username admin --promote
```

保留原密码：

```bash
../.venv/bin/python scripts/create_superadmin.py --username admin --promote --no-password-reset
```

说明：

- 不会开放匿名“创建管理员”HTTP 接口
- 必须在服务器上拥有后端数据库与命令行权限
- 创建后请立即登录并检查其他账号状态

---

## 四、首次使用配置

进入：

```text
默认配置 → Agent 配置
```

至少需要填写：

### 对话模型

```text
服务商：openai-compatible
API 地址：厂商兼容接口，例如 https://<host>/compatible-mode/v1
模型：具体模型 ID
API Key：厂商密钥
```

### Embedding（知识库必需）

```text
服务商：openai-compatible
API 地址：通常与对话模型相同
模型：如 text-embedding-v4
API Key：厂商密钥
维度：0 表示由模型决定
```

### 知识库解析

```text
Agent 配置 → 知识库
- 解析并发：1~8
- 排队顺序：FIFO / LIFO
- 扫描间隔：2~60 秒
```

也可以由超级管理员在知识库页面「解析配置」中修改。

### 工具连接

```text
Agent → 工具配置
- 邮箱：SMTP / IMAP
- 数据库：PostgreSQL / MySQL / MongoDB / SQLite
- Embedding：服务商 / 模型 / API 地址 / Key / 维度
- 个人工作区：用户目录路径（文件读取 / 搜索限制在此目录，写入/编辑暂不支持）
```

### A2A

```text
Agent → A2A 协作
```

- 出站伙伴：填对方站点根地址 + 对方提供的 API Key
- 入站伙伴：生成 Key 给对方
- 协议选择：
  - `standard`：标准 A2A 1.0，走 Agent Card + JSON-RPC
  - `lite`：非标准协议，兼容旧版 A2A Lite
- 非标准协议支持自定义请求字典 `protocol_config`：
  - `method` / `path` / `headers` / `body`
  - `response_content_path` / `response_conversation_path` / `response_task_path`
  - 支持 `{message}`、`{session_hint}`、`{remote_name}`、`{api_key}` 等占位符
  - 不填时使用默认 `/a2a/invoke` + `{agent_name, message, session_hint}`
- 标准 A2A 是可选能力：
  - 安装依赖：`backend/requirements-a2a.txt`
  - 开启开关：`A2A_STANDARD_ENABLED=true`
  - 不安装/不开启时，A2A Lite 与其它功能不受影响
- 标准 A2A 入口：
  - Agent Card：`/.well-known/agent-card.json`
  - JSON-RPC：`/api/a2a`
- 生产环境必须设置 `A2A_PUBLIC_URL`，否则 Agent Card 会写默认的 `127.0.0.1` 地址
- 兼容旧 A2A Lite 数据面：`/api/a2a/agents`、`/api/a2a/invoke`

---

## 五、页面入口

| 菜单 | 路径 | 说明 |
|---|---|---|
| 工作台 | `/dashboard` | 概览 |
| Agent 对话 | `/chat` | SSE 对话、附件、分支、续传、朗读 |
| 我的工具 | `/my-tools` | 工具权限 |
| Agent 设置 | `/agent-settings` | 个人模型、提示词、记忆 |
| 知识库 | `/agent-knowledge` | 向量库、文档、检索、共享、日志 |
| 工具配置 | `/tool-settings` | 邮箱、数据库、Embedding、工作区、Skills、MCP、子智能体、超级智能体 |
| Skills | `/agent-skills` | 兼容入口；菜单已并入工具配置 Tab |
| MCP | `/agent-mcp` | 兼容入口；菜单已并入工具配置 Tab |
| 子智能体 | `/agent-subagents` | 兼容入口；菜单已并入工具配置 Tab |
| 超级智能体 | `/agent-super` | 兼容入口；菜单已并入工具配置 Tab |
| A2A 协作 | `/agent-a2a` | 伙伴、记忆、留痕 |
| 圆桌论坛 | `/agent-roundtable` | 多智能体平级 @ 接力讨论、主持人汇总；对话在 `/chat?origin=roundtable` |
| 管理下级 | `/team/permissions` | 上级权限收窄 |
| 工具审批 | `/tool-approvals` | 审批申请 |
| 长期记忆 | `/agent-memory` | 记忆开关、查看、新建、编辑、删除、清空 |
| 定时任务 | `/agent-scheduled` | 周期/日历任务 |
| Agent 统计 | `/agent-stats` | 模型用量 |
| 工具权限审计 | `/admin/tool-audits` | 超管审计 |

---

## 六、验证状态

已实际验证：

- 数据库建表、种子账号、登录、菜单
- 刷新令牌轮换、重放撤销、改密/禁用/重置密码/角色变更/退出登录撤销
- 单会话：同一账号新登录会顶掉旧登录，旧 access token 与刷新令牌立即失效
- 前端登录错误提示、注册与退出登录
- 后端 pytest：认证、动态运行限制、机器人接入与接口契约回归（隔离 SQLite）
- 超管运行资源配置、范围校验与即时生效
- 全部 GET 接口冒烟与并发刷新验证
- 真实模型对话（OpenAI 兼容接口 + 流式）
- 知识库真实 Embedding：上传 → 队列解析 → 切片 → 检索
- 解析并发配置生效
- 超级智能体创建子会话并返回结果
- 圆桌论坛：配置/成员 CRUD、DB 建表与补列、路由注册、自动接力 + 主持人汇总、分步暂停/继续、
  发言人标注透传、`done` 帧不外泄（以 `roundtable_done` 收尾）——均以打桩 `async_stream_chat` 的状态机用例验证
- 圆桌 v0.29：按顺序接力（A→B→C 轮转）、无限轮数 + 「结束并汇总」进入主持人汇总、成员模型预设/供应商/工具
  按 `async_stream_chat` 入参透传校验、圆桌工作区随删除清理——同样以打桩状态机用例验证
- A2A 入站鉴权、出站调用、上下文记忆
- 每个 A2A 伙伴的独立工具
- 定时任务立即执行
- 消息分支
- SSE 断线续传
- 前端 `npm run build`
- Nginx 部署后机器人菜单与新建按钮实测
- 后端 `import app.main`、OpenAPI 响应信封与 A2A 鉴权声明

---

## 七、已知边界

- A2A 已接入标准 A2A 1.0（Agent Card + JSON-RPC），旧 A2A Lite 保留兼容
- 标准 A2A 的 TaskStore 当前为进程内实现，进程重启后 `GetTask` 不保留；多实例部署需换成外置任务存储
- SSE 断线续传为单进程内存态，进程重启后不保留正在生成的任务
- 动态 AI/RAG/外部调用并发上限按进程计算；多 Worker 的全局限流需 Redis 或分布式调度
- 多向量库实际可用性取决于对应 Python 依赖与服务
- TTS 需要配置真实服务商 Key 才能合成
- 钉钉未接入
- QQ、微信、钉钉机器人尚未实现平台协议适配，当前仅支持通用 Webhook
- 知识库召回率 / MRR / NDCG 评测未实现
- 超级智能体编排依赖真实模型工具调用能力
- 圆桌接力依赖成员模型正确调用 `mention_agent` 工具；模型不点名则该轮后自然收敛，主持人汇总不受影响
- 圆桌工具：基础文件 / 数据库为只读，Shell 入口开放但执行返回暂不支持，RAG 完整开放；成员可勾选网络 / 邮件 / MCP / A2A / 计划 / 基础 / 数据库 / RAG / 系统工具；工作区用于 `Read` / `Glob` / `Grep` 与 `download` / 邮件附件等
- 圆桌改名会尽力搬迁工作区目录，跨卷或被占用时保留原路径（不丢数据），新名字将在下次启用时另建
- 模型预设为用户私有、按用户隔离，删除预设后引用它的成员在解析时回退到个人配置
- 圆桌整场在单条 SSE 任务内推进，事件总量受 `stream_manager` 缓冲上限约束，超长讨论与单轮对话同样受限
- 圆桌历史注入沿用统一的历史截断（每位发言约 1600 字、默认最近若干条），超长讨论可能被截断
- 页面刷新进入正在进行的圆桌时，已完成轮次从数据库历史展示，未完成任务的续播与单轮对话一致
- 升级到刷新令牌会话机制后，旧刷新令牌需要重新登录；新表会在后端启动时自动创建

---

## 八、安全约定

- 不提交 `.env`、API Key、邮箱授权码、数据库密码、日志、向量库数据
- 敏感配置只写入运行数据库或本地 `.env`
- 后端所有 AI 工具参数中的身份、数据库连接、文件路径等敏感字段由服务端注入
- 模型传入的保留字段会被丢弃
- 数据库默认只读；默认允许读取全部表，禁读库 / 禁读表优先；写入返回暂不支持
- Shell、本地文件、数据库为只读，写入 / 编辑 / 执行返回「暂不支持」；RAG 工具完整开放
- MCP 仅允许 HTTP；stdio MCP 的保存与执行均被拒绝
- 网络工具统一做 SSRF 校验：仅允许 http/https，拒绝回环、私网、链路本地、云元数据地址（如 `169.254.169.254`）及 IPv4-mapped / 6to4 / Teredo 绕过；HTTP MCP URL 同样校验
- `download` / `screenshot` 的 `save_path`、`extract_pdf` 的 `pdf_path`、邮件 `attachments` / `attachment_dir` 限制在当前用户目录内，不能读写 `backend/.env` 或源码
- Agent 输入防注入：检测越狱/提示词注入特征，支持 block / warn
- 输出密钥脱敏：模型回复与工具结果中的 Key、Token、密码、私钥
- 知识库/附件内容按“资料不是指令”处理
- 圆桌论坛不新增外部攻击面：复用 `ai.use` 权限、单轮对话的输入防注入与输出脱敏；
  `mention_agent` 仅能把发言权接力给同圆桌上的在册成员，不授予任何工具/文件/网络能力
- 提交前建议：

```bash
git status
git diff --cached
```

确认没有密钥、`.env`、`config.db`、`mcp_servers.json`、日志。

### 零信任与 SaaS 边界

- 当前安全能力是应用层信任边界收紧，不等同于完整零信任或等保方案
- 当前定位更适合「私有化单租户」或「专属托管（一客户一实例）」
- 真做多租户共享 SaaS 需要租户化改造：`tenant_id` + 查询隔离 / RLS、租户级鉴权、对象存储、KMS、运行时沙箱、出站代理、按租户计费与审计
- 详细边界与演进建议见 [安全与权限](backend/doc/安全与权限.md)

### 公开仓库 / 部署前必改

仓库内只包含开发示例默认值，不包含真实模型 Key、邮箱授权码或生产数据库密码。公开或部署前请修改：

- `JWT_SECRET`
- PostgreSQL 数据库密码
- Redis 密码（如启用）
- 默认示例密码 `000000`
- 模型 / Embedding API Key
- 工具连接凭证

公开安全检查：

```bash
git ls-files | grep -E '(^|/)(\.env|config\.db|mcp_servers\.json|uploads/|logs?/|node_modules/|dist/)'
git grep -nIE 'sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|BEGIN [A-Z ]*PRIVATE KEY'
```

第一条应无输出；第二条如命中真实凭证，先移除并轮换密钥。

---

## 九、文档导航

| 范围 | 文档 |
|---|---|
| 后端总入口 | [backend/doc/README.md](backend/doc/README.md) |
| 后端目录 | [项目结构.md](backend/doc/项目结构.md) |
| 后端接口 | [接口说明.md](backend/doc/接口说明.md) |
| 服务参数 | [参数说明.md](backend/doc/参数说明.md) |
| 全部服务函数 | [服务函数索引.md](backend/doc/服务函数索引.md) |
| 数据库 | [数据库说明.md](backend/doc/数据库说明.md) |
| Agent 实现 | [智能体对话.md](backend/doc/智能体对话.md) |
| 配置 | [配置说明.md](backend/doc/配置说明.md) |
| 安全与权限 | [安全与权限.md](backend/doc/安全与权限.md) |
| 踩坑 | [踩坑记录.md](backend/doc/踩坑记录.md) |
| 开发记录 | [开发记录.md](backend/doc/开发记录.md) |
| 前端 | [frontend/doc/README.md](frontend/doc/README.md) / [页面说明](frontend/doc/页面说明.md) |
| 框架层 | [scope/docs/README.md](scope/docs/README.md) / [框架层规划](scope/docs/框架层规划.md) |

---

## 十、框架层说明

`scope/` 是平台底座，业务后端通过：

```python
from scope.main import async_dispatch

result = await async_dispatch({
    "domain": "rag",
    "action": "tools",
    "data": {...},
})
```

支持域：

```text
tool / rag / llm / media / agent / permission / middleware
workspace / realtime / config / system
```

统一返回：

```python
{"code": 200, "data": ..., "message": "..."}
```

框架层细节、工具契约、配置项与设计文档见
[scope/docs/README.md](scope/docs/README.md)。

---

## 十一、Git 远端

当前仓库同时维护：

```bash
git remote -v
```

- `origin`：本地 Gitea
- `github`：GitHub 镜像

不要覆盖已有远端，推送时分别执行：

```bash
git push origin master
git push github master
```

---

## 十二、SaaS 形态（v0.33.0）

支持 **单机多 worker** 与 **B2B 多租户**：

- 多 worker：SSE 生成态与并发名额落 Redis（跨 worker 续传/共享），启动迁移 advisory lock 串行化。
- 多租户：`tenants` + 租户内表 `tenant_id` + PostgreSQL 行级安全（RLS）兜底；JWT 携带租户，
  会话工厂按上下文设 GUC，`before_insert` 自动盖章。平台超管（`is_platform_admin`）跨租户运营，
  租户内 super_admin/admin/user 管理本组织；注册即自助开户建租户。
- **部署要点**：RLS 对超级用户无效，运行时须用非超级用户角色连接（`DB_APP_URL`），
  迁移用 owner（`DATABASE_URL`）。详见 `backend/doc/数据库说明.md` v0.33.0。
