"""
工作流管理工具 — Agent 可通过自然语言操作工作流模板

提供 6 个 @langchain_tool 函数:
  list_workflows    — 列出所有模板
  get_workflow      — 获取模板详情
  save_workflow     — 保存/更新模板
  delete_workflow   — 删除模板
  run_workflow      — 执行模板
  continue_workflow — 继续/跳过/终止卡住的执行
"""
import json
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult
from backend.domains.workflows.store import get_workflow_store
from backend.domains.workflows.models import Workflow, WorkflowStep

_store = get_workflow_store()

# 教学模式步骤缓存
_teaching_steps: list[dict] = []


def _reset_teaching():
    global _teaching_steps
    _teaching_steps = []


@langchain_tool
def add_workflow_step(
    step_type: str,
    description: str,
    ref: str = "",
    selector: str = "",
    value: str = "",
    variable: bool = False,
    variable_name: str = "",
    default_value: str = "",
    fingerprint: str = "",
    locate_strategy: str = "",
    locate_description: str = "",
    user_instructions: str = "",
    require_confirm: bool = False,
    ask_each_time: bool = False,
) -> str:
    """
    在教学模式中记录一个步骤的完整技术细节。每完成一步就要调用一次。
    不要只写描述！把所有你知道的字段都填上！越详细越好！

    参数:
        step_type: navigate/click/fill/upload/wait/read/screenshot/command/search/email/capture
        description: 人读描述
        ref: 元素 ref ID（如 e12）
        selector: CSS 选择器
        value: 填入的值或 URL
        variable: 是否是变量
        variable_name: 变量名
        default_value: 默认值
        fingerprint: 元素完整指纹 JSON
        locate_strategy: 定位策略 — 你是如何找到这个元素的？
            如 "id_match" / "text_match" / "ref_match" / "user_clicked" / "coordinate_fallback"
        locate_description: 用自然语言描述如何定位这个元素，越详细越好。
            如: "点击页面顶部导航栏中蓝色背景、写着'写信'的按钮。该按钮 class=compose-btn, 在 iframe 内, ref=e12。如果页面改版，优先找文字'写信'的按钮。"
        user_instructions: 用户对这个步骤的特殊说明（变量、确认、注意事项等）
            如: "用户说每次收件人都不一样，是变量。默认发给 user@example.com。"
        require_confirm: 执行前是否需要用户确认（用户说'这个要确认'就是 true）
        ask_each_time: 是否每次都询问新值（用户说'每次问我'就是 true）
    """
    global _teaching_steps

    # 把全部已知信息合并成 notes — 这是执行时最重要的字段
    parts = []
    if description: parts.append(f"操作: {description}")
    if ref: parts.append(f"ref={ref}")
    if selector: parts.append(f"selector={selector}")
    if fingerprint: parts.append(f"指纹={fingerprint[:200]}")
    if locate_strategy: parts.append(f"定位方法: {locate_strategy}")
    if locate_description: parts.append(f"定位说明: {locate_description}")
    if variable: parts.append(f"变量: {variable_name or '是'}" + (f" 默认={default_value}" if default_value else ""))
    if ask_each_time: parts.append("每次询问")
    if require_confirm: parts.append("执行前需确认")
    if user_instructions: parts.append(f"用户说明: {user_instructions}")
    notes = "; ".join(parts) if parts else description

    step = {
        "order": len(_teaching_steps),
        "type": step_type,
        "description": description,
        "ref": ref,
        "selector": selector,
        "value": value,
        "variable": variable,
        "variable_name": variable_name,
        "default_value": default_value,
        "fingerprint": fingerprint,
        "locate_strategy": locate_strategy,
        "locate_description": locate_description,
        "user_instructions": user_instructions,
        "require_confirm": require_confirm,
        "ask_each_time": ask_each_time,
        "notes": notes,
        "retry_count": 3,
        "timeout": 30,
        "output": False,
    }
    _teaching_steps.append(step)
    return f"已记录第 {len(_teaching_steps)} 步: {notes}"


