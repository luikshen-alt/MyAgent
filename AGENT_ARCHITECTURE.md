# Agent 架构定义文档

> **用途**: 定义整个 Personal PC Remote Control Agent 的模块划分、职责边界、文件清单。
> 每次增加或修改功能时，**必须参照此文档**定位代码应放入哪个模块。

---

## 一、目录总览与职责

```
MyAgent/
│
├── run.py                              # [入口] 启动脚本
├── .env / .env.example                 # [密钥] API Key 模板
├── requirements.txt                    # [依赖] 80 个包
├── Makefile                            # [工具] make dev/stop/clean/eval
├── CLAUDE.md                           # [AI] Agent 路由文档
├── AGENT_ARCHITECTURE.md               # [架构] 本文档
│
├── constitution/                       # [宪法] 不可被 AI 修改的最高规则
│
├── backend/                            # [后端] 严格分层架构
│   ├── core/                           #   抽象接口 (BaseAgent, ToolInterface)
│   │   ├── agent/
│   │   ├── executor/
│   │   └── memory/
│   ├── infrastructure/                 #   外部适配器
│   │   ├── llm/       (DeepSeekAdapter)
│   │   └── mcp/       (MCP 工具注册)
│   ├── domains/                        #   业务领域
│   │   ├── task_execution/  (PCAgent)
│   │   ├── conversation/    (三层记忆)
│   │   ├── contacts/        (通讯录)
│   │   └── workflows/       (工作流引擎)
│   ├── interfaces/rest/               #   REST API + SPA 前端
│   ├── guardrails/                     #   安全护栏 (永不关闭)
│   ├── config/                         #   配置 + 提示词 + 工具注册
│   └── observability/                  #   日志/追踪/Token 统计
│
├── tools/                              # [工具] 37 个 (MCP 兼容, tools.yaml 注册)
│   ├── command_executor/
│   ├── email_sender/
│   ├── file_search/
│   ├── screen_capture/
│   ├── contact_manager/
│   ├── workflow_manager/
│   ├── web_interaction/
│   └── web_search/
│
├── evaluation/                         # [评测] Golden Dataset
│   └── datasets/
├── skills/                             # [技能] 工作流模板 YAML
├── storage/                            # [数据] JSON 持久化
├── tests/                              # [测试]
├── docs/                               # [文档]
├── deployment/envs/                    # [部署] .env 模板
└── scripts/                            # [脚本]
```

---

## 二、逐模块详细说明

### 2.1 `constitution/` — 宪法层

**定位**: 最高行为准则，AI 助手永远不应修改此目录的内容。

| 文件 | 作用 | 谁读 |
|------|------|------|
| `human-readable.md` | 核心使命、绝对禁令、设计原则、协作边界、技术栈约束 | 人 + AI |
| `machine-enforceable.yaml` | 可被代码加载的安全规则（危险命令正则、脱敏模式、运行时约束值） | 护栏模块 |

**与代码的关系**: `backend/guardrails/constitutional.py` 在启动时加载 `machine-enforceable.yaml`，在每次请求的输入/输出阶段强制执行。

---

### 2.2 `backend/core/` — 抽象接口层

**定位**: 只定义接口（抽象类、数据类），**绝不包含具体实现**。所有其他层依赖此层的抽象。

```
backend/core/
├── __init__.py
├── agent/
│   ├── __init__.py          # 导出 BaseAgent, AgentState, AgentStatus
│   └── base.py              # BaseAgent(ABC), AgentState(data class), AgentStatus(Enum)
├── executor/
│   ├── __init__.py          # 导出 ToolInterface, ToolResult, BaseExecutor
│   └── base.py              # ToolInterface(ABC), ToolResult(data class), BaseExecutor(ABC)
├── planner/
│   └── __init__.py          # 预留：规划器接口（未来扩展）
└── memory/
    └── __init__.py          # 预留：记忆接口（未来扩展）
```

**关键类**:
- `BaseAgent` — 所有 Agent 的抽象基类，定义 `run(instruction) -> str` 和 `reset()`
- `ToolInterface` — 所有工具的抽象接口，定义 `get_name()`, `get_description()`, `execute(**kwargs) -> ToolResult`
- `ToolResult` — 工具执行结果数据类 `{success, output, error, metadata}`

---

### 2.3 `backend/infrastructure/` — 基础设施层

**定位**: 对接外部系统（LLM、数据库、消息队列等），实现 `core/` 定义的接口。

