import json
import sqlite3
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas import (
    BugAssignRequest,
    BugCreateRequest,
    BugResponse,
    BugReviewRequest,
    BugStatus,
    BugStatusUpdateRequest,
    BugUpdateRequest,
    CommentCreateRequest,
    CommentResponse,
    OperationLogResponse,
    Severity,
)

router = APIRouter(prefix="/api/bugs", tags=["bugs"])

BUG_SELECT = """
SELECT b.*,
       submitter.display_name AS submitter_name,
       assignee.display_name AS assignee_name
FROM bugs b
JOIN users submitter ON submitter.id = b.submitter_id
JOIN users assignee ON assignee.id = b.assignee_id
"""

TRANSITION_ROLES = {
    ("新建", "已确认"): "admin",
    ("新建", "已驳回"): "admin",
    ("已确认", "开发中"): "developer",
    ("开发中", "待验证"): "developer",
    ("待验证", "已关闭"): "verifier",
    ("待验证", "重新打开"): "verifier",
    ("重新打开", "开发中"): "developer",
}

EDITABLE_FIELDS = {
    "title": "标题",
    "description": "问题描述",
    "reproduction_steps": "复现步骤",
    "expected_result": "预期结果",
    "actual_result": "实际结果",
    "severity": "严重程度",
}


def _find_bug(db: sqlite3.Connection, bug_id: int) -> sqlite3.Row | None:
    return db.execute(f"{BUG_SELECT} WHERE b.id = ?", (bug_id,)).fetchone()


def _raise_version_conflict() -> None:
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="版本冲突：数据已被他人修改，请刷新后重试",
    )


def _change_status(
    db: sqlite3.Connection,
    bug_id: int,
    target_status: BugStatus,
    expected_version: int,
    action: str,
    current_user: dict[str, Any],
) -> dict[str, Any]:
    try:
        db.execute("BEGIN IMMEDIATE")
        bug = _find_bug(db, bug_id)
        if bug is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="缺陷不存在",
            )
        if bug["version"] != expected_version:
            _raise_version_conflict()

        previous_status = bug["status"]
        required_role = TRANSITION_ROLES.get((previous_status, target_status))
        if required_role is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"非法状态流转：{previous_status} → {target_status}",
            )
        if current_user["role"] != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"当前角色无权执行：{previous_status} → {target_status}",
            )
        if required_role == "developer" and bug["assignee_id"] != current_user["id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="仅当前负责人可以更新开发状态",
            )

        now = datetime.now(timezone.utc).isoformat()
        result = db.execute(
            """
            UPDATE bugs
            SET status = ?, updated_at = ?, version = version + 1
            WHERE id = ? AND version = ?
            """,
            (target_status, now, bug_id, expected_version),
        )
        if result.rowcount != 1:
            _raise_version_conflict()

        db.execute(
            """
            INSERT INTO bug_operation_logs (
                bug_id, operator_id, action, from_status, to_status, details, created_at
            ) VALUES (?, ?, ?, ?, ?, NULL, ?)
            """,
            (
                bug_id,
                current_user["id"],
                action,
                previous_status,
                target_status,
                now,
            ),
        )
        updated_bug = _find_bug(db, bug_id)
        db.commit()
        return dict(updated_bug)
    except Exception:
        db.rollback()
        raise


