import json
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.demand import Demand
from app.models.task import Task, TaskProgress, TaskStage
from app.models.team import TaskMember
from app.models.user import User
from app.services.file import bind_files
from app.services.task_status import apply_task_status


# 已移除「待处理(team_ready)」环节：招募中(recruiting) 组队完成后直接进入 解决中(in_progress)。
# 兼容历史数据：存量 team_ready 任务在界面上即「解决中」，流转能力与 in_progress 一致，
# 含重新招募回退（in_progress / team_ready → recruiting，需 1-500 字原因，由队长/负责人手动发起）。
VALID_STATUS_TRANSITIONS = {
    "recruiting": ["in_progress", "closed"],
    "team_ready": ["in_progress", "pending_acceptance", "recruiting", "closed"],
    "in_progress": ["pending_acceptance", "recruiting", "closed"],
    "pending_acceptance": ["completed", "in_progress", "closed"],
    "completed": [],
    "closed": [],
}

# 提交进度允许的任务状态（待处理已合并进解决中）
PROGRESS_ALLOWED_STATUSES = ("in_progress", "pending_acceptance", "team_ready")

# 列表筛选别名：按「解决中」筛选时需同时命中存量 team_ready 任务（界面上二者同显示为「解决中」）
STATUS_FILTER_ALIASES: dict[str, tuple[str, ...]] = {
    "in_progress": ("in_progress", "team_ready"),
}

STAGE_DEMAND_PROGRESS = {
    TaskStage.TEAM: 25,
    TaskStage.DEVELOP: 50,
    TaskStage.BETA: 75,
    TaskStage.OPEN_SOURCE: 100,
}


class ProgressConflictError(Exception):
    pass


class ProgressStatusError(Exception):
    pass


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


async def generate_task_id(db: AsyncSession) -> str:
    result = await db.execute(text("SELECT nextval('task_id_seq')"))
    seq_val = result.scalar_one()
    return f"TASK-{seq_val:04d}"


async def create_task(
    db: AsyncSession,
    *,
    demand_id: str | None = None,
    title: str,
    description: str | None = None,
    task_type: str | None = None,
    priority: str = "medium",
    scope: str | None = None,
    acceptance_criteria: str | None = None,
    planned_end_time: str | None = None,
    owner_id: str | None = None,
    leader_id: str | None = None,
) -> Task:
    task_id = await generate_task_id(db)
    task = Task(
        id=task_id,
        demand_id=demand_id,
        title=title,
        description=description,
        task_type=task_type,
        priority=priority,
        scope=scope,
        acceptance_criteria=acceptance_criteria,
        planned_end_time=planned_end_time,
        owner_id=owner_id,
        leader_id=leader_id,
        status="recruiting",
        team_status="forming",
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)
    return task


async def list_tasks(
    db: AsyncSession,
    *,
    status: str | None = None,
    team_status: str | None = None,
    deleted: bool = False,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Task], int]:
    base = select(Task).where(Task.is_deleted == int(deleted))
    if status:
        # 存量 team_ready 任务在界面上即「解决中」，按解决中筛选时需一并命中，避免历史任务被漏掉。
        matched = STATUS_FILTER_ALIASES.get(status, (status,))
        base = base.where(Task.status.in_(matched))
    if team_status:
        base = base.where(Task.team_status == team_status)
    if keyword:
        like = f"%{keyword}%"
        base = base.where(
            or_(
                Task.title.ilike(like), Task.id.ilike(like),
                Task.demand_id.ilike(like), Task.description.ilike(like),
            )
        )

    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    items_stmt = base.order_by(Task.created_at.desc(), Task.id.desc()).offset(
        (page - 1) * page_size
    ).limit(page_size)
    items = (await db.execute(items_stmt)).scalars().all()
    return list(items), total