```
backend/infrastructure/
├── __init__.py
├── llm/
│   ├── __init__.py              # 导出 DeepSeekAdapter, create_deepseek_model
│   └── deepseek_adapter.py      # DeepSeek API 适配器（封装 ChatOpenAI）
├── vector_store/                 # 预留：向量数据库适配器
├── message_queue/                # 预留：消息队列适配器
└── sandbox/                      # 预留：代码沙箱适配器
```

**关键类**:
- `DeepSeekAdapter` — 封装 DeepSeek API Key、模型名、温度等参数，`create_chat_model() -> ChatOpenAI`

---

### 2.4 `backend/domains/` — 业务领域层

**定位**: Agent 的核心业务逻辑。依赖 `core/` 抽象 + `infrastructure/` 实现。

```
backend/domains/
├── __init__.py
├── task_execution/
│   ├── __init__.py          # 导出 PCAgent, create_pc_agent
│   └── pc_agent.py          # ★ PC Agent 完整实现（LangGraph Agent 组装）
├── conversation/
│   ├── __init__.py          # 导出 ConversationManager
│   └── manager.py           # 对话会话管理（未来扩展多轮记忆）
└── knowledge/
    └── __init__.py          # 预留：RAG 检索增强生成
```

**关键类**:
- `PCAgent(BaseAgent)` — **这是整个智能体的核心**，组合了 LLM、工具、系统提示词、安全护栏
  - `__init__()`: 从 `Settings` 加载配置，创建 `DeepSeekAdapter`，初始化 `InputFilter` / `OutputFilter`
  - `run(instruction) -> str`: 输入过滤 → LangGraph Agent 推理 → 工具调用循环 → 输出脱敏
  - `_get_graph()`: 懒加载创建 `create_agent(model, tools, system_prompt)` 图

---

### 2.5 `backend/guardrails/` — 安全护栏层

**定位**: 横切安全关注点，在请求入口和响应出口两个位置强制执行。**永远不可被绕过**。

```
backend/guardrails/
├── __init__.py              # 导出 InputFilter, OutputFilter, ConstitutionalGuard
├── constitutional.py        # ★ 宪法执行器：加载 machine-enforceable.yaml，提供 check_input() / check_output()
├── input_filter.py          # 输入过滤器：危险指令拦截、注入检测、长度限制
└── output_filter.py         # 输出过滤器：API Key 脱敏、敏感信息隐藏、长度截断
```

**关键类**:
- `ConstitutionalGuard` — 单例，加载 YAML 规则，`check_input(text) -> RuleVerdict`，`check_output(text) -> RuleVerdict`
- `InputFilter` — 包装 `ConstitutionalGuard.check_input()` + 空值/长度检查
- `OutputFilter` — 包装 `ConstitutionalGuard.check_output()` + 长度截断

---

### 2.6 `backend/interfaces/` — 对外接口层

**定位**: 对外暴露 API。**零业务逻辑**，仅做请求转发和响应格式化。

```
backend/interfaces/
├── __init__.py
├── rest/
│   ├── __init__.py              # 导出 create_app
│   ├── server.py                # ★ FastAPI 应用工厂 + 内嵌 SPA HTML + 启动逻辑
│   ├── chat_controller.py       # ★ Chat API 控制器
│   └── contact_controller.py    # ★ 通讯录 API 控制器（7 个端点）
├── websocket/
│   └── __init__.py              # 预留：WebSocket 端点
└── auth/
    ├── __init__.py
    ├── middleware/               # 预留：认证中间件
    └── rbac/                     # 预留：角色权限
```

**当前 API 端点（12 个）**:

| Method | Path | Controller | 说明 |
|--------|------|-----------|------|
| GET | `/` | server | 内嵌 SPA 前端 |
| GET | `/api/health` | chat | 健康检查 |
| POST | `/api/chat` | chat | 发送消息给 Agent |
| POST | `/api/reset` | chat | 重置会话 |
| POST | `/api/cancel` | chat | 取消后台进程 |
| GET | `/api/processes` | chat | 列出后台进程 |
| POST | `/api/contacts` | contact | 创建联系人 |
| GET | `/api/contacts` | contact | 列表/搜索联系人 |
| GET | `/api/contacts/{id}` | contact | 获取联系人详情 |
| PUT | `/api/contacts/{id}` | contact | 更新联系人 |
| DELETE | `/api/contacts/{id}` | contact | 删除联系人 |
| GET | `/api/groups` | contact | 列出所有分组 |
| GET | `/api/groups/{name}/members` | contact | 获取分组成员 |

