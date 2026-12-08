import sqlite3
from typing import Any

from fastapi import APIRouter, Depends

from app.database import get_db
from app.dependencies import get_current_user
from app.schemas import UserResponse

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserResponse])
def list_users(db: sqlite3.Connection = Depends(get_db)) -> list[dict[str, Any]]:
    users = db.execute("SELECT * FROM users ORDER BY id").fetchall()
    return [dict(user) for user in users]


@router.get("/me", response_model=UserResponse)
def read_current_user(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return current_user
