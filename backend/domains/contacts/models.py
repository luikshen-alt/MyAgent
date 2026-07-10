"""
联系人数据模型
"""
import uuid
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Contact:
    """通讯录联系人"""
    id: str
    name: str
    email: str
    phone: str = ""
    notes: str = ""
    group: str = ""              # 主分组（兼容旧版）
    groups: list[str] = field(default_factory=list)  # 多分组支持
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "notes": self.notes,
            "group": self.group,
            "groups": self.groups,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Contact":
        return cls(
            id=data.get("id", ""),
            name=data.get("name", ""),
            email=data.get("email", ""),
            phone=data.get("phone", ""),
            notes=data.get("notes", ""),
            group=data.get("group", ""),
            groups=data.get("groups", []),
            created_at=data.get("created_at", 0.0),
            updated_at=data.get("updated_at", 0.0),
        )

    @classmethod
    def create(cls, name: str, email: str, group: str = "",
               phone: str = "", notes: str = "",
               groups: Optional[list[str]] = None) -> "Contact":
        """工厂方法：创建新联系人，自动填充 id 和时间戳"""
        now = time.time()
        all_groups = list(groups) if groups else []
        if group and group not in all_groups:
            all_groups.insert(0, group)
        return cls(
            id=str(uuid.uuid4())[:8],
            name=name.strip(),
            email=email.strip().lower(),
            phone=phone.strip(),
            notes=notes.strip(),
            group=group.strip(),
            groups=all_groups,
            created_at=now,
            updated_at=now,
        )
