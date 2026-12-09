import os

# 本机环境变量可能指向无效的 SSL 密钥日志文件，会导致 httpx/ssl 初始化失败，
# 测试不依赖该环境变量，先移除避免干扰。
os.environ.pop("SSLKEYLOGFILE", None)

import pytest


@pytest.fixture
def client(monkeypatch, tmp_path):
    """返回一个使用独立临时 SQLite 库的 TestClient，每个测试互不污染。"""
    db_path = tmp_path / "test.db"
    monkeypatch.setattr("app.database.DATABASE_PATH", db_path)

    from app.database import init_db
    from app.main import app
    from fastapi.testclient import TestClient

    init_db()
    with TestClient(app) as test_client:
        yield test_client
