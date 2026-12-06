import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user
from app.main import app
from app.models.demand import Demand
from app.models.task import Task, TaskProgress, TaskStage


TASK_ID = "B11-SYNC"


def _task() -> Task:
    return Task(
        id=TASK_ID,
        demand_id="REQ-B11",
        title="B11 阶段同步",
        description="验证阶段主表、历史、下一步计划和需求同步",
        status="in_progress",
        team_status="collaborating",
        stage=TaskStage.TEAM,
        owner_id="owner-b11",
        leader_id="leader-b11",
        is_deleted=0,
    )


def _demand() -> Demand:
    return Demand(
        id="REQ-B11",
        title="B11 关联需求",
        description="验证关联需求同步",
        status="converted",
        creator_id="requester-b11",
        linked_task_id=TASK_ID,
        progress=0,
        is_deleted=0,
    )


async def _operator() -> dict:
    return {"user_id": "operator-b11", "role": "operator", "jti": "b11"}


@pytest.fixture
async def progress_scene(db_session: AsyncSession) -> dict:
    task = _task()
    demand = _demand()
    db_session.add_all([task, demand])
    await db_session.commit()
    await db_session.refresh(task)
    return {"updated_at": task.updated_at}


def _version(value) -> str | None:
    return value.isoformat() if value else None


@pytest.mark.asyncio
async def test_stage_and_next_plan_persist_history_and_sync_linked_demand(
    client: AsyncClient,
    db_session: AsyncSession,
    progress_scene: dict,
):
    app.dependency_overrides[get_current_user] = _operator
    try:
        first = await client.post(
            f"/api/v1/tasks/{TASK_ID}/progress",
            json={
                "stage": "develop",
                "content": "完成第一阶段",
                "next_plan": "开始接口联调",
                "file_ids": [],
                "base_stage": "team",
                "expected_updated_at": _version(progress_scene["updated_at"]),
            },
        )
        assert first.status_code == 200, first.text

        detail = await client.get(f"/api/v1/tasks/{TASK_ID}")
        assert detail.status_code == 200
        assert detail.json()["data"]["stage"] == "develop"

        second = await client.post(
            f"/api/v1/tasks/{TASK_ID}/progress",
            json={
                "stage": "beta",
                "content": "完成接口联调",
                "next_plan": "组织内测反馈",
                "base_stage": "develop",
                "expected_updated_at": detail.json()["data"]["updated_at"],
            },
        )
        assert second.status_code == 200, second.text

        history = await client.get(f"/api/v1/tasks/{TASK_ID}/progress")
        assert history.status_code == 200, history.text
        items = history.json()["data"]["items"]
        assert [item["stage"] for item in items] == ["beta", "develop"]
        assert [item["next_plan"] for item in items] == ["组织内测反馈", "开始接口联调"]
        assert history.json()["data"]["total"] == 2
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    task = await db_session.get(Task, TASK_ID, populate_existing=True)
    demand = await db_session.get(Demand, "REQ-B11", populate_existing=True)
    assert task.stage == TaskStage.BETA
    assert demand.progress == 75


@pytest.mark.asyncio
async def test_stale_stage_update_is_rejected_without_side_effects(
    client: AsyncClient,
    db_session: AsyncSession,
    progress_scene: dict,
):
    app.dependency_overrides[get_current_user] = _operator
    stale_value = _version(progress_scene["updated_at"])
    try:
        accepted = await client.post(
            f"/api/v1/tasks/{TASK_ID}/progress",
            json={
                "stage": "develop",
                "base_stage": "team",
                "expected_updated_at": stale_value,
            },
        )
        assert accepted.status_code == 200, accepted.text

        conflict = await client.post(
            f"/api/v1/tasks/{TASK_ID}/progress",
            json={
                "stage": "beta",
                "content": "旧页面覆盖",
                "next_plan": "错误计划",
                "base_stage": "team",
                "expected_updated_at": stale_value,
            },
        )
        assert conflict.status_code == 409, conflict.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    rows = (
        await db_session.execute(
            select(TaskProgress)
            .where(TaskProgress.task_id == TASK_ID)
            .execution_options(populate_existing=True)
        )
    ).scalars().all()
    task = await db_session.get(Task, TASK_ID, populate_existing=True)
    demand = await db_session.get(Demand, "REQ-B11", populate_existing=True)
    assert len(rows) == 1
    assert task.stage == TaskStage.DEVELOP
    assert demand.progress == 50


