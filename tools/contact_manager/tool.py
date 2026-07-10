"""
通讯录管理工具 — Agent 可通过自然语言增删改查联系人

提供 7 个 @langchain_tool 函数:
  add_contact         — 添加联系人
  find_contact        — 搜索联系人
  list_contacts       — 列出联系人
  delete_contact      — 删除联系人
  update_contact      — 更新联系人信息
  list_contact_groups — 列出所有分组
  get_group_members   — 获取分组成员（群发前使用）
"""
from typing import Optional

from langchain_core.tools import tool as langchain_tool

from backend.core.executor.base import ToolInterface, ToolResult
from backend.domains.contacts.manager import get_contact_manager


class ContactManagerTool(ToolInterface):
    """通讯录管理工具（统一入口，供 ToolInterface 使用）"""

    def get_name(self) -> str:
        return "manage_contacts"

    def get_description(self) -> str:
        return (
            "管理你的个人通讯录。支持添加、查找、列出、更新、删除联系人，以及管理分组。\n"
            "使用场景：用户说「把王总加到通讯录」「通讯录里有哪些人」「删除李四」等。"
        )

    def get_parameters_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add", "find", "list", "delete", "update", "list_groups", "get_group_members"],
                    "description": "操作类型",
                },
                "name": {"type": "string", "description": "联系人姓名"},
                "email": {"type": "string", "description": "邮箱地址"},
                "group": {"type": "string", "description": "分组名称"},
                "query": {"type": "string", "description": "搜索关键词"},
                "contact_id": {"type": "string", "description": "联系人ID"},
            },
            "required": ["action"],
        }

    def execute(self, action: str, **kwargs) -> ToolResult:
        manager = get_contact_manager()
        try:
            if action == "add":
                c = manager.add_contact(
                    name=kwargs.get("name", ""),
                    email=kwargs.get("email", ""),
                    group=kwargs.get("group", ""),
                    phone=kwargs.get("phone", ""),
                    notes=kwargs.get("notes", ""),
                )
                return ToolResult(
                    success=True,
                    output=f"已添加联系人「{c.name}」({c.email})" + (f" → {c.group}" if c.group else ""),
                    metadata={"contact": c.to_dict()},
                )

            elif action == "find":
                q = kwargs.get("query", "")
                results = manager.find_contact(q) if q else manager.list_contacts()
                if not results:
                    return ToolResult(success=True, output=f"未找到与「{q}」匹配的联系人。")
                lines = [f"搜索「{q}」找到 {len(results)} 个联系人:"]
                for c in results:
                    info = f"  [{c.id}] {c.name} — {c.email}"
                    if c.group:
                        info += f" ({c.group})"
                    if c.phone:
                        info += f" 电话:{c.phone}"
                    lines.append(info)
                return ToolResult(success=True, output="\n".join(lines))

            elif action == "list":
                group = kwargs.get("group", "")
                results = manager.list_contacts(group=group) if group else manager.list_contacts()
                if not results:
                    hint = f"分组「{group}」中没有联系人" if group else "通讯录为空"
                    return ToolResult(success=True, output=hint + "。可以用 add_contact 添加联系人。")
                lines = [f"通讯录共 {len(results)} 位联系人:" if not group else f"「{group}」分组共 {len(results)} 人:"]
                for c in results:
                    info = f"  [{c.id}] {c.name} — {c.email}"
                    if c.group:
                        info += f" ({c.group})"
                    if c.phone:
                        info += f" 电话:{c.phone}"
                    lines.append(info)
                return ToolResult(success=True, output="\n".join(lines))

            elif action == "delete":
                cid = kwargs.get("contact_id", "")
                name = kwargs.get("name", "")
                if cid:
                    manager.delete_contact(cid)
                    return ToolResult(success=True, output=f"已删除联系人 {cid}")
                elif name:
                    manager.delete_contact_by_name(name)
                    return ToolResult(success=True, output=f"已删除联系人「{name}」")
                else:
                    return ToolResult(success=False, output="", error="请提供要删除的联系人 ID 或姓名")

            elif action == "update":
                cid = kwargs.get("contact_id", "")
                if not cid:
                    return ToolResult(success=False, output="", error="请提供联系人 ID")
                fields = {k: v for k, v in kwargs.items()
                          if k in ("name", "email", "phone", "notes", "group")
                          and v is not None}
                c = manager.update_contact(cid, **fields)
                return ToolResult(success=True, output=f"已更新联系人「{c.name}」")

            elif action == "list_groups":
                groups = manager.list_groups()
                if not groups:
                    return ToolResult(success=True, output="暂无分组。添加联系人时指定分组即可创建。")
                return ToolResult(
                    success=True,
                    output=f"现有 {len(groups)} 个分组: " + ", ".join(groups),
                )

            elif action == "get_group_members":
                group = kwargs.get("group", "")
                if not group:
                    return ToolResult(success=False, output="", error="请提供分组名称")
                members = manager.get_group_members(group)
                if not members:
                    return ToolResult(success=True, output=f"分组「{group}」中没有联系人。")
                emails = [m.email for m in members]
                lines = [f"「{group}」分组共 {len(members)} 人:"]
                for m in members:
                    lines.append(f"  {m.name} — {m.email}")
                lines.append(f"\n群发邮箱列表: {'; '.join(emails)}")
                return ToolResult(success=True, output="\n".join(lines))

            else:
                return ToolResult(success=False, output="", error=f"不支持的操作: {action}")

        except ValueError as e:
            return ToolResult(success=False, output="", error=str(e))
        except Exception as e:
            return ToolResult(success=False, output="", error=f"操作失败: {e}")


