"""
通讯录管理工具 — Agent 自然语言管理联系人
"""
from tools.contact_manager.tool import (
    ContactManagerTool,
    add_contact,
    find_contact,
    list_contacts,
    delete_contact,
    update_contact,
    list_contact_groups,
    get_group_members,
)

__all__ = [
    "ContactManagerTool",
    "add_contact", "find_contact", "list_contacts", "delete_contact",
    "update_contact", "list_contact_groups", "get_group_members",
]