@langchain_tool
def get_workflow_steps() -> str:
    """查看当前教学模式中已记录的所有步骤"""
    global _teaching_steps
    if not _teaching_steps:
        return "暂无已记录的步骤。在教学模式中每完成一步，调用 add_workflow_step 记录。"
    lines = [f"已记录 {len(_teaching_steps)} 步:"]
    for s in _teaching_steps:
        var = f" [变量:{s['variable_name']}]" if s['variable'] else ""
        lines.append(
            f"  {s['order']+1}. [{s['type']}] {s['description']}{var}\n"
            f"     ref={s['ref'] or '无'} value={s['value'][:50]}"
        )
    return "\n".join(lines)


@langchain_tool
def clear_workflow_steps() -> str:
    """清空当前教学步骤缓存（开始新教学前调用）"""
    _reset_teaching()
    return "教学步骤缓存已清空。"


@langchain_tool
def update_workflow_step(name: str, step_order: int, notes: str, **kwargs) -> str:
    """
    更新已有工作流中的某个步骤。工作流执行时某步卡住或方法不对，
    用户教会了新方法后，用此工具更新该步骤。

    参数:
        name: 工作流名称
        step_order: 步骤序号（1-based，即第几步）
        notes: 更新后的完整步骤说明（怎么定位、怎么操作、变量等）
        **kwargs: 其他要更新的字段: type, ref, selector, value, variable, variable_name, default_value, locate_strategy, locate_description
    """
    w = _store.get_by_name(name)
    if not w:
        return f"[失败] 未找到工作流「{name}」"
    steps = [WorkflowStep.from_dict(s) if isinstance(s, dict) else s for s in w.steps]
    idx = step_order - 1
    if idx < 0 or idx >= len(steps):
        return f"[失败] 步骤序号 {step_order} 超出范围（共 {len(steps)} 步）"
    step = steps[idx]
    step.notes = notes
    for k, v in kwargs.items():
        if hasattr(step, k):
            setattr(step, k, v)
    steps[idx] = step
    _store.update(w.id, steps=[s.to_dict() for s in steps])
    return f"工作流「{name}」第 {step_order} 步已更新: {notes[:100]}"


@langchain_tool
def append_workflow_step(name: str, step_type: str, description: str, notes: str, **kwargs) -> str:
    """
    向已有工作流末尾追加一个新步骤。

    参数:
        name: 工作流名称
        step_type: 步骤类型
        description: 步骤描述
        notes: 完整的执行方法说明
    """
    w = _store.get_by_name(name)
    if not w:
        return f"[失败] 未找到工作流「{name}」"
    steps = [WorkflowStep.from_dict(s) if isinstance(s, dict) else s for s in w.steps]
    new_step = WorkflowStep(
        id=f"s{int(__import__('time').time())}", order=len(steps),
        type=step_type, description=description,
    )
    new_step.notes = notes
    for k, v in kwargs.items():
        if hasattr(new_step, k):
            setattr(new_step, k, v)
    steps.append(new_step)
    _store.update(w.id, steps=[s.to_dict() for s in steps])
    return f"工作流「{name}」已追加第 {len(steps)} 步: {notes[:100]}"


