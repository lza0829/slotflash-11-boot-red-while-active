from __future__ import annotations
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from app.db import db
from app.services import service_gap

router = APIRouter(tags=["启动链"])

Color = Literal["绿", "黄", "红", "灰"]


class BootBody(BaseModel):
    board_id: int
    target_slot: str = Field(pattern="^[AB]$")


class BootColorBody(BaseModel):
    color: Color
    # 兼容旧客户端显式传计数；服务端以自增为准，只采纳更大的值，始终单调。
    fail_streak: int | None = None


def _service_meta() -> dict:
    return {
        "red_service_arm": service_gap.RED_SERVICE_ARM,
        "red_service_policy": service_gap.RED_SERVICE_POLICY,
    }


@router.get("/启动链")
def list_boot():
    """沿用旧版「行数组」形状，附加 service_* 字段；口径另由 /启动链/口径 暴露。"""
    with db() as conn:
        ids = [
            r["id"]
            for r in conn.execute("SELECT id FROM boards ORDER BY id").fetchall()
        ]
        return [service_gap.snapshot(conn, bid) for bid in ids]


@router.get("/启动链/口径")
def red_service_policy():
    return _service_meta()


@router.post("/启动链/切槽")
def switch_slot(body: BootBody):
    with db(immediate=True) as conn:
        return service_gap.switch_slot(conn, body.board_id, body.target_slot)


@router.post("/启动链/{board_id}/探针色")
def set_boot_color(board_id: int, body: BootColorBody):
    with db(immediate=True) as conn:
        return service_gap.mark_color(conn, board_id, body.color, body.fail_streak)