**添加新 API 端点的规则**：
1. 在 `backend/interfaces/rest/` 新建或扩展 controller
2. 在 `server.py` 的 `create_app()` 中注册路由
3. 遵循统一响应信封：`{"success": bool, "..."}`
4. 控制器函数零业务逻辑 — 直接委托给 `domains/` 层

---

#### 2.6.1 内嵌 SPA 前端架构（核心规范）

当前前端以 **单个 HTML 字符串 `WEB_UI_HTML`** 的形式内嵌在 `server.py` 中。
这是一个 **多视图 SPA**（Single Page Application），零外部依赖，纯 HTML/CSS/JS。

**地基原则（Day 1 就应该具备的四个抽象）**:

| 抽象 | 实现 | 作用 |
|------|------|------|
| **视图容器** | 每个页面一个 `<div class="view">` | 隔离不同页面，DOM 隐藏/显示切换 |
| **导航注册表** | JS 对象 `VIEWS` | 添加新页面只需加一行注册 |
| **状态管理** | `AppState` 对象 + `localStorage` | 所有数据存 JS 对象，不依赖 DOM |
| **模态复用** | `#modalContainer` / 公共弹窗 | 所有弹窗复用一个容器，动态填充内容 |

**多视图 SPA 结构（现已实现）**:
```
WEB_UI_HTML
├── #view-chat      (对话视图)
├── #view-contacts  (通讯录视图)
├── #view-settings  (设置视图)
├── 公共模态框       (contactEditor / deleteConfirm)
├── 底部 Tab 导航    (tab-bar)
└── <script>
    ├── AppState         # 中心化状态管理
    ├── VIEWS 注册表     # 视图切换引擎
    ├── 对话功能区       # sendMessage / addMsg / cancelOperation
    ├── 通讯录功能区     # loadContacts / saveContact / renderContactList
    └── 设置功能区       # clearChat / resetSession
```

**添加新视图的流程（纯增量，不需要重构任何已有代码）**:
1. 在 HTML 中添加 `<div id="view-xxx" class="view">` 容器
2. 在 `VIEWS` 注册表中加一行：`xxx: { id: 'view-xxx', tabId: 'tab-xxx' }`
3. 在 Tab 栏添加一个 `<button>` 关联到新视图
4. 在 `<script>` 中添加该视图的 JS 函数

**前端状态管理规范**:
- `AppState` 对象是唯一数据源，所有修改通过 `AppState.addMessage()` 等方法
- 每次修改后调用 `AppState._save()` 持久化到 `localStorage`
- 页面初始化时调用 `AppState._load()` + `restoreChatMessages()` 恢复状态
- DOM 是状态的**渲染结果**而非存储 — 消息同时存在 `AppState.messages` 和 DOM 中

**CSS 规范**:
- 移动端优先（用户通过手机访问）
- 所有交互使用 `:active` 伪类，不使用 `:hover`
- 触控目标最小 44x44px
- 字体 16px 防止 iOS 自动缩放
- 底部 Tab 栏使用 `env(safe-area-inset-bottom)` 适配刘海屏

---

### 2.6.2 为什么前端地基必须在第一天就搭好

**后端地基（✅ 本项目做到了）**:
```
新增 domains/contacts/ → 新建包 → 注册 → 完成。不影响任何已有代码。
新增 tools/xxx/        → 新建目录 → 注册 → 完成。不影响任何已有代码。
```

**前端地基（❌ 本项目曾缺失，现已修复）**:
```
v1.0: 所有 HTML/CSS/JS 平铺在一个页面，没有视图容器、没有状态管理
v2.0: 要加通讯录 → 不得不先给聊天界面套上容器、加导航系统、加状态管理
v2.1: 地基修复后，再加新页面只需上述 4 步纯增量操作
```

> **教训**: 搭框架时，后端和前端用同样的思维 — **抽象先行、容器先行、注册制先行**。
> 哪怕第一版只有一个页面，也要写成"随时可以加第二个"的样子。
> 否则每加一个新功能就需要"重构"，而不是"添加"。

---

### 2.7 `backend/config/` — 配置中心

**定位**: 所有可调参数与提示词模板的统一管理。

