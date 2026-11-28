from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# 只 import 一次：每用例重建 FastAPI 应用要重跑 pydantic 建模（数秒），没必要。
# db.connect() 在调用时读 config.DB_PATH，因此按用例改路径即可隔离。
import app.config as config  # noqa: E402
import app.seed as seed  # noqa: E402
import app.main as main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def _app_client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture()
def client(tmp_path, monkeypatch, _app_client):
    db_path = tmp_path / "slotflash.db"
    monkeypatch.setattr(config, "DB_PATH", db_path)
    seed.seed_if_empty()
    yield _app_client


def boot_row(client, board_id=1):
    rows = client.get("/api/启动链").json()
    return next(r for r in rows if r["board_id"] == board_id)


def gaps(client, open_only=False):
    return client.get(f"/api/服役缺口?open_only={str(open_only).lower()}").json()["缺口"]


def align(client):
    return client.get("/api/校验").json()
