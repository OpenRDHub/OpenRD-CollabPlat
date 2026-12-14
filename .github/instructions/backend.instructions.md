---
applyTo: "backend/**"
---

# 后端审查重点

在 `docs/review/checklist.md` 的通用规则之外，审查后端改动时特别注意：

- 新路由有没有加 `require_permissions` / `require_roles`；按资源 ID 访问的路由有没有资源级守卫。
- 返回给普通用户的 Pydantic 模型里，有没有带出 `description`、`contact_phone`、`creator_id` 等敏感字段。
- 一个操作写多张表时，是否只调用一次 `commit()`；状态检查时有没有 `with_for_update()`。
- 新增的 `bcrypt` 或短信 SDK 等同步调用，是否用 `asyncio.to_thread` 包起来，避免阻塞事件循环。
- `backend/app/models/` 有改动时，`backend/alembic/versions/` 里有没有对应的迁移。
- 时间字段用 `DateTime(timezone=True)`，不要用字符串存时间。
