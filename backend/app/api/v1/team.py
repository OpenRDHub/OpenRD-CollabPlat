from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies.auth import get_current_user, require_permissions
from app.dependencies.database import get_db
from app.models.team import JoinApplication, LeaveApplication
from app.schemas.common import ApiResponse
from app.schemas.team import (
    ApproveApplicationRequest,
    AssignmentOut,
    InviteMemberRequest,
    JoinApplicationOut,
    JoinApplicationRequest,
    LeaveApplicationOut,
    LeaveApplicationRequest,
    RejectApplicationRequest,
    RejectLeaveApplicationRequest,
    SaveAssignmentsRequest,
    TaskMemberOut,
    TeamDetailOut,
    TransferLeaderRequest,
    UpdateMemberRequest,
)
from app.services.admin import has_permission
from app.services.task import get_task_by_id
from app.services.team import (
    approve_application,
    approve_leave_application,
    create_join_application,
    create_leave_application,
    get_leave_application_by_id,
    get_member_by_id,
    get_team_detail,
    invite_member,
    is_task_member_or_leader,
    reject_application,
    reject_leave_application,
    save_assignments,
    transfer_leader,
    update_member,
)
from app.services.user import get_user_by_id, get_user_by_platform_id

router = APIRouter(tags=["团队协作"])


@router.get("/tasks/{task_id}/team", response_model=ApiResponse[TeamDetailOut])
async def get_team(
    task_id: str,
    current_user: dict = Depends(require_permissions("member:view")),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    detail = await get_team_detail(db, task_id)
    can_review_applications = (
        task.leader_id == current_user["user_id"]
        or await has_permission(
            db,
            current_user["user_id"],
            current_user["role"],
            "member:approve",
        )
    )

    enriched_members = []
    for m in detail["members"]:
        user = await get_user_by_id(db, m.user_id)
        out = TaskMemberOut.model_validate(m)
        if user:
            out.name = user.nickname or user.username
            out.platform_id = user.platform_id
        enriched_members.append(out)

    visible_leave_applications = []
    for application in detail["leave_applications"]:
        if not can_review_applications and application.user_id != current_user["user_id"]:
            continue
        out = LeaveApplicationOut.model_validate(application)
        user = await get_user_by_id(db, application.user_id)
        if user:
            out.name = user.nickname or user.username
        visible_leave_applications.append(out)

    return ApiResponse(data=TeamDetailOut(
        task_id=detail["task_id"],
        leader_id=detail["leader_id"],
        members=enriched_members,
        applications=(
            [JoinApplicationOut.model_validate(a) for a in detail["applications"]]
            if can_review_applications
            else []
        ),
        leave_applications=visible_leave_applications,
        assignments=[AssignmentOut.model_validate(a) for a in detail["assignments"]],
    ))


@router.post("/tasks/{task_id}/join-applications", response_model=ApiResponse[JoinApplicationOut])
async def post_join_application(
    task_id: str,
    body: JoinApplicationRequest,
    current_user: dict = Depends(require_permissions("task:join")),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    # 兼容历史「待处理(team_ready)」数据：存量任务仍可接受申请（界面显示为「解决中」）
    if task.status not in ("recruiting", "team_ready"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="当前任务状态不接受申请")

    app = await create_join_application(
        db,
        task_id=task_id,
        user_id=current_user["user_id"],
        role=body.role,
        skills=body.skills,
        reason=body.reason,
    )
    if app is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="已是任务成员或已有待审核的申请")
    return ApiResponse(data=JoinApplicationOut.model_validate(app))


@router.post(
    "/tasks/{task_id}/leave-applications",
    response_model=ApiResponse[LeaveApplicationOut],
)
async def post_leave_application(
    task_id: str,
    body: LeaveApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if task.leader_id == current_user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="队长退出前必须先转移队长身份",
        )

    application = await create_leave_application(
        db,
        task_id=task_id,
        user_id=current_user["user_id"],
        reason=body.reason,
    )
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="当前不是队伍成员或已有待审核的退出申请",
        )
    return ApiResponse(data=LeaveApplicationOut.model_validate(application))


async def _require_leave_reviewer(
    db: AsyncSession, task_id: str, current_user: dict
) -> None:
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    if task.leader_id != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无退出审批权限")