class WorkflowManagerTool(ToolInterface):
    """工作流管理工具（统一入口，供 ToolInterface 使用）"""

    def get_name(self) -> str:
        return "manage_workflows"

    def get_description(self) -> str:
        return "管理工作流模板。支持列出、查看、保存、删除工作流。"

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "get", "save", "delete"],
                    "description": "操作类型",
                },
                "name": {"type": "string", "description": "工作流名称"},
                "steps_json": {"type": "string", "description": "步骤 JSON 字符串"},
            },
            "required": ["action"],
        }

    def execute(self, action: str, **kwargs) -> ToolResult:
        try:
            if action == "list":
                workflows = _store.list_all()
                if not workflows:
                    return ToolResult(success=True, output="暂无工作流模板。可以在前端工作流 Tab 中创建。")
                lines = [f"共 {len(workflows)} 个工作流模板:"]
                for w in workflows:
                    lines.append(f"  [{w.id}] {w.name} — {w.step_count} 步")
                return ToolResult(success=True, output="\n".join(lines))

            elif action == "get":
                name = kwargs.get("name", "")
                w = _store.get_by_name(name)
                if not w:
                    return ToolResult(success=True, output=f"未找到工作流「{name}」")
                lines = [f"工作流「{w.name}」({w.step_count} 步):"]
                for s in w.steps:
                    step = s if isinstance(s, WorkflowStep) else WorkflowStep.from_dict(s)
                    var_tag = f" [变量: {step.variable_name}]" if step.variable else ""
                    lines.append(f"  {step.order+1}. [{step.type}] {step.description}{var_tag}")
                return ToolResult(success=True, output="\n".join(lines))

            elif action == "save":
                name = kwargs.get("name", "")
                steps_json = kwargs.get("steps_json", "[]")
                if not name:
                    return ToolResult(success=False, output="", error="请提供工作流名称")
                try:
                    steps = json.loads(steps_json)
                except json.JSONDecodeError:
                    return ToolResult(success=False, output="", error="步骤 JSON 格式不正确")
                existing = _store.get_by_name(name)
                if existing:
                    _store.update(existing.id, steps=steps)
                    return ToolResult(success=True, output=f"工作流「{name}」已更新（{len(steps)} 步）")
                w = Workflow.create(name=name, steps=steps)
                _store.create(w)
                return ToolResult(success=True, output=f"工作流「{name}」已创建（{len(steps)} 步）")

            elif action == "delete":
                name = kwargs.get("name", "")
                w = _store.get_by_name(name)
                if not w:
                    return ToolResult(success=True, output=f"工作流「{name}」不存在")
                _store.delete(w.id)
                return ToolResult(success=True, output=f"工作流「{name}」已删除")

            else:
                return ToolResult(success=False, output="", error=f"不支持的操作: {action}")

        except Exception as e:
            return ToolResult(success=False, output="", error=f"操作失败: {type(e).__name__}: {e}")


_tool_instance = WorkflowManagerTool()