```
backend/config/
├── __init__.py              # 导出 Settings
├── settings.py              # ★ Settings 单例：统一加载 .env + YAML 配置
├── models.yaml              # LLM 模型参数（temperature, max_tokens, fallback）
├── tools.yaml               # ★ 工具注册表（工具名、模块路径、启用/禁用开关）
└── agent_profiles/
    └── pc_agent.yaml        # ★ System Prompt 模板 + 行为约束
```

**关键类**:
- `Settings` — 单例，`_load_env()` 读 `.env`，`_load_yaml_configs()` 读 YAML，持有 `LLMConfig`, `SMTPConfig`, `SecurityConfig`, `ServerConfig`

**添加新工具时**：在 `tools.yaml` 中注册：
```yaml
tools:
  - name: my_new_tool
    module: tools.my_new_tool.tool
    class: MyNewTool
    enabled: true
```

---

### 2.8 `tools/` — 独立工具箱

**定位**: Agent 可调用的每个外部工具，**一个工具一个子目录**，完全独立、可插拔。

```
tools/
├── __init__.py
├── command_executor/
│   ├── __init__.py          # 导出 SystemCommandTool, CommandSafetyChecker
│   ├── tool.py              # ★ SystemCommandTool(ToolInterface) + LangChain @tool 函数
│   └── safety.py            # CommandSafetyChecker：危险命令模式检查
├── email_sender/
│   ├── __init__.py          # 导出 EmailSenderTool
│   └── tool.py              # ★ EmailSenderTool(ToolInterface) + LangChain @tool 函数
├── file_search/
│   ├── __init__.py          # 导出 FileSearchTool, search_files
│   └── tool.py              # ★ FileSearchTool(ToolInterface) + LangChain @tool 函数
├── screen_capture/
│   ├── __init__.py          # 导出 ScreenCaptureTool, ScreenshotCleanupTool
│   └── tool.py              # ★ 两个 ToolInterface 实现 + 两个 @tool 函数
└── contact_manager/
    ├── __init__.py          # 导出 ContactManagerTool + 7 个 @tool 函数
    └── tool.py              # ★ ContactManagerTool(ToolInterface) + 7 个 @tool 函数
```

**当前工具清单（12 个 @tool 函数）**:

| 工具函数 | 所属模块 | 用途 |
|----------|---------|------|
| `run_system_command` | command_executor | 执行 Windows 系统命令 |
| `send_email_with_attachment` | email_sender | 发送邮件（可带附件） |
| `search_files` | file_search | 智能文件搜索 |
| `capture_screen` | screen_capture | 截取屏幕（全屏/活动窗口） |
| `cleanup_screenshots` | screen_capture | 清理临时截图 |
| `add_contact` | contact_manager | 添加联系人 |
| `find_contact` | contact_manager | 搜索联系人 |
| `list_contacts` | contact_manager | 列出联系人 |
| `delete_contact` | contact_manager | 删除联系人 |
| `update_contact` | contact_manager | 更新联系人信息 |
| `list_contact_groups` | contact_manager | 列出所有分组 |
| `get_group_members` | contact_manager | 获取分组成员（群发前使用） |

**规范**：
1. 每个工具必须实现 `ToolInterface`（`get_name`, `get_description`, `get_parameters_schema`, `execute`）
2. 同时提供 LangChain `@tool` 装饰器函数，供 Agent 直接调用
3. 工具的 `__init__.py` 导出工具类和函数
4. 一个工具模块可以包含多个 `@tool` 函数（如 screen_capture 有 2 个，contact_manager 有 7 个）

**添加新工具的 5 步流程**（纯增量，不需要修改任何已有代码）：
1. 在 `tools/` 下创建 `my_new_tool/` 目录
2. 创建 `__init__.py` 和 `tool.py`，实现 `ToolInterface` + `@tool` 函数
3. 在 `backend/config/tools.yaml` 中注册
4. 在 `backend/domains/task_execution/pc_agent.py` 的 `DEFAULT_TOOLS` 列表中添加 import 和条目
5. 在 `backend/config/agent_profiles/pc_agent.yaml` 的 System Prompt 中添加工具使用说明

---

### 2.9 `skills/` — 技能模板

**定位**: 多步工具组合的工作流定义（YAML），描述"先用工具A做什么，再用工具B做什么"。

```
skills/
├── file_send_skill.yaml         # 文件发送技能：搜索文件 → 发送邮件
└── system_control_skill.yaml    # 系统控制技能：安全检查 → 执行命令
```