async def get_task_by_id(db: AsyncSession, task_id: str) -> Task | None:
    stmt = select(Task).where(Task.id == task_id, Task.is_deleted == 0)
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def set_task_deleted(
    db: AsyncSession, task_id: str, *, deleted: bool, actor: dict, reason: str | None = None,
) -> Task:
    from app.services.admin import create_system_log

    if actor["role"] != "super_admin":
        raise PermissionError("仅超级管理员可删除或恢复任务")
    if deleted and (not reason or not reason.strip() or len(reason.strip()) > 500):
        raise ValueError("删除原因须为 1 至 500 个字符")
    task = (await db.execute(
        select(Task).where(Task.id == task_id).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if task is None:
        raise LookupError("任务不存在")
    if bool(task.is_deleted) == deleted:
        raise ValueError("任务已删除" if deleted else "任务未被删除")
    previous_reason = task.delete_reason
    task.is_deleted = int(deleted)
    task.deleted_at = datetime.now(UTC) if deleted else None
    task.deleted_by = actor["user_id"] if deleted else None
    task.delete_reason = reason.strip() if deleted else None
    await create_system_log(
        db, actor_id=actor["user_id"], actor_role=actor["role"],
        action="task.delete" if deleted else "task.restore", module="task",
        target_type="task", target_id=task.id, target_name=task.title,
        risk_level="high", detail={"reason": task.delete_reason if deleted else previous_reason},
        commit=False,
    )
    await db.commit()
    await db.refresh(task)
    return task


async def update_task(
    db: AsyncSession,
    task: Task,
    *,
    title: str | None = None,
    description: str | None = None,
    task_type: str | None = None,
    priority: str | None = None,
    scope: str | None = None,
    acceptance_criteria: str | None = None,
    planned_end_time: str | None = None,
    leader_id: str | None = None,
    resource_links: list[dict] | None = None,
    file_ids: list[str] | None = None,
    actor_id: str | None = None,
    actor_role: str | None = None,
) -> Task:
    if title is not None:
        task.title = title
    if description is not None:
        task.description = description
    if task_type is not None:
        task.task_type = task_type
    if priority is not None:
        task.priority = priority
    if scope is not None:
        task.scope = scope
    if acceptance_criteria is not None:
        task.acceptance_criteria = acceptance_criteria
    if planned_end_time is not None:
        task.planned_end_time = planned_end_time
    if leader_id is not None:
        task.leader_id = leader_id
    if resource_links is not None:
        task.resource_links = json.dumps(resource_links, ensure_ascii=False)
    if file_ids is not None:
        await bind_files(
            db,
            file_ids,
            biz_type="task",
            biz_id=task.id,
            actor_id=actor_id or "",
            actor_role=actor_role or "",
        )
        task.file_ids = json.dumps(file_ids)
    await db.commit()
    await db.refresh(task)
    return task


async def change_status(
    db: AsyncSession,
    task: Task,
    *,
    new_status: str,
    reason: str | None = None,
    actor_id: str,
    actor_role: str,
) -> Task | None:
    from app.services.admin import create_system_log

    allowed = VALID_STATUS_TRANSITIONS.get(task.status, [])
    if new_status not in allowed:
        return None
    previous_status = task.status
    previous_team_status = task.team_status
    # 重新招募回退：in_progress 与存量 team_ready（界面同为「解决中」）都可退回招募中
    reopening = previous_status in ("in_progress", "team_ready") and new_status == "recruiting"
    if reopening:
        reason = (reason or "").strip()
        if not reason or len(reason) > 500:
            raise ValueError("重新开放招募原因须为 1 至 500 个字符")
    apply_task_status(task, new_status)
    if reopening:
        await create_system_log(
            db, actor_id=actor_id, actor_role=actor_role,
            action="task.reopen_recruitment", module="task",
            target_type="task", target_id=task.id, target_name=task.title,
            detail={"reason": reason, "from_status": previous_status,
                    "to_status": task.status, "from_team_status": previous_team_status,
                    "to_team_status": task.team_status},
            commit=False,
        )
    await db.commit()
    await db.refresh(task)
    return task


async def submit_progress(
    db: AsyncSession,
    *,
    task_id: str,
    user_id: str,
    actor_role: str,
    stage: TaskStage,
    content: str | None = None,
    file_ids: list[str] | None = None,
    next_plan: str | None = None,
    base_stage: TaskStage | None = None,
    expected_updated_at: datetime | None,
) -> TaskProgress:
    task = (
        await db.execute(
            select(Task)
            .where(Task.id == task_id, Task.is_deleted == 0)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if task is None:
        raise LookupError("任务不存在")
    if task.status not in ("in_progress", "pending_acceptance"):
        raise ProgressStatusError("当前状态不允许提交进度")
    if _as_utc(task.updated_at) != _as_utc(expected_updated_at):
        raise ProgressConflictError("进度已被其他人更新")
    if base_stage is not None and task.stage != base_stage:
        raise ProgressConflictError("进度已被其他人更新")

    progress_id = uuid.uuid4().hex
    entry = TaskProgress(
        id=progress_id,
        task_id=task_id,
        user_id=user_id,
        content=content,
        file_ids=json.dumps(file_ids) if file_ids else None,
        stage=stage.value,
        next_plan=next_plan,
    )
    db.add(entry)
    await bind_files(
        db,
        file_ids,
        biz_type="task_progress",
        biz_id=progress_id,
        actor_id=user_id,
        actor_role=actor_role,
    )

    task.stage = stage
    await db.execute(
        update(Demand)
        .where(Demand.linked_task_id == task_id, Demand.is_deleted == 0)
        .values(progress=STAGE_DEMAND_PROGRESS[stage])
    )

    await db.commit()
    await db.refresh(entry)
    return entry


async def list_task_progress(
    db: AsyncSession,
    *,
    task_id: str,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[TaskProgress, str | None]], int]:
    base = select(TaskProgress).where(
        TaskProgress.task_id == task_id,
        TaskProgress.is_deleted == 0,
    )
    total = (
        await db.execute(select(func.count()).select_from(base.subquery()))
    ).scalar_one()
    display_name = func.coalesce(User.nickname, User.username)
    rows = (
        await db.execute(
            select(TaskProgress, display_name)
            .outerjoin(User, User.id == TaskProgress.user_id)
            .where(
                TaskProgress.task_id == task_id,
                TaskProgress.is_deleted == 0,
            )
            .order_by(TaskProgress.created_at.desc(), TaskProgress.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return [(entry, user_name) for entry, user_name in rows], total


async def update_resources(
    db: AsyncSession,
    task: Task,
    *,
    actor_id: str,
    actor_role: str,
    resource_links: list[dict] | None = None,
    file_ids: list[str] | None = None,
) -> Task:
    if resource_links is not None:
        task.resource_links = json.dumps(resource_links, ensure_ascii=False)
    if file_ids is not None:
        await bind_files(
            db,
            file_ids,
            biz_type="task",
            biz_id=task.id,
            actor_id=actor_id,
            actor_role=actor_role,
        )
        task.file_ids = json.dumps(file_ids)
    await db.commit()
    await db.refresh(task)
    return task


async def list_my_tasks(
    db: AsyncSession,
    *,
    user_id: str,
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Task, str, str]], int]:
    active_membership = (
        select(TaskMember.id)
        .where(
            TaskMember.task_id == Task.id,
            TaskMember.user_id == user_id,
            TaskMember.status == "active",
            TaskMember.is_deleted == 0,
        )
        .exists()
    )
    member_role = (
        select(TaskMember.role)
        .where(
            TaskMember.task_id == Task.id,
            TaskMember.user_id == user_id,
            TaskMember.status == "active",
            TaskMember.is_deleted == 0,
        )
        .order_by(TaskMember.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    base = select(Task, member_role.label("member_role")).where(
        Task.is_deleted == 0,
        or_(Task.owner_id == user_id, Task.leader_id == user_id, active_membership),
    )
    if status:
        # 同列表筛选：按「解决中」查询时一并命中存量 team_ready 任务
        base = base.where(Task.status.in_(STATUS_FILTER_ALIASES.get(status, (status,))))
    if keyword:
        like = f"%{keyword}%"
        base = base.where(or_(Task.title.ilike(like), Task.id.ilike(like)))

    count_stmt = select(func.count()).select_from(base.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    items_stmt = base.order_by(Task.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(items_stmt)).all()
    stage_by_status = {
        "recruiting": "pending",
        # 存量 team_ready 在界面上即「解决中」，阶段归入 doing
        "team_ready": "doing",
        "in_progress": "doing",
        "pending_acceptance": "doing",
        "completed": "done",
        "closed": "done",
    }
    items = []
    for task, role in rows:
        my_role = role or ("任务队长" if task.leader_id == user_id else "需求方")
        items.append((task, my_role, stage_by_status.get(task.status, "doing")))
    return items, total
