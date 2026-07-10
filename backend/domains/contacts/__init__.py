"""
通讯录领域模块 — 联系人数据模型、存储与管理
"""
from backend.domains.contacts.models import Contact
from backend.domains.contacts.store import ContactStore
from backend.domains.contacts.manager import ContactManager, get_contact_manager

__all__ = ["Contact", "ContactStore", "ContactManager", "get_contact_manager"]
