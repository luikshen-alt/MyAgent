# MyAgent — Personal PC Remote Control Agent

## Always-On Rules

- Python 环境: `D:/Anaconda/envs/MyAgent/python` (conda, Python 3.10.20)
- 工作目录: `e:/MyAgent`
- 启动: `D:/Anaconda/envs/MyAgent/python run.py --port 8000`
- 架构文档: `AGENT_ARCHITECTURE.md` — 修改代码前必读
- 能力清单: `backend/config/capabilities.yaml` — Agent 工具全集
- 多用户缺陷追踪: `docs/多用户系统缺陷.md`

## Task Router

| 任务类型 | 对应目录 | 添加方式 |
|---------|---------|---------|
| 添加新工具 | `tools/<name>/tool.py` | 实现 ToolInterface + @tool → tools.yaml 注册 → pc_agent.py DEFAULT_TOOLS |
| 添加新业务域 | `backend/domains/<name>/` | models.py → store.py → manager.py |
| 添加新 API | `backend/interfaces/rest/<name>_controller.py` | server.py create_app() 注册 |
| 修改 Agent 提示词 | `backend/config/agent_profiles/pc_agent.yaml` | 编辑 system_prompt |
| 修改能力清单 | `backend/config/capabilities.yaml` | 同步更新 tool_count |
| 添加前端视图 | `backend/interfaces/rest/server.py` WEB_UI_HTML | VIEWS 注册 + Tab 按钮 + 视图容器 |
| 添加工作流步骤类型 | `backend/domains/workflows/engine.py` TOOL_MAP | 添加映射 |

## Quick Commands

```bash
make dev      # 启动开发服务器
make stop     # 停止
make clean    # 清理临时文件
make eval     # 运行评测
make cli      # 命令行模式
```