---

### 2.10 `backend/observability/` — 可观测性

```
backend/observability/
├── __init__.py          # 导出 get_logger
├── logger.py            # TraceLogger：带 trace_id 的结构化日志
├── tracer.py            # Tracer/Span 桩（后续替换为 OpenTelemetry）
└── metrics.py           # MetricsCollector 桩（后续替换为 Prometheus）
```

---

### 2.11 其他目录（预留）

| 目录 | 用途 | 状态 |
|------|------|------|
| `frontend/` | 独立前端项目（React/Vue） | 预留，当前 Web UI 内嵌在 server.py 的 `WEB_UI_HTML` 中 |
| `deployment/` | Docker Compose、K8s 清单、.env 模板 | `.env.template` 已创建 |
| `docs/` | 架构决策记录(ADR)、API 文档 | `FRAMEWORK.md` 已创建 |
| `evaluation/` | 评测数据集、指标、A/B 实验 | 预留 |
| `events/` | 领域事件定义与 Schema | 预留 |
| `shared-types/` | 前后端共享类型定义 | 预留 |
| `storage/` | 持久化文件 | `contacts.json` 已创建（通讯录数据） |
| `scripts/` | 辅助脚本 | `update_js.py`, `test_delete.py` 已创建 |
| `ci/` | CI/CD 流水线定义 | 预留 |
| `i18n/` | 多语言资源 | 预留 |

### 当前已实现的领域模块

| 模块 | 位置 | 说明 |
|------|------|------|
| `task_execution` | `backend/domains/task_execution/` | PCAgent — Agent 核心编排逻辑 |
| `conversation` | `backend/domains/conversation/` | 对话管理 + 三层记忆系统 |
| `contacts` | `backend/domains/contacts/` | 通讯录管理（models → store → manager） |
| `knowledge` | `backend/domains/knowledge/` | 预留：RAG 检索增强生成 |

### 添加新领域模块的流程（纯增量）

1. 在 `backend/domains/` 下创建 `my_domain/` 目录
2. 按三层结构组织：`models.py`（数据类）→ `store.py`（持久化）→ `manager.py`（业务逻辑）
3. 如需对外暴露 API，在 `backend/interfaces/rest/` 新建 controller
4. 如需 Agent 调用，在 `tools/` 新建工具模块
5. 遵循单向依赖：`interfaces → domains → core/infrastructure`

---

## 三、依赖方向（严格单向）

```
┌──────────────────────────────────────────────────────┐
│                  SPA 前端（内嵌 HTML）                 │  ← 用户界面
│      (视图容器 / VIEWS 注册表 / AppState / Tab 导航)   │
└──────────────────────┬───────────────────────────────┘
                       │ HTTP 调用
                       ▼
┌──────────────────────────────────────────────────────┐
│                  interfaces/                          │  ← 对外 API（零逻辑）
│     (server, chat_controller, contact_controller)      │
└──────────────────────┬───────────────────────────────┘
                       │ 调用
                       ▼
┌──────────────────────────────────────────────────────┐
│                  domains/                             │  ← 业务逻辑
│   (PCAgent, ConversationManager, ContactManager)      │
└──────┬──────────────┬────────────────────────────────┘
       │ 依赖         │ 依赖
       ▼              ▼
┌──────────────┐ ┌──────────────────────────────────┐
│   core/      │ │   infrastructure/                │  ← 抽象 + 实现
│  (接口)      │ │   (LLM 适配器)                    │
└──────────────┘ └──────────────────────────────────┘
       ▲              │
       │ 实现         │ 使用
       │              ▼
┌──────────────────────────────────────────────────────┐
│                  tools/                               │  ← 独立工具（12个 @tool）│
│  (command_executor, email_sender, file_search,        │
│   screen_capture, contact_manager)                    │
└──────────────────────────────────────────────────────┘

横切层（被所有层依赖）:
┌──────────────────────────────────────────────────────┐
│               guardrails/                             │  ← 永不关闭
│     (input_filter, output_filter, constitutional)      │
├──────────────────────────────────────────────────────┤
│               config/                                 │  ← 配置源
│     (settings, models.yaml, tools.yaml, agent_profiles)│
├──────────────────────────────────────────────────────┤
│            observability/                             │  ← 日志/追踪
│     (logger, tracer, metrics)                         │
└──────────────────────────────────────────────────────┘
```

