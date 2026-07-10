"""
PC Agent — 个人电脑远程操控智能体的完整实现

v2.0 — 具备三层记忆:
  - ShortTermMemory: 对话上下文（LangGraph checkpointer 自动管理）
  - WorkingMemory:   任务状态与工具结果追踪
  - LongTermMemory:   用户知识持久化（桩实现，后续升级向量数据库）
"""
import uuid
import time
import asyncio
import json
from typing import Optional, AsyncIterator

from langchain.agents import create_agent

from backend.core.agent.base import BaseAgent, AgentState, AgentStatus
from backend.infrastructure.llm.deepseek_adapter import DeepSeekAdapter
from backend.config.settings import Settings
from backend.guardrails.input_filter import InputFilter
from backend.guardrails.output_filter import OutputFilter
from backend.core.memory import Message as CoreMessage

# 记忆实现
from backend.domains.conversation.memory import (
    InMemoryShortTermMemory,
    InMemoryWorkingMemory,
    JsonFileLongTermMemory,
)

# 工具
from tools.command_executor.tool import run_system_command
from tools.email_sender.tool import send_email_with_attachment
from tools.file_search.tool import search_files
from tools.screen_capture.tool import capture_screen, cleanup_screenshots
from tools.contact_manager.tool import (
    add_contact, find_contact, list_contacts, delete_contact,
    update_contact, list_contact_groups, get_group_members,
)
from tools.workflow_manager.tool import (
    list_workflows, get_workflow, save_workflow,
    delete_workflow, run_workflow, continue_workflow,
    add_workflow_step, get_workflow_steps, clear_workflow_steps,
    update_workflow_step, append_workflow_step,
)
from tools.web_search.tool import web_search
from tools.web_interaction.tool import (
    web_navigate, web_fill, web_click, web_upload,
    web_read, web_screenshot, web_wait,
    web_save_login, web_clear_login, web_show_browser, web_close_browser,
    web_get_elements, web_click_ref, web_fill_ref, web_click_xy,
    web_wait_user_click, web_pick_file,
)

DEFAULT_TOOLS = [
    run_system_command,
    send_email_with_attachment,
    search_files,
    capture_screen,
    cleanup_screenshots,
    add_contact,
    find_contact,
    list_contacts,
    delete_contact,
    update_contact,
    list_contact_groups,
    get_group_members,
    list_workflows,
    get_workflow,
    save_workflow,
    delete_workflow,
    run_workflow,
    continue_workflow,
    update_workflow_step, append_workflow_step,
    web_navigate,
    web_fill,
    web_click,
    web_upload,
    web_read,
    web_screenshot,
    web_wait,
    web_save_login,
    web_clear_login,
    web_show_browser,
    web_get_elements,
    web_click_ref,
    web_fill_ref,
    web_click_xy,
    web_wait_user_click, web_pick_file,
    web_search,
]


