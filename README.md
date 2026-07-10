# PC-Agent-assistant — 个人电脑远程操控智能体

通过手机自然语言远程操控你的 Windows 电脑：发邮件、搜索文件、操作浏览器、执行工作流。

## 功能概览

| 类别 | 能力 |
|------|------|
| 🖥️ 系统操作 | 启动程序、查看信息、执行命令 |
| 📧 邮件 | 发送邮件（含附件），支持通讯录分组群发 |
| 🔍 文件搜索 | 按名称/类型/日期/内容智能搜索 |
| 📸 截图 | 全屏/窗口截图，聊天框内直接显示 |
| 🌐 浏览器自动化 | 打开网页、点击、填表、上传文件 |
| 🔗 联网搜索 | DuckDuckGo 免费搜索 |
| 📇 通讯录 | 增删改查 + 分组管理 |
| ⚡ 工作流 Skill | 教学→保存→自更新，一次教会永久复用 |
| 🛡️ 安全护栏 | 注入防护、API 认证、速率限制、Token 成本追踪 |

## 环境要求

- **Windows** 10/11
- **Python 3.10**（Anaconda 虚拟环境）
- **Playwright Chromium**（自动安装）

## 快速开始

```bash
# 1. 克隆项目
git clone https://github.com/luikshen-alt/PC-Agent-assistant.git
cd PC-Agent-assistant

# 2. 配置环境（必做！）
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key 和邮箱 SMTP 信息

# 3. 安装依赖
pip install -r requirements.txt
playwright install chromium

# 4. 启动
python run.py --port 8000
# 打开 http://localhost:8000
```

## 配置文件 .env

```bash
API_TOKEN=your_api_token_here              # 前端 API 认证
DEEPSEEK_API_KEY=sk-your_deepseek_api_key  # DeepSeek 密钥
DEEPSEEK_MODEL=deepseek-v4-pro             # 模型名称
SMTP_SERVER=smtp.163.com                   # 邮箱 SMTP 服务器
SMTP_PORT=465
SENDER_EMAIL=your_email@163.com            # 发件邮箱地址
SENDER_PASSWORD=your_smtp_auth_code        # SMTP 授权码
```

## 项目结构

```
PC-Agent-assistant/
├── run.py                    # 入口
├── .env.example              # 配置模板
├── requirements.txt          # 依赖清单
├── Makefile                  # make dev/stop/clean/test
│
├── backend/                  # 后端（严格分层架构）
│   ├── core/                 #   抽象接口
│   ├── infrastructure/       #   外部适配器 (LLM/MCP)
│   ├── domains/              #   业务逻辑 (Agent/通讯录/工作流)
│   ├── interfaces/rest/      #   REST API + SPA 前端
│   ├── guardrails/           #   安全护栏
│   ├── config/               #   配置中心
│   └── observability/        #   可观测性
│
├── tools/                    # 37 个独立工具 (MCP 兼容)
├── evaluation/               # Eval 评测 (20 条 Golden Cases)
├── tests/                    # 19 个单元测试
├── storage/                  # 运行时数据 (不入仓库)
└── docs/                     # 文档
```

## 技术栈

| 层 | 技术 |
|------|------|
| Agent 框架 | LangChain + LangGraph |
| LLM | DeepSeek V4 Pro |
| Web 框架 | FastAPI + Uvicorn |
| 浏览器自动化 | Playwright + JS 注入 + ref 定位 |
| 前端 | 内嵌 SPA (零外部依赖) |
| 存储 | JSON 文件持久化 |
| 安全 | 注入防护 + Token 认证 + 速率限制 |
| 可观测性 | Token 追踪 + OTel 追踪 + Eval 评测 |
| 协议 | MCP 工具注册 + A2A Agent Card |

## 常用命令

```bash
make dev      # 启动开发服务器
make cli      # 命令行交互模式
make test     # 运行单元测试
make eval     # 运行 Eval 评测
make stop     # 停止服务
make clean    # 清理临时文件
```

## 系统架构

```
SPA 前端 → interfaces/ → domains/ → core/ + infrastructure/
                                      ↑
                                    tools/ (实现 core 接口)

横切层: guardrails / config / observability
```

完整架构详见 [AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md)