# ------------------------------------------------------------------
# 全局实例
# ------------------------------------------------------------------
_tool_instance = ContactManagerTool()

# ------------------------------------------------------------------
# 7 个 LangChain @tool 函数
# ------------------------------------------------------------------

@langchain_tool
def add_contact(
    name: str,
    email: str,
    group: str = "",
    phone: str = "",
    notes: str = "",
) -> str:
    """
    向通讯录中添加一个新联系人。

    使用场景:
    - 用户说「把王总加到通讯录，邮箱 wang@company.com，分组董事会」
    - 用户说「添加联系人张三 zhang@test.com」

    参数:
        name: 联系人姓名（必填）
        email: 邮箱地址（必填）
        group: 分组名称，如"董事会""同事""客户""老师"（可选）
        phone: 电话号码（可选）
        notes: 备注信息（可选）
    """
    result = _tool_instance.execute(
        action="add", name=name, email=email, group=group,
        phone=phone, notes=notes,
    )
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def find_contact(query: str) -> str:
    """
    在通讯录中搜索联系人。支持按姓名、邮箱、分组、电话号码搜索。

    使用场景:
    - 用户说「找王总的联系方式」
    - 用户说「查一下张三的邮箱」
    - 用户说「有没有李经理的电话」

    参数:
        query: 搜索关键词（姓名/邮箱/分组均可）
    """
    result = _tool_instance.execute(action="find", query=query)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def list_contacts(group: str = "") -> str:
    """
    列出通讯录中的联系人。可指定分组筛选。

    使用场景:
    - 用户说「通讯录里有哪些人」
    - 用户说「列出董事会分组的所有人」
    - 用户说「看看我有多少联系人」

    参数:
        group: 可选，按分组筛选。不填则列出全部联系人。
    """
    result = _tool_instance.execute(action="list", group=group)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def delete_contact(contact_identifier: str) -> str:
    """
    从通讯录中删除一个联系人。

    使用场景:
    - 用户说「把李四从通讯录删除」
    - 用户说「删除联系人 abc12345」

    参数:
        contact_identifier: 联系人姓名（精确匹配）或联系人ID
    """
    # 判断是 ID 还是姓名：
    # ID 通常为 8 位 ASCII 字母数字（由 uuid4()[:8] 生成）
    cid = contact_identifier.strip()
    is_likely_id = (
        len(cid) <= 12
        and cid.isascii()
        and all(c.isalnum() for c in cid)
    )
    if is_likely_id:
        result = _tool_instance.execute(action="delete", contact_id=cid)
    else:
        result = _tool_instance.execute(action="delete", name=cid)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def update_contact(
    contact_identifier: str,
    name: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
    group: Optional[str] = None,
    notes: Optional[str] = None,
) -> str:
    """
    更新通讯录中联系人的信息。

    使用场景:
    - 用户说「王总电话改成 13900001111」
    - 用户说「把张三移到董事会分组」

    参数:
        contact_identifier: 联系人姓名或ID
        name: 新的姓名（可选）
        email: 新的邮箱（可选）
        phone: 新的电话（可选）
        group: 新的分组（可选）
        notes: 新的备注（可选）
    """
    # 先找到联系人
    contacts = get_contact_manager().find_contact(contact_identifier)
    if not contacts:
        return f"[失败] 未找到联系人: {contact_identifier}"
    cid = contacts[0].id

    fields = {}
    for key in ("name", "email", "phone", "group", "notes"):
        val = locals().get(key)
        if val is not None:
            fields[key] = val

    if not fields:
        return "[失败] 请提供要更新的字段"

    result = _tool_instance.execute(action="update", contact_id=cid, **fields)
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def list_contact_groups() -> str:
    """
    列出通讯录中所有的分组名称。

    使用场景:
    - 用户说「我有哪些分组」
    - 在群发邮件前了解有哪些分组可选
    """
    result = _tool_instance.execute(action="list_groups")
    return result.output if result.success else f"[失败] {result.error}"


@langchain_tool
def get_group_members(group: str) -> str:
    """
    获取指定分组中所有联系人的信息（包括邮箱列表）。

    重要：当用户说「发给XX分组所有人」时，先调用此函数获取该分组的邮箱列表，
    然后逐个发送或告知用户分组成员邮箱。

    使用场景:
    - 用户说「董事会都有谁」
    - 用户说「给董事会所有人发邮件」→ 先调用这个获取名单

    参数:
        group: 分组名称，如"董事会""同事""客户"
    """
    result = _tool_instance.execute(action="get_group_members", group=group)
    return result.output if result.success else f"[失败] {result.error}"