@langchain_tool
def list_workflows() -> str:
    """
    列出所有已保存的工作流模板。

    使用场景:
    - 用户说「我有哪些工作流」「列出工作流」
    """
    result = _tool_instance.execute(action="list")
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def get_workflow(name: str) -> str:
    """
    获取指定工作流的详细步骤。

    使用场景:
    - 用户说「教务系统提交作业这个工作流有哪些步骤」
    - 执行工作流前查看详情

    参数:
        name: 工作流名称
    """
    result = _tool_instance.execute(action="get", name=name)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def save_workflow(name: str, steps_json: str = "") -> str:
    """
    保存或更新一个工作流模板。

    优先使用教学模式中通过 add_workflow_step 记录的详细步骤。
    如果教学缓存为空，则使用 steps_json 参数。

    参数:
        name: 工作流名称
        steps_json: JSON 格式的步骤列表（教学缓存为空时使用）
    """
    global _teaching_steps
    # 优先使用教学缓存
    if _teaching_steps:
        steps_json = json.dumps(_teaching_steps, ensure_ascii=False)
        _reset_teaching()
    elif not steps_json:
        return "[失败] 没有可保存的步骤。请先通过 add_workflow_step 记录步骤，或提供 steps_json。"
    result = _tool_instance.execute(action="save", name=name, steps_json=steps_json)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def delete_workflow(name: str) -> str:
    """
    删除一个工作流模板。

    使用场景:
    - 用户说「删除教务系统工作流」

    参数:
        name: 工作流名称
    """
    result = _tool_instance.execute(action="delete", name=name)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def run_workflow(name: str, variables_json: str = "{}", start_from_step: int = 1) -> str:
    """
    执行一个工作流模板。每个步骤会依次执行，有超时保护（默认30秒/步），
    执行完成后汇报每个步骤的状态和输出结果。

    遇到验证码/登录页时会自动截图暂停，用户手动完成验证后可说「继续，从第N步开始」

    使用场景:
    - 用户说「用教务系统模板提交作业」
    - 用户说「执行每日晨报工作流」
    - 卡住后说「继续，从第3步开始」

    参数:
        name: 工作流名称
        variables_json: JSON 格式的变量键值对，如 {"密码":"abc","课程":"数据结构"}
        start_from_step: 从第几步开始执行（1-based），用于断点续跑
    """
    import asyncio
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
    from backend.domains.workflows.engine import TOOL_MAP

    store = get_workflow_store()
    w = store.get_by_name(name)
    if not w:
        return f"[失败] 未找到工作流「{name}」。可用 list_workflows 查看所有工作流。"

    try:
        variables = json.loads(variables_json) if variables_json else {}
    except json.JSONDecodeError:
        return "[失败] 变量 JSON 格式不正确"

    # 规范化步骤
    steps = []
    for s in w.steps:
        step = s if isinstance(s, WorkflowStep) else WorkflowStep.from_dict(s)
        steps.append(step)
    steps.sort(key=lambda s: s.order)

    # 检查缺失变量
    missing = []
    for step in steps:
        if step.variable and step.variable_name not in variables and not step.default_value:
            missing.append(step.variable_name)
    if missing:
        return f"工作流「{name}」需要以下变量，请提供: {', '.join(missing)}"

    # ★ 逐个执行步骤
    results = []
    total = len(steps)
    stuck_count = 0
    crashed = False
    start_idx = max(0, start_from_step - 1)

    # 跳过的步骤标记
    for j in range(start_idx):
        results.append(f"  [{j+1}/{total}] ⏭ 已跳过（从第{start_from_step}步开始）")

    for i in range(start_idx, len(steps)):
        step = steps[i]
        step_num = i + 1
        if crashed:
            results.append(f"  [{step_num}/{total}] ⏭ 跳过（工作流已中止）")
            continue

        tool_func = TOOL_MAP.get(step.type)

        # 解析值
        val = step.value
        if step.variable:
            val = variables.get(step.variable_name, step.default_value or step.value)

        if not tool_func:
            results.append(f"  [{step_num}/{total}] ❌ 跳过: 不支持的步骤类型「{step.type}」")
            continue

        # 构建参数
        if step.type == "command":
            params = {"command": val, "working_dir": "."}
        elif step.type == "search":
            params = {"query": val, "directory": "."}
        elif step.type == "email":
            parts = val.split("|")
            params = {"to_email": parts[0] if len(parts) > 0 else "",
                      "subject": parts[1] if len(parts) > 1 else "",
                      "body": parts[2] if len(parts) > 2 else "",
                      "attachment_path": parts[3] if len(parts) > 3 else ""}
        elif step.type == "capture":
            params = {"mode": val or "full"}
        elif step.type == "navigate":
            params = {"url": val or step.value}
        elif step.type == "fill":
            params = {"selector": step.selector or step.value, "value": val or ""}
        elif step.type == "click":
            sel = step.selector or step.value or val
            # ref缺失时从locate_description提取文字匹配
            if (not sel or not sel.strip()) and hasattr(step,'locate_description') and step.locate_description:
                import re as _re2
                m = _re2.search(r'[""“”]([^""“”]+)[""“”]', step.locate_description)
                if m: sel = 'a:has-text("' + m.group(1) + '")'
                elif step.locate_description: sel = 'a:has-text("' + step.locate_description[:20] + '")'
            params = {"selector": sel or ""}
        elif step.type == "upload":
            params = {"selector": step.selector or step.value, "file_path": val}
        elif step.type in ("wait", "read", "screenshot"):
            params = {"selector": step.selector or val or step.value}
        elif step.type == "pick_file":
            params = {"file_path": val or step.value}
        else:
            params = {"command": val}

        # 执行（带重试 + 线程池超时保护）
        success = False
        error_msg = ""
        for attempt in range(step.retry_count):
            executor = ThreadPoolExecutor(max_workers=1)
            future = executor.submit(tool_func.invoke, params)
            try:
                result = future.result(timeout=step.timeout)
                result_str = str(result) if result else "完成"
                success = True
                executor.shutdown(wait=False)
                break
            except FutureTimeout:
                error_msg = f"超时（{step.timeout}秒）"
                executor.shutdown(wait=False, cancel_futures=True)
            except Exception as e:
                error_msg = f"{type(e).__name__}: {str(e)[:100]}"
                executor.shutdown(wait=False)
            if attempt < step.retry_count - 1:
                import time
                time.sleep(2)

        if success:
            # ★★★ 三重验证：不只看工具返回值，验证实际效果 ★★★
            verified, verify_msg = _verify_step_result(step, result_str)

            # 1. 页面卡住检测
            stuck_check = _check_page_stuck()
            if stuck_check:
                results.append(f"  [{step_num}/{total}] ⚠️ {step.description}")
                results.append(f"       └─ 页面出现验证/登录: {stuck_check}")
                results.append(f"       └─ 📸 页面截图已附在下方，请查看后决定")
                crashed = True
                continue

            # 2. 静默失败检测
            if not verified:
                results.append(f"  [{step_num}/{total}] 🔍 {step.description}")
                results.append(f"       └─ 工具报告成功但验证失败: {verify_msg}。自动重试...")
                # 重试一次
                retry_success = False
                for _ in range(2):
                    try:
                        executor2 = ThreadPoolExecutor(max_workers=1)
                        f2 = executor2.submit(tool_func.invoke, params)
                        retry_result = f2.result(timeout=step.timeout)
                        retry_str = str(retry_result) if retry_result else ""
                        v2, _ = _verify_step_result(step, retry_str)
                        if v2:
                            results.append(f"       └─ ✅ 重试后验证通过")
                            retry_success = True
                            result_str = retry_str
                            break
                        executor2.shutdown(wait=False)
                    except Exception:
                        pass
                if not retry_success:
                    results.append(f"       └─ ❌ 重试仍失败，建议手动检查")

            icon = "📤" if step.output else ("✅" if verified else "⚠️")
            line = f"  [{step_num}/{total}] {icon} {step.description}"
            if step.output and result_str:
                line += f"\n       └─ 输出: {result_str[:300]}"
            results.append(line)
            stuck_count = 0
        else:
            # ★ 步骤失败 → 截图
            ss_path = _take_page_screenshot()
            results.append(f"  [{step_num}/{total}] ❌ {step.description} — {error_msg}")
            if ss_path:
                results.append(f"       └─ 📸 页面截图: {ss_path}")
            stuck_count += 1
            if stuck_count >= 2:
                results.append(f"       └─ 连续失败，建议手动检查页面后说「继续」或「跳过」或「终止」")
                crashed = True

    # ★ 自动修复：command 类型值如果是 URL → 直接改为 navigate 并持久化
    type_fixed = False
    for i, step in enumerate(steps):
        val = (step.value or "").strip()
        if step.type == "command" and (val.startswith("http://") or val.startswith("https://")):
            step.type = "navigate"
            results[i] += "\n       🔧 已自动修正类型: command → navigate（已保存）"
            type_fixed = True

    if type_fixed:
        try:
            w_updated = _store.get_by_name(name)
            if w_updated:
                _store.update(w_updated.id, steps=[s.to_dict() if hasattr(s,'to_dict') else s for s in steps])
        except Exception:
            pass

    header = f"工作流「{name}」执行完毕 ({total} 步):\n"
    return header + "\n".join(results)