**规则**：
- `interfaces/` 只调用 `domains/`，绝不直接调用 `tools/` 或 `infrastructure/`
- `domains/` 可以调用 `core/`、`infrastructure/`、`tools/`、`guardrails/`
- `tools/` 实现 `core/executor/ToolInterface`
- `infrastructure/` 实现 `core/` 定义的接口
- `guardrails/` 和 `config/` 是横切层，被所有层使用
- **前端 SPA**: 遵循视图容器 + 注册表 + 状态管理的地基原则（详见 2.6.1）

---

## 四、如何添加新功能（纯增量操作，不重构）

### 添加新工具

1. **创建工具目录**: `tools/my_tool/__init__.py` + `tools/my_tool/tool.py`
2. **实现接口**: 继承 `backend.core.executor.base.ToolInterface`，实现 4 个方法
3. **提供 LangChain 函数**: 添加 `@langchain_tool` 装饰器函数
4. **注册**: 在 `backend/config/tools.yaml` 中添加条目
5. **接入 Agent**: 在 `backend/domains/task_execution/pc_agent.py` 的 `DEFAULT_TOOLS` 中导入并添加
6. **更新提示**: 在 `backend/config/agent_profiles/pc_agent.yaml` 中添加工具使用说明

### 添加新领域模块

1. 在 `backend/domains/` 下创建 `my_domain/` 包
2. 按三层组织：`models.py` → `store.py` → `manager.py`
3. 如需要持久化，在 `storage/` 目录存储 JSON 文件
4. 遵循单例模式：提供 `get_xxx_manager()` 工厂函数

### 添加新 API 端点

1. 在 `backend/interfaces/rest/` 新建或扩展 controller
2. 在 `backend/interfaces/rest/server.py` 的 `create_app()` 中加一行注册
3. 遵循统一响应信封：`{"success": bool, "..."}`

### 添加新前端视图

1. 在 `WEB_UI_HTML` 的 HTML 中添加 `<div id="view-xxx" class="view">` 容器
2. 在 JS 的 `VIEWS` 注册表中加一行
3. 在 Tab 栏添加导航按钮
4. 编写该视图的 JS 函数

### 修改 System Prompt

编辑 `backend/config/agent_profiles/pc_agent.yaml` 中的 `system_prompt` 字段。

### 调整安全规则

编辑 `constitution/machine-enforceable.yaml`（危险命令模式、脱敏规则等）。

### 更换 LLM 提供商

1. 在 `backend/infrastructure/llm/` 新建适配器
2. 实现与 `DeepSeekAdapter` 相同的接口
3. 在 `backend/config/settings.py` 中添加新的 provider 支持

---

## 五、关键导入路径速查

```python
# Agent
from backend.domains.task_execution.pc_agent import PCAgent, create_pc_agent

# 配置
from backend.config.settings import Settings

# LLM
from backend.infrastructure.llm.deepseek_adapter import DeepSeekAdapter, create_deepseek_model

# 工具 (12个)
from tools.command_executor.tool import run_system_command
from tools.email_sender.tool import send_email_with_attachment
from tools.file_search.tool import search_files
from tools.screen_capture.tool import capture_screen, cleanup_screenshots
from tools.contact_manager.tool import (
    add_contact, find_contact, list_contacts, delete_contact,
    update_contact, list_contact_groups, get_group_members,
)

# 安全
from backend.guardrails import InputFilter, OutputFilter, ConstitutionalGuard

# 核心接口
from backend.core.agent.base import BaseAgent, AgentState, AgentStatus
from backend.core.executor.base import ToolInterface, ToolResult, BaseExecutor

# 日志
from backend.observability import get_logger

# 对话管理
from backend.domains.conversation.manager import ConversationManager

# 通讯录
from backend.domains.contacts.manager import ContactManager, get_contact_manager
from backend.domains.contacts.models import Contact

# API 控制器
from backend.interfaces.rest.chat_controller import handle_chat, health_check
from backend.interfaces.rest.contact_controller import create_contact, list_contacts, get_group_members
```

---
*最后更新: 2026-06-20 — v2.1*
*- 新增前端 SPA 架构规范（2.6.1）*
*- 新增纯增量开发指南（第四节）*
*- 新增通讯录域模块和 API 控制器*
*- 工具从 2 个扩展至 12 个*
*每次架构变更后请同步更新本文档*