@router.post("", response_model=BugResponse, status_code=status.HTTP_201_CREATED)
def create_bug(
    payload: BugCreateRequest,
    idempotency_key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=1, max_length=255)
    ],
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if current_user["role"] != "submitter":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅提交问题的测试人员可以提交缺陷",
        )

    try:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT response_json FROM idempotency_records WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing is not None:
            response = json.loads(existing["response_json"])
            db.commit()
            return response

        admin = db.execute(
            "SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1"
        ).fetchone()
        now = datetime.now(timezone.utc).isoformat()
        cursor = db.execute(
            """
            INSERT INTO bugs (
                title, description, reproduction_steps, expected_result, actual_result,
                severity, status, submitter_id, assignee_id, created_at, updated_at, version
            ) VALUES (?, ?, ?, ?, ?, ?, '新建', ?, ?, ?, ?, 1)
            """,
            (
                payload.title,
                payload.description,
                payload.reproduction_steps,
                payload.expected_result,
                payload.actual_result,
                payload.severity,
                current_user["id"],
                admin["id"],
                now,
                now,
            ),
        )
        bug_id = cursor.lastrowid
        db.execute(
            """
            INSERT INTO bug_operation_logs (
                bug_id, operator_id, action, from_status, to_status, details, created_at
            ) VALUES (?, ?, 'create', NULL, '新建', '提交缺陷', ?)
            """,
            (bug_id, current_user["id"], now),
        )
        bug = db.execute(f"{BUG_SELECT} WHERE b.id = ?", (bug_id,)).fetchone()
        response = dict(bug)
        db.execute(
            """
            INSERT INTO idempotency_records (
                idempotency_key, user_id, bug_id, response_json, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                idempotency_key,
                current_user["id"],
                bug_id,
                json.dumps(response, ensure_ascii=False),
                now,
            ),
        )
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[BugResponse])
def list_bugs(
    bug_status: Annotated[BugStatus | None, Query(alias="status")] = None,
    severity: Severity | None = None,
    submitter_id: int | None = None,
    assignee_id: int | None = None,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> list[dict[str, Any]]:
    conditions: list[str] = []
    parameters: list[Any] = []

    if bug_status is not None:
        conditions.append("b.status = ?")
        parameters.append(bug_status)
    if severity is not None:
        conditions.append("b.severity = ?")
        parameters.append(severity)
    if submitter_id is not None:
        conditions.append("b.submitter_id = ?")
        parameters.append(submitter_id)
    if assignee_id is not None:
        conditions.append("b.assignee_id = ?")
        parameters.append(assignee_id)

    sql = BUG_SELECT
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY b.created_at DESC, b.id DESC"
    bugs = db.execute(sql, parameters).fetchall()
    return [dict(bug) for bug in bugs]


@router.get("/{bug_id}", response_model=BugResponse)
def get_bug(
    bug_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    bug = db.execute(f"{BUG_SELECT} WHERE b.id = ?", (bug_id,)).fetchone()
    if bug is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="缺陷不存在",
        )
    return dict(bug)


@router.patch("/{bug_id}", response_model=BugResponse)
def update_bug(
    bug_id: int,
    payload: BugUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    provided = payload.model_dump(exclude_unset=True)
    expected_version = provided.pop("version")
    changes = {field: value for field, value in provided.items() if value is not None}
    if not changes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未提供任何可更新字段",
        )

    try:
        db.execute("BEGIN IMMEDIATE")
        bug = _find_bug(db, bug_id)
        if bug is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="缺陷不存在",
            )
        if bug["version"] != expected_version:
            _raise_version_conflict()
        if current_user["role"] != "admin" and bug["submitter_id"] != current_user["id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="仅缺陷提交人或管理员可以编辑缺陷内容",
            )
        if bug["status"] in ("已驳回", "已关闭"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已驳回或已关闭的缺陷不能编辑",
            )

        changed_fields = [
            field for field, value in changes.items() if bug[field] != value
        ]
        if not changed_fields:
            db.commit()
            return dict(bug)

        now = datetime.now(timezone.utc).isoformat()
        assignments = ", ".join(f"{field} = ?" for field in changed_fields)
        parameters: list[Any] = [changes[field] for field in changed_fields]
        parameters.extend([now, bug_id, expected_version])
        result = db.execute(
            f"""
            UPDATE bugs
            SET {assignments}, updated_at = ?, version = version + 1
            WHERE id = ? AND version = ?
            """,
            parameters,
        )
        if result.rowcount != 1:
            _raise_version_conflict()

        details = json.dumps(
            {
                "type": "field_update",
                "changes": [
                    {
                        "field": field,
                        "label": EDITABLE_FIELDS[field],
                        "from": bug[field],
                        "to": changes[field],
                    }
                    for field in changed_fields
                ],
            },
            ensure_ascii=False,
        )
        db.execute(
            """
            INSERT INTO bug_operation_logs (
                bug_id, operator_id, action, from_status, to_status, details, created_at
            ) VALUES (?, ?, 'update', ?, ?, ?, ?)
            """,
            (
                bug_id,
                current_user["id"],
                bug["status"],
                bug["status"],
                details,
                now,
            ),
        )
        updated_bug = _find_bug(db, bug_id)
        db.commit()
        return dict(updated_bug)
    except Exception:
        db.rollback()
        raise


@router.post("/{bug_id}/review", response_model=BugResponse)
def review_bug(
    bug_id: int,
    payload: BugReviewRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员可以确认或驳回缺陷",
        )
    target_status: BugStatus = "已确认" if payload.action == "confirm" else "已驳回"
    return _change_status(
        db,
        bug_id,
        target_status,
        payload.version,
        payload.action,
        current_user,
    )


@router.patch("/{bug_id}/assignee", response_model=BugResponse)
def assign_bug(
    bug_id: int,
    payload: BugAssignRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if current_user["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅管理员可以分配负责人",
        )

    assignee = db.execute("SELECT * FROM users WHERE id = ?", (payload.assignee_id,)).fetchone()
    if assignee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="负责人用户不存在",
        )
    if assignee["role"] != "developer":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="负责人必须是开发人员",
        )

    try:
        db.execute("BEGIN IMMEDIATE")
        bug = _find_bug(db, bug_id)
        if bug is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="缺陷不存在",
            )
        if bug["version"] != payload.version:
            _raise_version_conflict()
        if bug["status"] in ("已驳回", "已关闭"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="已驳回或已关闭的缺陷不能分配负责人",
            )

        now = datetime.now(timezone.utc).isoformat()
        result = db.execute(
            """
            UPDATE bugs
            SET assignee_id = ?, updated_at = ?, version = version + 1
            WHERE id = ? AND version = ?
            """,
            (payload.assignee_id, now, bug_id, payload.version),
        )
        if result.rowcount != 1:
            _raise_version_conflict()

        db.execute(
            """
            INSERT INTO bug_operation_logs (
                bug_id, operator_id, action, from_status, to_status, details, created_at
            ) VALUES (?, ?, 'assign', ?, ?, ?, ?)
            """,
            (
                bug_id,
                current_user["id"],
                bug["status"],
                bug["status"],
                json.dumps(
                    {
                        "type": "assignee_change",
                        "from": bug["assignee_name"],
                        "to": assignee["display_name"],
                    },
                    ensure_ascii=False,
                ),
                now,
            ),
        )
        updated_bug = _find_bug(db, bug_id)
        db.commit()
        return dict(updated_bug)
    except Exception:
        db.rollback()
        raise


@router.patch("/{bug_id}/status", response_model=BugResponse)
def update_bug_status(
    bug_id: int,
    payload: BugStatusUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if current_user["role"] not in ("developer", "verifier"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="仅开发人员或验证测试人员可以更新处理状态",
        )
    return _change_status(
        db,
        bug_id,
        payload.to_status,
        payload.version,
        "status_change",
        current_user,
    )


@router.post(
    "/{bug_id}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_comment(
    bug_id: int,
    payload: CommentCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if _find_bug(db, bug_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="缺陷不存在",
        )

    now = datetime.now(timezone.utc).isoformat()
    try:
        cursor = db.execute(
            """
            INSERT INTO bug_comments (bug_id, author_id, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (bug_id, current_user["id"], payload.content, now),
        )
        comment = db.execute(
            """
            SELECT c.*, u.display_name AS author_name
            FROM bug_comments c
            JOIN users u ON u.id = c.author_id
            WHERE c.id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        db.commit()
        return dict(comment)
    except Exception:
        db.rollback()
        raise


@router.get("/{bug_id}/comments", response_model=list[CommentResponse])
def list_comments(
    bug_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> list[dict[str, Any]]:
    if _find_bug(db, bug_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="缺陷不存在",
        )
    comments = db.execute(
        """
        SELECT c.*, u.display_name AS author_name
        FROM bug_comments c
        JOIN users u ON u.id = c.author_id
        WHERE c.bug_id = ?
        ORDER BY c.id
        """,
        (bug_id,),
    ).fetchall()
    return [dict(comment) for comment in comments]


@router.get("/{bug_id}/history", response_model=list[OperationLogResponse])
def get_operation_history(
    bug_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: sqlite3.Connection = Depends(get_db),
) -> list[dict[str, Any]]:
    if _find_bug(db, bug_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="缺陷不存在",
        )
    logs = db.execute(
        """
        SELECT l.*, u.display_name AS operator_name
        FROM bug_operation_logs l
        JOIN users u ON u.id = l.operator_id
        WHERE l.bug_id = ?
        ORDER BY l.id
        """,
        (bug_id,),
    ).fetchall()
    return [dict(log) for log in logs]