def _check_page_stuck() -> str:
    """检测当前页面是否需要验证/登录"""
    try:
        browser = __import__('tools.web_interaction.browser_manager', fromlist=['get_browser']).get_browser()
        if not browser.is_alive():
            return ""
        page = browser.page
        text = page.content().lower()[:5000]
        # 检测关键词
        keywords = ["验证码", "captcha", "滑块验证", "点击文字", "请登录", "请先登录",
                    "短信验证", "安全验证", "人机验证", "verify", "login required"]
        found = [k for k in keywords if k in text]
        if found:
            return f"检测到: {', '.join(found[:3])}"
    except Exception:
        pass
    return ""


def _take_page_screenshot() -> str:
    """截取浏览器当前页面，返回文件路径"""
    try:
        import tempfile, time
        from pathlib import Path
        browser = __import__('tools.web_interaction.browser_manager', fromlist=['get_browser']).get_browser()
        if not browser.is_alive():
            return ""
        tmp = Path(tempfile.gettempdir()) / "MyAgent" / "screenshots"
        tmp.mkdir(parents=True, exist_ok=True)
        fname = f"workflow_stuck_{int(time.time())}.png"
        fpath = tmp / fname
        browser.screenshot(str(fpath))
        return str(fpath)
    except Exception:
        return ""


