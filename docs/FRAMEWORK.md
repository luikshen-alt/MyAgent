# Enterprise Agent Framework

Personal PC Remote Control Agent 的项目架构文档。此框架定义了整个智能体系统的分层结构、模块边界与协作规则。

---

## 目录总览

```
enterprise-agent/
│
├── constitution/                    # [最高法律] 项目宪法与 AI 协作规则
│   ├── human-readable.md            #   - 禁止行为、安全边界、设计原则（人看）
│   ├── machine-enforceable.yaml     #   - 机器可执行的规则（护栏模块加载）
│   └── ai-instructions/             #   - 喂给 AI 助手的上下文片段
│       ├── cursor.md
│       └── copilot.md
│
├── backend/                         # [后端主体] 所有 Agent 逻辑、API、服务
│   ├── core/                        # 抽象接口层：只定义"能做什么"，不实现
│   │   ├── agent/                   #   - Agent 抽象基类、生命周期
│   │   ├── planner/                 #   - 规划器接口
│   │   ├── memory/                  #   - 记忆接口（短期/长期/工作记忆）
│   │   └── executor/                #   - 动作执行器接口
│   │
│   ├── infrastructure/              # 基础设施层：外部依赖的具体适配器
│   │   ├── llm/                     #   - 大模型调用适配器（OpenAI, 企业私有模型等）
│   │   ├── vector_store/            #   - 向量数据库适配器
│   │   ├── message_queue/           #   - 消息队列适配器
│   │   └── sandbox/                 #   - 代码/命令执行沙箱适配器
│   │
│   ├── domains/                     # 业务领域层：Agent 的核心能力模块
│   │   ├── conversation/            #   - 多轮对话管理、上下文维护
│   │   ├── task_execution/          #   - 任务拆解、工具编排与执行
│   │   ├── knowledge/               #   - RAG 检索增强生成
│   │   └── ...                      #   - 按需扩展的其它业务领域
│   │
│   ├── interfaces/                  # 对外接口层：API 路由、WebSocket 等
│   │   ├── rest/                    #   - RESTful API 控制器（仅转发，无逻辑）
│   │   ├── websocket/               #   - WebSocket 端点
│   │   └── auth/                    #   - 认证、授权中间件与策略
│   │       ├── middleware/
│   │       └── rbac/
│   │
│   ├── guardrails/                  # [安全网] 永不关闭的拦截层
│   │   ├── input_filter.py          #   - 输入净化（注入检测、敏感词过滤）
│   │   ├── output_filter.py         #   - 输出净化（脱敏、合规检查）
│   │   └── constitutional.py        #   - 宪法执行器（调用 machine-enforceable 规则）
│   │
│   ├── observability/               # [黑匣子] 日志、追踪、指标
│   │   ├── logger.py                #   - 结构化日志（统一格式，含 trace_id）
│   │   ├── tracer.py                #   - 链路追踪（OpenTelemetry）
│   │   └── metrics.py               #   - 业务与系统指标（Prometheus）
│   │
│   ├── config/                      # 配置中心：所有可调参数与提示词模板
│   │   ├── agent_profiles/          #   - Agent 人设与 system prompt 模板
│   │   ├── tools.yaml               #   - 工具注册与开关配置
│   │   └── models.yaml              #   - 模型参数与 fallback 策略
│   │
│   └── tests/                       # 后端测试（单元、集成、契约）
│       ├── unit/
│       ├── integration/
│       └── contracts/
│
├── frontend/                        # [前端主体] 用户交互界面
│   ├── app/                         #   - 页面路由、全局布局、状态注入
│   ├── features/                    #   - 按功能拆分的模块（聊天面板、管理后台等）
│   ├── shared/                      #   - 共享组件、hooks、工具函数（与业务无关）
│   └── services/                    #   - 对后端 API 的封装函数，前端统一调用入口
│
├── tools/                           # [独立工具箱] Agent 可调用的外部工具
│   ├── command_executor/            #   - 系统命令执行工具
│   ├── email_sender/                #   - 邮件发送工具
│   └── ...                          #   每个工具一个子目录，含 Dockerfile、说明
│
├── skills/                          # [技能模板] 可复用的工作流组合
│   ├── file_send_skill.yaml         #   - 文件发送技能（查找+发送）
│   └── system_control_skill.yaml    #   - 系统控制技能
│
├── shared-types/                    # [接口契约] 前后端共享的类型定义
│   ├── user_message.ts / .py
│   ├── agent_event.ts / .py
│   └── tool_result.ts / .py
│
├── events/                          # [消息总线] 领域事件与信令定义
│   ├── definitions/                 #   - 事件定义（AgentStarted, ToolExecuted等）
│   └── schemas/                     #   - 消息 schema（Avro/JSON Schema）
│
├── storage/                         # [数据层] 持久化、迁移与仓储实现
│   ├── relational/                  #   - 关系型数据库模型与迁移脚本
│   ├── vector/                      #   - 向量数据库索引映射与初始化
│   └── migrations/                  #   - 版本化迁移文件
│
├── evaluation/                      # [质量评测] 回答质量、安全与性能评估
│   ├── datasets/                    #   - 评测数据集
│   ├── metrics/                     #   - 自定义评测指标
│   ├── experiments/                 #   - A/B 测试与提示词对比实验
│   └── reports/                     #   - 评测结果
│
├── deployment/                      # [部署交付] 环境与基础设施即代码
│   ├── docker/                      #   - Docker 镜像与 Compose
│   ├── kubernetes/                  #   - K8s 清单或 Helm Charts
│   └── envs/                        #   - 各环境 .env 模板
│
├── ci/                              # [持续集成] 自动化检查与流水线定义
│   ├── workflows/                   #   - GitHub Actions / GitLab CI 脚本
│   └── architecture-check/          #   - 分层架构违规检测脚本
│
├── i18n/                            # [国际化] 多语言资源文件
│   ├── en/
│   └── zh/
│
├── docs/                            # [文档] 架构决策、API 文档、开发手册
│   ├── adr/                         #   - 架构决策记录
│   └── api/                         #   - API 文档
│
└── scripts/                         # [辅助脚本] 数据迁移、本地开发工具等
```

---

## 分层架构原则

### 依赖方向（自上而下）

```
interfaces ──→ domains ──→ infrastructure
    │               │
    └───────────────┼──→ guardrails (横切)
                    │
                    └──→ core (基础抽象)
```

1. **core/** — 定义抽象接口，不依赖任何具体实现
2. **infrastructure/** — 实现 core 接口，对接外部系统（LLM、数据库等）
3. **domains/** — 实现业务逻辑，依赖 core 接口 + infrastructure 实现
4. **interfaces/** — 暴露 API，依赖 domains，包含零业务逻辑
5. **guardrails/** — 横切关注点，在 interfaces 层被织入

### 关键规则

- interfaces/ 只做转发，绝不包含业务逻辑
- domains/ 只依赖 core/ 抽象，不直接依赖 infrastructure/
- infrastructure/ 实现 core/ 定义的接口
- 所有外部工具独立存放在 tools/，通过配置注册

---

*最后更新: 2026-06-20*
*项目: Personal PC Remote Control Agent*
