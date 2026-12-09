from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.bugs import router as bugs_router
from app.database import init_db
from app.users import router as users_router

STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(title="缺陷跟踪系统", version="1.0.0", lifespan=lifespan)
app.include_router(users_router)
app.include_router(bugs_router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def index_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/new", include_in_schema=False)
def new_bug_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "new.html", headers={"Cache-Control": "no-cache"})


@app.get("/bugs/{bug_id}", include_in_schema=False)
def bug_detail_page(bug_id: int) -> FileResponse:
    return FileResponse(STATIC_DIR / "detail.html", headers={"Cache-Control": "no-cache"})
