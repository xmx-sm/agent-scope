"""AI 工具目录（用户 AI 工具权限的单一真相源）。"""

TOOL_GROUPS: list[dict] = [
    {
        "name": "basic",
        "label": "基础工具",
        "description": "读取、搜索文件；写入/编辑暂不支持",
        "tools": [
            {"name": "Read", "label": "读取文件", "description": "读取本地文件内容"},
            {"name": "Write", "label": "写入文件", "description": "创建或覆盖文件（暂不支持）"},
            {"name": "Edit", "label": "编辑文件", "description": "按片段修改文件（暂不支持）"},
            {"name": "Glob", "label": "文件匹配", "description": "按通配符查找文件"},
            {"name": "Grep", "label": "内容搜索", "description": "按正则搜索文件内容"},
        ],
    },
    {
        "name": "db",
        "label": "数据库工具",
        "description": "只读查询 PostgreSQL / MySQL / MongoDB / SQLite；写入暂不支持",
        "tools": [
            {"name": "async_db_tools", "label": "数据库查询", "description": "列库、表结构、只读查询"},
            {"name": "async_db_write_tools", "label": "数据库写入", "description": "插入、更新、删除（暂不支持）"},
        ],
    },
    {
        "name": "net",
        "label": "网络工具",
        "description": "HTTP 请求、下载、网页抓取与截图",
        "tools": [
            {"name": "async_req_tools", "label": "HTTP / 下载", "description": "请求、天气、下载"},
            {"name": "async_crawl_tools", "label": "网页抓取", "description": "浏览器渲染、截图、PDF"},
        ],
    },
    {
        "name": "mail",
        "label": "邮件工具",
        "description": "收发邮件、附件与搜索",
        "tools": [
            {"name": "async_email_tools", "label": "邮件收发", "description": "发信、收信、查找"},
        ],
    },
    {
        "name": "mcp",
        "label": "MCP 工具",
        "description": "外部 MCP 服务",
        "tools": [
            {"name": "async_mcp_tools", "label": "MCP 客户端", "description": "连接外部 MCP 服务"},
        ],
    },
    {
        "name": "sys",
        "label": "系统工具",
        "description": "Shell 命令执行（暂不支持，调用会返回提示）",
        "tools": [
            {"name": "async_sys_tools", "label": "Shell 命令", "description": "执行系统命令（暂不支持）"},
        ],
    },
    {
        "name": "plan",
        "label": "计划模式",
        "description": "结构化任务清单：拆解、追踪与依赖管理",
        "tools": [
            {"name": "TaskCreate", "label": "创建任务", "description": "拆解并创建任务"},
            {"name": "TaskGet", "label": "查看任务", "description": "查看任务详情"},
            {"name": "TaskList", "label": "任务列表", "description": "查看任务队列与阻塞"},
            {"name": "TaskUpdate", "label": "更新任务", "description": "更新状态与依赖"},
        ],
    },
    {
        "name": "a2a",
        "label": "A2A 协作",
        "description": "调用已配置的局域网伙伴智能体",
        "tools": [
            {"name": "async_a2a_tools", "label": "伙伴调用", "description": "列出/调用 A2A 伙伴"},
        ],
    },
    {
        "name": "subagent",
        "label": "子智能体",
        "description": "让 AI 自行创建 / 删除子智能体；可用工具只能收缩",
        "tools": [
            {"name": "subagent_create", "label": "创建子智能体", "description": "创建或更新子智能体"},
            {"name": "subagent_delete", "label": "删除子智能体", "description": "删除已创建的子智能体"},
        ],
    },
    {
        "name": "credential",
        "label": "凭证配置",
        "description": "让 AI 配置个人模型 / 邮箱凭证；只写不回显明文",
        "tools": [
            {"name": "credential_view", "label": "查看凭证", "description": "查看脱敏后的凭证配置"},
            {"name": "credential_model", "label": "配置模型", "description": "配置个人对话模型与 API Key"},
            {"name": "credential_email", "label": "配置邮箱", "description": "配置个人 SMTP / IMAP 凭证"},
            {"name": "credential_embedding", "label": "配置 Embedding", "description": "配置个人 Embedding 凭证"},
            {"name": "credential_reset", "label": "重置凭证", "description": "恢复凭证为系统默认"},
        ],
    },
    {
        "name": "automation",
        "label": "定时任务",
        "description": "让 AI 创建、启停、执行、删除定时任务",
        "tools": [
            {"name": "automation_list", "label": "任务列表", "description": "列出定时任务"},
            {"name": "automation_create", "label": "创建任务", "description": "创建或更新定时任务"},
            {"name": "automation_toggle", "label": "启停任务", "description": "启用或停用定时任务"},
            {"name": "automation_run", "label": "立即执行", "description": "立即执行一次定时任务"},
            {"name": "automation_delete", "label": "删除任务", "description": "删除定时任务"},
        ],
    },
    {
        "name": "a2a_config",
        "label": "A2A 配置",
        "description": "让 AI 配置 A2A 伙伴；不能为伙伴开启工具执行",
        "tools": [
            {"name": "a2a_peer_list", "label": "伙伴列表", "description": "列出 A2A 伙伴"},
            {"name": "a2a_peer_save", "label": "保存伙伴", "description": "创建或更新 A2A 伙伴"},
            {"name": "a2a_peer_delete", "label": "删除伙伴", "description": "删除 A2A 伙伴"},
        ],
    },
    {
        "name": "mcp_config",
        "label": "MCP 配置",
        "description": "让 AI 配置 HTTP MCP 服务；仅允许公网地址",
        "tools": [
            {"name": "mcp_list", "label": "服务列表", "description": "列出 MCP 服务"},
            {"name": "mcp_save", "label": "保存服务", "description": "创建或更新 HTTP MCP 服务"},
            {"name": "mcp_delete", "label": "删除服务", "description": "删除 MCP 服务"},
        ],
    },
    {
        "name": "skill_config",
        "label": "Skills 管理",
        "description": "让 AI 上传、启停、删除 Skills",
        "tools": [
            {"name": "skill_list", "label": "技能列表", "description": "列出 Skills"},
            {"name": "skill_create", "label": "上传技能", "description": "用 ZIP 创建 Skill"},
            {"name": "skill_toggle", "label": "启停技能", "description": "启用或停用 Skill"},
            {"name": "skill_delete", "label": "删除技能", "description": "删除 Skill"},
        ],
    },
    {
        "name": "knowledge",
        "label": "知识库管理",
        "description": "让 AI 管理知识库、文档与共享",
        "tools": [
            {"name": "knowledge_library", "label": "知识库", "description": "列表 / 创建 / 更新 / 删除"},
            {"name": "knowledge_document", "label": "文档", "description": "列表 / 上传 / 解析 / 删除 / 切片"},
            {"name": "knowledge_share", "label": "共享", "description": "共享列表 / 添加 / 移除"},
        ],
    },
    {
        "name": "rag",
        "label": "知识库工具",
        "description": "知识库检索（写入/删除暂不支持）",
        "tools": [
            {"name": "async_rag_tools", "label": "RAG 检索", "description": "检索知识库；写入/删除暂不支持"},
        ],
    },
]

GROUP_MAP = {group["name"]: group for group in TOOL_GROUPS}


def all_items() -> list[dict]:
    return [
        {"group": group["name"], "tool": tool["name"]}
        for group in TOOL_GROUPS
        for tool in group["tools"]
    ]


def is_valid(group: str, tool: str = "") -> bool:
    if group not in GROUP_MAP:
        return False
    if not tool:
        return True
    return any(item["name"] == tool for item in GROUP_MAP[group]["tools"])
