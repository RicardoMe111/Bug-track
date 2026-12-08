import sqlite3
from typing import Annotated, Any

from fastapi import Depends, Header, HTTPException, status

from app.database import get_db


def get_current_user(
    x_user_id: Annotated[str | None, Header(alias="X-User-ID")] = None,
    db: sqlite3.Connection = Depends(get_db),
) -> dict[str, Any]:
    if x_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少 X-User-ID 请求头",
        )

    try:
        user_id = int(x_user_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-User-ID 必须是整数",
        ) from exc

    user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在",
        )
    return dict(user)