@router.post(
    "/tasks/{task_id}/leave-applications/{application_id}/approve",
    response_model=ApiResponse[LeaveApplicationOut],
)
async def post_approve_leave_application(
    task_id: str,
    application_id: str,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_leave_reviewer(db, task_id, current_user)
    application = (
        await db.execute(
            select(LeaveApplication)
            .where(LeaveApplication.id == application_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if not application or application.task_id != task_id or application.is_deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="退出申请不存在")
    if application.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="退出申请已处理")
    try:
        result = await approve_leave_application(
            db, application, reviewer_id=current_user["user_id"]
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return ApiResponse(data=LeaveApplicationOut.model_validate(result))


@router.post(
    "/tasks/{task_id}/leave-applications/{application_id}/reject",
    response_model=ApiResponse[LeaveApplicationOut],
)
async def post_reject_leave_application(
    task_id: str,
    application_id: str,
    body: RejectLeaveApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _require_leave_reviewer(db, task_id, current_user)
    application = await get_leave_application_by_id(db, application_id)
    if not application or application.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="退出申请不存在")
    if application.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="退出申请已处理")
    result = await reject_leave_application(
        db,
        application,
        reviewer_id=current_user["user_id"],
        reason=body.reason,
    )
    return ApiResponse(data=LeaveApplicationOut.model_validate(result))


@router.post(
    "/tasks/{task_id}/join-applications/{application_id}/approve",
    response_model=ApiResponse[TaskMemberOut],
)
async def post_approve_application(
    task_id: str,
    application_id: str,
    body: ApproveApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    # 审批 = 资源归属（队长）或拥有 member:approve 最终权限（含后台手动授权）
    has_perm = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:approve"
    )
    if not is_leader and not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无审批权限")

    # 加锁查询，防止并发重复审批
    application = (
        await db.execute(
            select(JoinApplication)
            .where(JoinApplication.id == application_id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if not application or application.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="申请不存在")
    if application.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="申请已处理")

    member = await approve_application(
        db, application, reviewer_id=current_user["user_id"], duty=body.duty
    )
    return ApiResponse(data=TaskMemberOut.model_validate(member))


@router.post(
    "/tasks/{task_id}/join-applications/{application_id}/reject",
    response_model=ApiResponse[JoinApplicationOut],
)
async def post_reject_application(
    task_id: str,
    application_id: str,
    body: RejectApplicationRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    has_perm = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:approve"
    )
    if not is_leader and not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无审批权限")

    # 加锁查询，防止并发重复操作
    application = (
        await db.execute(
            select(JoinApplication)
            .where(JoinApplication.id == application_id)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if not application or application.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="申请不存在")
    if application.status != "pending":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="申请已处理")

    result = await reject_application(
        db, application, reviewer_id=current_user["user_id"], reason=body.reason
    )
    return ApiResponse(data=JoinApplicationOut.model_validate(result))


@router.post("/tasks/{task_id}/members/invite", response_model=ApiResponse[TaskMemberOut])
async def post_invite_member(
    task_id: str,
    body: InviteMemberRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    has_perm = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:invite"
    )
    if not is_leader and not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无邀请权限")

    target_user = await get_user_by_platform_id(db, body.platform_id)
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="目标用户不存在")

    member = await invite_member(
        db,
        task_id=task_id,
        user_id=target_user.id,
        role=body.suggested_role,
    )
    return ApiResponse(data=TaskMemberOut.model_validate(member))


@router.patch("/tasks/{task_id}/members/{member_id}", response_model=ApiResponse[TaskMemberOut])
async def patch_member(
    task_id: str,
    member_id: str,
    body: UpdateMemberRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    has_perm = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:manage"
    )
    if not is_leader and not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无修改权限")

    member = await get_member_by_id(db, member_id)
    if not member or member.task_id != task_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="成员不存在")

    updates = body.model_dump(exclude_unset=True)
    member = await update_member(db, member, **updates)
    return ApiResponse(data=TaskMemberOut.model_validate(member))


@router.post("/tasks/{task_id}/leader/transfer", response_model=ApiResponse)
async def post_transfer_leader(
    task_id: str,
    body: TransferLeaderRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    is_owner = task.owner_id == current_user["user_id"]
    # 转移队长 = 队长/负责人资源归属，或拥有 member:manage 最终权限
    is_admin = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:manage"
    )
    if not is_leader and not is_owner and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无转移队长权限")

    is_member = await is_task_member_or_leader(db, task_id, body.new_leader_id)
    if not is_member:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="目标用户不是队伍成员")

    await transfer_leader(db, task_id=task_id, new_leader_id=body.new_leader_id)
    return ApiResponse(data={"task_id": task_id, "new_leader_id": body.new_leader_id})


@router.put("/tasks/{task_id}/assignments", response_model=ApiResponse[list[AssignmentOut]])
async def put_assignments(
    task_id: str,
    body: SaveAssignmentsRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    task = await get_task_by_id(db, task_id)
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")

    is_leader = task.leader_id == current_user["user_id"]
    has_perm = await has_permission(
        db, current_user["user_id"], current_user["role"], "member:manage"
    )
    if not is_leader and not has_perm:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无分工管理权限")

    assignments_data = [item.model_dump() for item in body.assignments]
    result = await save_assignments(db, task_id=task_id, assignments_data=assignments_data)
    return ApiResponse(data=[AssignmentOut.model_validate(a) for a in result])
