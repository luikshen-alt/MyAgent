"""
通讯录 REST API 控制器

提供 7 个端点:
  POST   /api/contacts          — 创建联系人
  GET    /api/contacts          — 列表/搜索
  GET    /api/contacts/{id}     — 获取详情
  PUT    /api/contacts/{id}     — 更新联系人
  DELETE /api/contacts/{id}     — 删除联系人
  GET    /api/groups            — 列出所有分组
  GET    /api/groups/{name}/members — 获取分组成员
"""
import json
from fastapi import Request
from fastapi.responses import JSONResponse

from backend.domains.contacts.manager import get_contact_manager


def _parse_body(request: Request) -> dict:
    """解析请求体，带编码兼容处理"""
    try:
        return request.json()
    except (UnicodeDecodeError, json.JSONDecodeError):
        # 回退：尝试 GBK / UTF-8 解码
        pass
    raise json.JSONDecodeError("无法解析请求体", "", 0)


# ------------------------------------------------------------------
# 联系人 CRUD
# ------------------------------------------------------------------

async def create_contact(request: Request):
    """POST /api/contacts — 创建联系人"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"success": False, "message": "请求格式错误，需要 JSON 格式"},
            status_code=400,
        )

    name = (body.get("name") or "").strip()
    email = (body.get("email") or "").strip()

    if not name:
        return JSONResponse({"success": False, "message": "联系人姓名不能为空"}, status_code=400)
    if not email:
        return JSONResponse({"success": False, "message": "邮箱地址不能为空"}, status_code=400)

    try:
        manager = get_contact_manager()
        contact = manager.add_contact(
            name=name,
            email=email,
            group=(body.get("group") or "").strip(),
            phone=(body.get("phone") or "").strip(),
            notes=(body.get("notes") or "").strip(),
            groups=body.get("groups"),
        )
        return {"success": True, "contact": contact.to_dict()}
    except ValueError as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"服务内部错误: {e}"},
            status_code=500,
        )


async def list_contacts(request: Request):
    """GET /api/contacts?search=&group= — 列表/搜索"""
    search = request.query_params.get("search", "").strip()
    group = request.query_params.get("group", "").strip()

    try:
        manager = get_contact_manager()
        if search:
            contacts = manager.find_contact(search)
        elif group:
            contacts = manager.list_contacts(group=group)
        else:
            contacts = manager.list_contacts()

        return {
            "success": True,
            "contacts": [c.to_dict() for c in contacts],
            "count": len(contacts),
        }
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"查询失败: {e}"},
            status_code=500,
        )


async def get_contact(contact_id: str):
    """GET /api/contacts/{id} — 获取详情"""
    try:
        manager = get_contact_manager()
        contact = manager.get_contact(contact_id)
        if not contact:
            return JSONResponse(
                {"success": False, "message": f"联系人不存在: {contact_id}"},
                status_code=404,
            )
        return {"success": True, "contact": contact.to_dict()}
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"查询失败: {e}"},
            status_code=500,
        )


async def update_contact(contact_id: str, request: Request):
    """PUT /api/contacts/{id} — 更新联系人"""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            {"success": False, "message": "请求格式错误"},
            status_code=400,
        )

    allowed = {"name", "email", "phone", "notes", "group", "groups"}
    updates = {k: v for k, v in body.items() if k in allowed and v is not None}
    if not updates:
        return JSONResponse(
            {"success": False, "message": "没有需要更新的字段"},
            status_code=400,
        )

    try:
        manager = get_contact_manager()
        contact = manager.update_contact(contact_id, **updates)
        return {"success": True, "contact": contact.to_dict()}
    except ValueError as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"更新失败: {e}"},
            status_code=500,
        )


async def delete_contact(contact_id: str):
    """DELETE /api/contacts/{id} — 删除联系人"""
    try:
        manager = get_contact_manager()
        manager.delete_contact(contact_id)
        return {"success": True, "message": f"联系人 {contact_id} 已删除"}
    except ValueError as e:
        return JSONResponse({"success": False, "message": str(e)}, status_code=404)
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"删除失败: {e}"},
            status_code=500,
        )


# ------------------------------------------------------------------
# 分组管理
# ------------------------------------------------------------------

async def list_groups():
    """GET /api/groups — 列出所有分组"""
    try:
        manager = get_contact_manager()
        groups = manager.list_groups()
        return {"success": True, "groups": groups, "count": len(groups)}
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"查询失败: {e}"},
            status_code=500,
        )


async def get_group_members(name: str):
    """GET /api/groups/{name}/members — 获取分组成员"""
    try:
        manager = get_contact_manager()
        members = manager.get_group_members(name)
        return {
            "success": True,
            "group": name,
            "members": [m.to_dict() for m in members],
            "emails": [m.email for m in members],
            "count": len(members),
        }
    except Exception as e:
        return JSONResponse(
            {"success": False, "message": f"查询失败: {e}"},
            status_code=500,
        )