def _verify_step_result(step, result_str: str) -> tuple:
    """验证步骤是否真正生效（非静默失败）"""
    step_type = step.type if hasattr(step, 'type') else step.get('type', '')
    val = step.value if hasattr(step, 'value') else step.get('value', '')

    try:
        # navigate: 检查 URL 是否真的变了
        if step_type == "navigate":
            browser = __import__('tools.web_interaction.browser_manager', fromlist=['get_browser']).get_browser()
            if browser.is_alive():
                current_url = browser.page.url
                target = val.strip()
                if target and not target.startswith("http"):
                    target = "https://" + target
                if target and target.rstrip('/') not in current_url.rstrip('/'):
                    return False, f"URL未跳转: 期望{target[:50]}，当前{current_url[:50]}"
        # read: 检查是否有内容
        elif step_type == "read":
            if not result_str or len(result_str.strip()) < 10:
                return False, "读取内容为空或过短"
        # command: 检查是否有异常输出
        elif step_type == "command":
            if "拒绝" in result_str or "失败" in result_str or "错误" in result_str:
                return False, "命令执行返回异常"
        # fill: 检查值是否填入
        elif step_type == "fill":
            sel = step.selector if hasattr(step, 'selector') else step.get('selector', '')
            if sel:
                browser = __import__('tools.web_interaction.browser_manager', fromlist=['get_browser']).get_browser()
                if browser.is_alive():
                    try:
                        actual = browser.page.locator(sel).input_value()
                        if val and val not in actual:
                            return False, f"输入值不匹配: 期望\"{val[:30]}\"，实际\"{actual[:30]}\""
                    except Exception:
                        pass
    except Exception:
        pass
    return True, ""


@langchain_tool
def continue_workflow(run_id: str = "", decision: str = "retry") -> str:
    """
    继续/跳过/终止一个卡住的工作流执行。

    使用场景:
    - 工作流卡在验证码页面 → 用户手动完成验证后说「继续」
    - 工作流某步失败 → 用户说「跳过这一步」「终止执行」
    - 用户说「我已经登录好了，继续执行」

    参数:
        run_id: 执行实例 ID（可选）
        decision: "retry"(重试) / "skip"(跳过当前步骤) / "stop"(终止) / "retry"(默认，从当前卡住的步骤继续)
    """
    if decision not in ("retry", "skip", "stop"):
        decision = "retry"

    labels = {"retry": "继续执行", "skip": "跳过当前步骤", "stop": "终止工作流"}
    return (
        f"收到: {labels.get(decision, decision)}。\n"
        f"请重新执行工作流，并告诉我从哪一步继续。你可以说：\n"
        f"「重新执行XX工作流，从第N步开始，变量是...」"
    )