class PCAgent(BaseAgent):
    """
    个人电脑远程操控智能体 — 具备完整记忆。

    记忆能力:
    - 记住同一会话中的历史对话（短期记忆）
    - 追踪当前任务的状态和工具结果（工作记忆）
    - 持久化用户偏好和重要信息（长期记忆，桩实现）

    用法:
        agent = PCAgent(session_id="user-session-1")
        reply1 = agent.run("帮我发一封邮件")     # Agent 追问收件人
        reply2 = agent.run("发到 a@b.com")       # Agent 记得上下文是发邮件!
    """

    def __init__(
        self,
        name: str = "pc-agent",
        description: str = "个人电脑远程操控智能体",
        session_id: Optional[str] = None,
        system_prompt: Optional[str] = None,
    ):
        super().__init__(name=name, description=description)

        self.session_id = session_id or str(uuid.uuid4())[:8]

        settings = Settings.get_instance()

        # ---- LLM ----
        self._llm_adapter = DeepSeekAdapter(
            api_key=settings.llm.api_key,
            model=settings.llm.model,
            temperature=settings.llm.temperature,
            max_tokens=settings.llm.max_tokens,
        )

        # ---- 系统提示词 ----
        self._system_prompt = system_prompt or settings.agent_profile

        # ---- 工具 ----
        self._tools = DEFAULT_TOOLS

        # ---- 安全护栏 ----
        self._input_filter = InputFilter()
        self._output_filter = OutputFilter()

        # ---- 三层记忆 ----
        self.short_term = InMemoryShortTermMemory(session_id=self.session_id)
        self.working = InMemoryWorkingMemory()
        self.long_term = JsonFileLongTermMemory()

        # ---- LangGraph Agent (用 checkpointer 实现短期记忆) ----
        self._graph = None

    # ------------------------------------------------------------------
    # BaseAgent 接口实现
    # ------------------------------------------------------------------

    def run(self, instruction: str, **kwargs) -> str:
        """
        执行一条自然语言指令。

        流程:
        1. 输入安全检查
        2. 记录指令到短期记忆
        3. LangGraph Agent 推理（自动加载历史上下文）+ 工具调用
        4. Agent 回复记录到短期记忆
        5. 输出脱敏
        """
        # 1. 输入安全检查
        is_safe, reason = self._input_filter.check(instruction)
        if not is_safe:
            self.state.status = AgentStatus.ERROR
            return f"指令被拒绝: {reason}"

        instruction = self._input_filter.sanitize(instruction)

        # 2. 记录用户消息到短期记忆
        self.short_term.add_message(CoreMessage.user(instruction))

        # 3. 检查是否需要摘要
        summary_hint = self.short_term.summarize_if_needed()
        if summary_hint:
            self.working.set("context_summary_needed", True, ttl_seconds=300)

        # 4. 执行 Agent（LangGraph checkpointer 自动管理消息历史）
        self.state.status = AgentStatus.THINKING
        try:
            graph = self._get_graph()
            config = {"configurable": {"thread_id": self.session_id}}

            result = graph.invoke(
                {"messages": [{"role": "user", "content": instruction}]},
                config=config,
            )

            # 提取最后一条 AI 消息
            messages = result.get("messages", [])
            reply = ""
            tool_count = 0
            for msg in reversed(messages):
                if hasattr(msg, "content") and msg.content and msg.type == "ai":
                    reply = msg.content
                    break
                # 统计工具调用次数
                if hasattr(msg, "type") and msg.type == "tool":
                    tool_count += 1

            if not reply:
                reply = "Agent 未返回有效输出"

            # 记录工具调用结果到工作记忆
            self.working.set("last_tool_count", tool_count)

        except Exception as e:
            self.state.status = AgentStatus.ERROR
            error_msg = f"Agent 执行异常: {type(e).__name__}: {str(e)}"
            return error_msg

        # 5. 记录 AI 回复到短期记忆
        self.short_term.add_message(CoreMessage.assistant(reply))

        # 6. 输出脱敏
        reply = self._output_filter.sanitize(reply)
        self.state.status = AgentStatus.DONE
        return reply

    # ------------------------------------------------------------------
    # 流式执行（SSE）
    # ------------------------------------------------------------------

    async def arun_stream(
        self,
        instruction: str,
        user_id: Optional[str] = None,
    ) -> AsyncIterator[dict]:
        start_time = time.time()  # ★ 性能计时开始
        """
        流式执行指令，yield SSE 事件字典。

        事件类型:
          {"type":"thinking","text":"正在分析..."}
          {"type":"tool_start","name":"search_files","args":{...}}
          {"type":"tool_end","name":"search_files","result":"..."}
          {"type":"token","text":"好的"}
          {"type":"done","session_id":"xxx"}
          {"type":"error","message":"..."}

        Args:
            instruction: 用户自然语言指令
            user_id: 预留多用户支持，当前不使用
        """
        # 1. 输入安全检查
        is_safe, reason = self._input_filter.check(instruction)
        if not is_safe:
            yield {"type": "error", "message": f"指令被拒绝: {reason}"}
            return

        instruction = self._input_filter.sanitize(instruction)

        # 2. 记录用户消息
        self.short_term.add_message(CoreMessage.user(instruction))
        self.short_term.summarize_if_needed()

        yield {"type": "thinking", "text": "正在分析你的指令..."}

        # 3. 流式执行
        self.state.status = AgentStatus.THINKING
        graph = self._get_streaming_graph()
        config = {"configurable": {"thread_id": self.session_id}}

        full_reply = ""
        pending_tool_calls: dict[str, dict] = {}  # tool_call_id → {name, args}
        tool_count = 0

        try:
            # stream_mode=["updates", "messages"] 获取节点事件 + token 流
            async for chunk in graph.astream(
                {"messages": [{"role": "user", "content": instruction}]},
                config=config,
                stream_mode=["updates", "messages"],
            ):
                mode, data = chunk

                if mode == "updates":
                    # ---- 节点完成事件 ----
                    if "model" in data:
                        msgs = data["model"].get("messages", [])
                        for msg in msgs:
                            # 检测 AI 消息中的 tool_calls
                            if hasattr(msg, "tool_calls") and msg.tool_calls:
                                for tc in msg.tool_calls:
                                    pending_tool_calls[tc["id"]] = {
                                        "name": tc["name"],
                                        "args": tc.get("args", {}),
                                    }
                                    yield {
                                        "type": "tool_start",
                                        "name": tc["name"],
                                        "args": tc.get("args", {}),
                                    }

                    elif "tools" in data:
                        # 工具执行完成
                        tool_msgs = data["tools"].get("messages", [])
                        for tm in tool_msgs:
                            tool_count += 1
                            tc_info = pending_tool_calls.pop(
                                getattr(tm, "tool_call_id", ""), {}
                            )
                            yield {
                                "type": "tool_end",
                                "name": tc_info.get("name", getattr(tm, "name", "unknown")),
                                "result": getattr(tm, "content", "")[:500],
                            }

                elif mode == "messages":
                    # ---- LLM Token 流 ----
                    msg_chunk, metadata = data
                    # 只推送 AI 的文本 token（跳过 tool_call 的 token）
                    node = metadata.get("langgraph_node", "")
                    if node == "model":
                        content = getattr(msg_chunk, "content", "")
                        if content:
                            full_reply += content
                            yield {"type": "token", "text": content}

        except asyncio.CancelledError:
            # 取消不清理上下文！只停止当前操作，保留对话历史
            self.state.status = AgentStatus.IDLE
            yield {"type": "done", "session_id": self.session_id, "cancelled": True}
            return
        except Exception as e:
            err_msg = str(e)
            if "tool_calls" in err_msg and "tool messages" in err_msg:
                self._recover_from_error()
                yield {"type": "error", "message": "对话已自动修复，请重新发送你的指令。"}
            else:
                self.state.status = AgentStatus.ERROR
                yield {"type": "error", "message": f"执行异常: {type(e).__name__}: {err_msg[:200]}"}
            return

        # 4. 完成
        full_reply = self._output_filter.sanitize(full_reply)
        self.short_term.add_message(CoreMessage.assistant(full_reply))
        self.working.set("last_tool_count", tool_count)
        self.state.status = AgentStatus.DONE

        # ★ 记录 token + 性能
        try:
            from backend.observability.token_tracker import TokenTracker
            input_est = TokenTracker.estimate_tokens(instruction)
            output_est = TokenTracker.estimate_tokens(full_reply)
            elapsed_ms = (time.time() - start_time) * 1000
            TokenTracker.get().record(self.session_id, input_est, output_est,
                                      tool_count, latency_ms=elapsed_ms)
        except Exception:
            pass

        elapsed_ms = (time.time() - start_time) * 1000
        yield {
            "type": "done",
            "session_id": self.session_id,
            "tool_count": tool_count,
            "memory": self.memory_stats,
            "elapsed_ms": round(elapsed_ms),
            "perf": "fast" if elapsed_ms < 3000 else ("normal" if elapsed_ms < 10000 else "slow"),
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _get_graph(self):
        """获取 LangGraph Agent 实例（普通模式）"""
        if self._graph is None:
            llm = self._llm_adapter.create_chat_model(streaming=False)
            self._graph = create_agent(
                model=llm,
                tools=self._tools,
                system_prompt=self._system_prompt,
                checkpointer=self.short_term.checkpointer,
            )
        return self._graph

    def _get_streaming_graph(self):
        """获取 LangGraph Agent 实例（流式模式）"""
        llm = self._llm_adapter.create_chat_model(streaming=True)
        return create_agent(
            model=llm,
            tools=self._tools,
            system_prompt=self._system_prompt,
            checkpointer=self.short_term.checkpointer,
        )

    def _recover_from_error(self):
        """对话损坏时恢复：清除 graph + 重建 checkpointer"""
        self._graph = None
        # 创建新的短期记忆（新 InMemorySaver = 干净的 checkpointer）
        old_messages = self.short_term.get_context()
        self.short_term.clear()
        self.short_term = InMemoryShortTermMemory(session_id=self.session_id)
        # 恢复消息（保留对话上下文）
        for msg in old_messages:
            self.short_term.add_message(msg)
        self.state.status = AgentStatus.IDLE

    def reset(self) -> None:
        """重置 Agent 状态，清空短期和工作记忆"""
        self.state = AgentState()
        self.short_term.clear()
        self.working.reset()
        self.session_id = str(uuid.uuid4())[:8]
        self.short_term = InMemoryShortTermMemory(session_id=self.session_id)

    # ------------------------------------------------------------------
    # 记忆查询
    # ------------------------------------------------------------------

    def get_conversation_history(self) -> list[CoreMessage]:
        """获取当前会话的对话历史"""
        return self.short_term.get_context()

    def get_working_state(self) -> dict:
        """获取工作记忆状态快照"""
        return {
            "plan": self.working.get_plan(),
            "tool_results": self.working.get_tool_results(),
            "message_count": self.short_term.message_count,
        }

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    def _get_graph(self):
        """
        获取 LangGraph Agent 实例。

        checkpointer=InMemorySaver 是记忆的关键——
        LangGraph 通过 thread_id 自动管理每个会话的消息历史。
        """
        if self._graph is None:
            llm = self._llm_adapter.create_chat_model()
            self._graph = create_agent(
                model=llm,
                tools=self._tools,
                system_prompt=self._system_prompt,
                checkpointer=self.short_term.checkpointer,
            )
        return self._graph

    @property
    def model_info(self) -> dict:
        return self._llm_adapter.get_model_info()

    @property
    def memory_stats(self) -> dict:
        """记忆系统运行状态"""
        return {
            "short_term_messages": self.short_term.message_count,
            "working_memory_keys": len(self.working.get_tool_results()),
            "session_id": self.session_id,
        }


def create_pc_agent(session_id: Optional[str] = None, **kwargs) -> PCAgent:
    """
    工厂函数：创建一个预配置的 PC Agent 实例。

    用法:
        agent = create_pc_agent(session_id="my-session")
        reply = agent.run("打开Chrome浏览器")
    """
    return PCAgent(session_id=session_id, **kwargs)
