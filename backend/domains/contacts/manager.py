"""
联系人业务逻辑层 — 校验、去重、单例
"""
import re
from typing import Optional

from backend.domains.contacts.models import Contact
from backend.domains.contacts.store import ContactStore

# 简易邮箱格式校验
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ContactManager:
    """联系人管理器 — 封装业务规则"""

    def __init__(self, store: Optional[ContactStore] = None):
        self.store = store or ContactStore()

    # ------------------------------------------------------------------
    # 增删改查
    # ------------------------------------------------------------------

    def add_contact(
        self,
        name: str,
        email: str,
        group: str = "",
        phone: str = "",
        notes: str = "",
        groups: Optional[list[str]] = None,
    ) -> Contact:
        """添加联系人"""
        name = name.strip()
        email = email.strip().lower()
        group = group.strip()
        phone = phone.strip()
        notes = notes.strip()

        # 校验必填
        if not name:
            raise ValueError("联系人姓名不能为空")
        if not email:
            raise ValueError("邮箱地址不能为空")
        if not _EMAIL_RE.match(email):
            raise ValueError(f"邮箱格式不正确: {email}")

        # 检查重复
        existing = self.store.get_by_email(email)
        if existing:
            raise ValueError(f"邮箱 {email} 已被「{existing.name}」使用，请勿重复添加")

        contact = Contact.create(
            name=name, email=email, group=group,
            phone=phone, notes=notes, groups=groups,
        )
        return self.store.create(contact)

    def find_contact(self, query: str) -> list[Contact]:
        """搜索联系人（按姓名/邮箱/分组/电话）"""
        return self.store.search(query)

    def list_contacts(self, group: str = "") -> list[Contact]:
        """列出联系人，可按分组筛选"""
        if group:
            return self.store.get_by_group(group)
        return self.store.list_all()

    def get_contact(self, contact_id: str) -> Optional[Contact]:
        """获取单个联系人"""
        return self.store.get(contact_id)

    def update_contact(self, contact_id: str, **kwargs) -> Contact:
        """更新联系人字段"""
        contact = self.store.get(contact_id)
        if not contact:
            raise ValueError(f"联系人不存在: {contact_id}")

        # 如果修改了邮箱，检查重复
        new_email = kwargs.get("email", "").strip().lower()
        if new_email and new_email != contact.email:
            if not _EMAIL_RE.match(new_email):
                raise ValueError(f"邮箱格式不正确: {new_email}")
            existing = self.store.get_by_email(new_email)
            if existing and existing.id != contact_id:
                raise ValueError(f"邮箱 {new_email} 已被「{existing.name}」使用")

        updated = self.store.update(contact_id, kwargs)
        if not updated:
            raise ValueError(f"更新失败: {contact_id}")
        return updated

    def delete_contact(self, contact_id: str) -> bool:
        """删除联系人"""
        if not self.store.get(contact_id):
            raise ValueError(f"联系人不存在: {contact_id}")
        return self.store.delete(contact_id)

    def delete_contact_by_name(self, name: str) -> bool:
        """按姓名删除联系人（Agent 友好）"""
        matches = self.store.search(name)
        exact = [c for c in matches if c.name == name]
        target = exact[0] if exact else (matches[0] if matches else None)
        if not target:
            raise ValueError(f"未找到联系人: {name}")
        return self.store.delete(target.id)

    # ------------------------------------------------------------------
    # 分组操作
    # ------------------------------------------------------------------

    def list_groups(self) -> list[str]:
        return self.store.list_groups()

    def get_group_members(self, group: str) -> list[Contact]:
        return self.store.get_group_members(group)

    def get_group_emails(self, group: str) -> list[str]:
        """获取分组成员的所有邮箱（供群发使用）"""
        members = self.store.get_group_members(group)
        return [m.email for m in members]


# ------------------------------------------------------------------
# 单例
# ------------------------------------------------------------------

_manager: Optional[ContactManager] = None


def get_contact_manager() -> ContactManager:
    """获取 ContactManager 单例"""
    global _manager
    if _manager is None:
        _manager = ContactManager()
    return _manager