@pytest.mark.asyncio
async def test_expected_updated_at_field_is_required(client: AsyncClient, progress_scene: dict):
    app.dependency_overrides[get_current_user] = _operator
    try:
        response = await client.post(
            f"/api/v1/tasks/{TASK_ID}/progress",
            json={"stage": "develop", "base_stage": "team"},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 422


# ===== [P2] 历史 team_ready 任务（含删除后恢复）可通过真实接口提交并落库 =====

LEGACY_TASK_ID = "B11-LEGACY"


async def _legacy_operator() -> dict:
    return {"user_id": "operator-b11", "role": "operator", "jti": "b11-legacy"}


async def _legacy_admin() -> dict:
    return {"user_id": "legacy-admin", "role": "super_admin", "jti": "b11-legacy-admin"}


def _seed_legacy_task(*, deleted: bool = False, demand: bool = True) -> tuple[Task, Demand | None]:
    task = Task(
        id=LEGACY_TASK_ID,
        demand_id="REQ-B11-LEGACY" if demand else None,
        title="历史 team_ready 进度",
        description="服务层 submit_progress 需接受存量 team_ready",
        status="team_ready",
        team_status="collaborating",
        stage=TaskStage.TEAM,
        owner_id="owner-b11",
        leader_id="leader-b11",
        is_deleted=1 if deleted else 0,
    )
    if not demand:
        return task, None
    return task, Demand(
        id="REQ-B11-LEGACY",
        title="关联需求",
        description="验证进度同步",
        status="converted",
        creator_id="requester-b11",
        linked_task_id=LEGACY_TASK_ID,
        progress=0,
        is_deleted=0,
    )


@pytest.mark.parametrize("restore_first", [False, True])
@pytest.mark.asyncio
async def test_legacy_team_ready_can_submit_progress(
    client: AsyncClient,
    db_session: AsyncSession,
    restore_first: bool,
):
    """服务层放行存量 team_ready 提交进度（含删除后恢复的历史任务）。

    修复脚本跳过软删除任务，因此删除的历史任务恢复后仍可能是 team_ready；
    此时授权用户仍应能通过真实接口提交并落库进度。
    """
    task, demand = _seed_legacy_task(deleted=restore_first)
    if demand is not None:
        db_session.add_all([task, demand])
    else:
        db_session.add(task)
    await db_session.commit()
    await db_session.refresh(task)

    app.dependency_overrides[get_current_user] = _legacy_operator
    try:
        if restore_first:
            # 恢复接口需要超管权限，先用超管恢复，再切回运营角色提交进度
            app.dependency_overrides[get_current_user] = _legacy_admin
            restored = await client.post(f"/api/v1/tasks/{LEGACY_TASK_ID}/restore")
            assert restored.status_code == 200, restored.text
            await db_session.refresh(task)
            assert task.status == "team_ready", "恢复不应改变任务状态"
            app.dependency_overrides[get_current_user] = _legacy_operator

        response = await client.post(
            f"/api/v1/tasks/{LEGACY_TASK_ID}/progress",
            json={
                "stage": "develop",
                "content": "存量 team_ready 进度提交",
                "next_plan": "继续联调",
                "file_ids": [],
                "base_stage": "team",
                "expected_updated_at": _version(task.updated_at),
            },
        )
        # 关键：服务层必须放行 team_ready，否则历史任务进度入口失效
        assert response.status_code == 200, response.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    refreshed_task = await db_session.get(Task, LEGACY_TASK_ID, populate_existing=True)
    assert refreshed_task is not None
    assert refreshed_task.status == "team_ready", "提交进度不得变更任务状态"
    assert refreshed_task.stage == TaskStage.DEVELOP

    rows = (
        await db_session.execute(
            select(TaskProgress)
            .where(TaskProgress.task_id == LEGACY_TASK_ID)
            .execution_options(populate_existing=True)
        )
    ).scalars().all()
    assert len(rows) == 1
    assert rows[0].stage == "develop"
    assert rows[0].content == "存量 team_ready 进度提交"
    assert rows[0].next_plan == "继续联调"

    refreshed_demand = await db_session.get(Demand, "REQ-B11-LEGACY", populate_existing=True)
    assert refreshed_demand is not None
    assert refreshed_demand.progress == 50


@pytest.mark.asyncio
async def test_recruiting_state_still_rejects_progress(client: AsyncClient, db_session: AsyncSession):
    """放行 team_ready 不得误放行其它非进度状态（如 recruiting）。"""
    task = Task(
        id="B11-REJECT",
        demand_id=None,
        title="招募中拒绝进度",
        status="recruiting",
        team_status="forming",
        stage=TaskStage.TEAM,
        owner_id="owner-b11",
        leader_id="leader-b11",
        is_deleted=0,
    )
    db_session.add(task)
    await db_session.commit()
    await db_session.refresh(task)

    app.dependency_overrides[get_current_user] = _legacy_operator
    try:
        response = await client.post(
            "/api/v1/tasks/B11-REJECT/progress",
            json={
                "stage": "develop",
                "base_stage": "team",
                "expected_updated_at": _version(task.updated_at),
            },
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)
    assert response.status_code == 400
