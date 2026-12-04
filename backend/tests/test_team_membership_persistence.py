import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user
from app.main import app
from app.models.task import Task
from app.models.team import JoinApplication, TaskMember


def _id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


@pytest.mark.asyncio
async def test_approved_member_survives_reload_and_appears_in_my_tasks(
    client: AsyncClient,
    db_session: AsyncSession,
):
    leader_id = _id("leader")
    member_id = _id("member")
    task_id = _id("TASK")
    application_id = _id("application")
    task = Task(
        id=task_id,
        title="B09 成员关系持久化验收",
        description="审批后刷新、重登仍可读取成员关系",
        status="recruiting",
        team_status="forming",
        leader_id=leader_id,
    )
    application = JoinApplication(
        id=application_id,
        task_id=task_id,
        user_id=member_id,
        role="后端开发",
        status="pending",
    )
    db_session.add_all([task, application])
    await db_session.commit()

    identity = {"user_id": leader_id, "role": "operator", "jti": "test-b09"}

    async def current_user() -> dict:
        return dict(identity)

    app.dependency_overrides[get_current_user] = current_user
    try:
        approved = await client.post(
            f"/api/v1/tasks/{task_id}/join-applications/{application_id}/approve",
            json={"duty": "负责成员持久化"},
        )
        assert approved.status_code == 200, approved.text

        # #73：审批只处理成员关系，不自动推进任务状态——任务保持 recruiting 继续接受申请
        await db_session.refresh(task)
        assert task.status == "recruiting"
        assert task.team_status == "forming"

        persisted = await db_session.execute(
            select(TaskMember).where(
                TaskMember.task_id == task_id,
                TaskMember.user_id == member_id,
                TaskMember.status == "active",
                TaskMember.is_deleted == 0,
            )
        )
        member = persisted.scalar_one()
        assert member.role == "后端开发"
        assert member.duty == "负责成员持久化"

        # 模拟退出后以获批成员身份重新登录，并连续读取两次（页面刷新）。
        identity.update(user_id=member_id, role="builder")
        for _ in range(2):
            team_response = await client.get(f"/api/v1/tasks/{task_id}/team")
            assert team_response.status_code == 200, team_response.text
            team_data = team_response.json()["data"]
            members = team_data["members"]
            assert any(item["user_id"] == member_id for item in members)
            assert team_data["applications"] == []

            my_tasks_response = await client.get("/api/v1/me/tasks?page=1&page_size=100")
            assert my_tasks_response.status_code == 200, my_tasks_response.text
            my_tasks = my_tasks_response.json()["data"]["items"]
            joined_task = next(item for item in my_tasks if item["id"] == task_id)
            assert joined_task["my_role"] == "后端开发"
            assert joined_task["my_stage"] == "pending"

        pending_application = JoinApplication(
            id=_id("pending-application"),
            task_id=task_id,
            user_id=_id("applicant"),
            role="测试",
            status="pending",
        )
        db_session.add(pending_application)
        await db_session.commit()

        member_team_response = await client.get(f"/api/v1/tasks/{task_id}/team")
        assert member_team_response.status_code == 200, member_team_response.text
        assert member_team_response.json()["data"]["applications"] == []

        identity.update(user_id=leader_id, role="operator")
        leader_team_response = await client.get(f"/api/v1/tasks/{task_id}/team")
        assert leader_team_response.status_code == 200, leader_team_response.text
        leader_applications = leader_team_response.json()["data"]["applications"]
        assert any(item["id"] == pending_application.id for item in leader_applications)
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.asyncio
async def test_approval_reuses_existing_member_instead_of_creating_duplicate(
    client: AsyncClient,
    db_session: AsyncSession,
):
    leader_id = _id("leader")
    member_id = _id("member")
    task_id = _id("TASK")
    application_id = _id("application")
    db_session.add_all(
        [
            Task(
                id=task_id,
                title="B09 重复成员保护",
                status="recruiting",
                team_status="forming",
                leader_id=leader_id,
            ),
            TaskMember(
                id=_id("task-member"),
                task_id=task_id,
                user_id=member_id,
                role="测试",
                status="inactive",
            ),
            JoinApplication(
                id=application_id,
                task_id=task_id,
                user_id=member_id,
                role="测试工程师",
                status="pending",
            ),
        ]
    )
    await db_session.commit()

    async def current_user() -> dict:
        return {"user_id": leader_id, "role": "operator", "jti": "test-b09-duplicate"}

    app.dependency_overrides[get_current_user] = current_user
    try:
        response = await client.post(
            f"/api/v1/tasks/{task_id}/join-applications/{application_id}/approve",
            json={"duty": "重新激活"},
        )
        assert response.status_code == 200, response.text
        # #73：重新激活成员同样不推进任务状态
        refreshed = await db_session.get(Task, task_id)
        assert refreshed is not None
        assert refreshed.status == "recruiting"
        assert refreshed.team_status == "forming"
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    count = await db_session.scalar(
        select(func.count()).select_from(TaskMember).where(
            TaskMember.task_id == task_id,
            TaskMember.user_id == member_id,
            TaskMember.is_deleted == 0,
        )
    )
    assert count == 1
    member = await db_session.scalar(
        select(TaskMember).where(TaskMember.task_id == task_id, TaskMember.user_id == member_id)
    )
    assert member is not None
    assert member.status == "active"
    assert member.role == "测试工程师"
    assert member.duty == "重新激活"


@pytest.mark.asyncio
async def test_consecutive_approvals_keep_task_recruiting(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """#73：连续审批多名新成员后，任务保持 recruiting 继续接受申请。"""
    leader_id = _id("leader")
    task_id = _id("TASK")
    task = Task(
        id=task_id,
        title="B09 连续审批保持招募",
        status="recruiting",
        team_status="forming",
        leader_id=leader_id,
    )
    applications = [
        JoinApplication(
            id=_id("application"),
            task_id=task_id,
            user_id=_id("member"),
            role="后端开发",
            status="pending",
        )
        for _ in range(2)
    ]
    db_session.add_all([task, *applications])
    await db_session.commit()

    async def current_user() -> dict:
        return {"user_id": leader_id, "role": "operator", "jti": "test-b09-consecutive"}

    app.dependency_overrides[get_current_user] = current_user
    try:
        for application in applications:
            response = await client.post(
                f"/api/v1/tasks/{task_id}/join-applications/{application.id}/approve",
                json={"duty": "连续审批"},
            )
            assert response.status_code == 200, response.text

        await db_session.refresh(task)
        assert task.status == "recruiting", "审批不得自动推进任务状态"
        assert task.team_status == "forming"

        active_count = await db_session.scalar(
            select(func.count()).select_from(TaskMember).where(
                TaskMember.task_id == task_id,
                TaskMember.status == "active",
                TaskMember.is_deleted == 0,
            )
        )
        assert active_count == 2
    finally:
        app.dependency_overrides.pop(get_current_user, None)
