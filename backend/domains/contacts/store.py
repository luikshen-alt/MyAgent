"""
联系人 JSON 持久化存储 — 线程安全

存储文件: storage/contacts.json
格式: {"contacts": {"<id>": {...}}, "group_index": {"<group>": ["<id>", ...]}}
"""
import json
import os
import threading
from pathlib import Path
from typing import Optional

from backend.domains.contacts.models import Contact


class ContactStore:
    """线程安全的联系人 JSON 文件存储"""

    def __init__(self, file_path: str = "storage/contacts.json"):
        self._file_path = Path(file_path)
        self._lock = threading.Lock()
        self._contacts: dict[str, Contact] = {}
        self._group_index: dict[str, set[str]] = {}
        self._ensure_dir()
        self._load()

    # ------------------------------------------------------------------
    # 文件读写
    # ------------------------------------------------------------------

    def _ensure_dir(self):
        """确保存储目录存在"""
        self._file_path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self):
        """从 JSON 文件加载数据"""
        if not self._file_path.exists():
            return

        try:
            with open(self._file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            return

        contacts_raw = data.get("contacts", {})
        self._contacts = {}
        for cid, cdata in contacts_raw.items():
            contact = Contact.from_dict(cdata)
            self._contacts[cid] = contact

        self._rebuild_index()

    def _save(self):
        """保存数据到 JSON 文件"""
        self._rebuild_index()

        payload = {
            "contacts": {cid: c.to_dict() for cid, c in self._contacts.items()},
            "group_index": {g: sorted(list(ids)) for g, ids in self._group_index.items()},
        }

        # 原子写入：先写临时文件，再替换
        tmp_path = self._file_path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, self._file_path)

    def _rebuild_index(self):
        """从 contacts 重建分组索引"""
        self._group_index = {}
        for contact in self._contacts.values():
            for g in contact.groups:
                if g not in self._group_index:
                    self._group_index[g] = set()
                self._group_index[g].add(contact.id)
            if contact.group and contact.group not in self._group_index:
                self._group_index[contact.group] = set()
                self._group_index[contact.group].add(contact.id)

    # ------------------------------------------------------------------
    # CRUD 操作（带锁）
    # ------------------------------------------------------------------

    def create(self, contact: Contact) -> Contact:
        with self._lock:
            self._contacts[contact.id] = contact
            self._save()
        return contact

    def get(self, contact_id: str) -> Optional[Contact]:
        with self._lock:
            return self._contacts.get(contact_id)

    def get_by_email(self, email: str) -> Optional[Contact]:
        email_lower = email.strip().lower()
        with self._lock:
            for c in self._contacts.values():
                if c.email == email_lower:
                    return c
        return None

    def list_all(self) -> list[Contact]:
        with self._lock:
            return sorted(
                self._contacts.values(),
                key=lambda c: c.updated_at,
                reverse=True,
            )

    def search(self, query: str) -> list[Contact]:
        """按姓名/邮箱/分组/电话 子串搜索（不区分大小写）"""
        q = query.strip().lower()
        if not q:
            return self.list_all()

        with self._lock:
            results = []
            for c in self._contacts.values():
                if (q in c.name.lower()
                        or q in c.email.lower()
                        or q in c.group.lower()
                        or q in c.phone
                        or any(q in g.lower() for g in c.groups)):
                    results.append(c)
            results.sort(key=lambda c: c.updated_at, reverse=True)
            return results

    def get_by_group(self, group: str) -> list[Contact]:
        with self._lock:
            ids = self._group_index.get(group, set())
            return [self._contacts[cid] for cid in ids if cid in self._contacts]

    def update(self, contact_id: str, updates: dict) -> Optional[Contact]:
        import time
        with self._lock:
            contact = self._contacts.get(contact_id)
            if not contact:
                return None

            allowed = {"name", "email", "phone", "notes", "group", "groups"}
            for key, value in updates.items():
                if key in allowed:
                    setattr(contact, key, value)

            contact.updated_at = time.time()

            # 同步 groups 和 group 字段
            if "group" in updates and contact.group and contact.group not in contact.groups:
                contact.groups.insert(0, contact.group)

            self._save()
            return contact

    def delete(self, contact_id: str) -> bool:
        with self._lock:
            if contact_id not in self._contacts:
                return False
            del self._contacts[contact_id]
            self._save()
            return True

    # ------------------------------------------------------------------
    # 分组操作
    # ------------------------------------------------------------------

    def list_groups(self) -> list[str]:
        with self._lock:
            return sorted(self._group_index.keys())

    def get_group_members(self, group: str) -> list[Contact]:
        return self.get_by_group(group)

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._contacts)
