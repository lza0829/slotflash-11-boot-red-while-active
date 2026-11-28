from __future__ import annotations

from fastapi import APIRouter

from app.db import db
from app.services import service_gap

router = APIRouter(tags=["校验屏"])


@router.get("/校验")
def align_snapshot():
    with db() as conn:
        board_ids = [
            r["id"]
            for r in conn.execute("SELECT id FROM boards ORDER BY id").fetchall()
        ]
        boots = [service_gap.snapshot(conn, bid) for bid in board_ids]
        slots = conn.execute(
            """
            SELECT s.board_id, b.name AS board_name, s.slot_key, s.role, s.write_state,
                   s.boot_color, b.active_slot, b.id AS bid,
                   g.id AS gap_id, g.state AS gap_state
            FROM slots s JOIN boards b ON b.id=s.board_id
            LEFT JOIN service_gaps g
                   ON g.board_id=s.board_id AND g.slot_key=s.slot_key AND g.state='挂起'
            ORDER BY s.board_id, s.slot_key
            """
        ).fetchall()
        slot_rows = []
        for r in slots:
            d = dict(r)
            d.pop("bid", None)
            d["service"] = service_gap.derive_slot_service(
                d["role"], d["boot_color"], d["gap_state"]
            )
            slot_rows.append(d)
        orders = conn.execute(
            "SELECT id, board_id, target_slot, status FROM flash_orders ORDER BY id DESC LIMIT 20"
        ).fetchall()
        policy = conn.execute("SELECT mode, hold_sec FROM rollback_policy WHERE id=1").fetchone()
        gaps = service_gap.list_gaps(conn, open_only=False)[:20]
        issues = service_gap.reconcile(conn)
        return {
            "口径": {
                "red_service_arm": service_gap.RED_SERVICE_ARM,
                "red_service_policy": service_gap.RED_SERVICE_POLICY,
            },
            "闪槽投影": slot_rows,
            "启动链投影": boots,
            "写闪近单": [dict(r) for r in orders],
            "回退拨": dict(policy) if policy else {},
            "服役缺口": gaps,
            # 对账应为空；非空即三处账目分裂，读侧直接暴露。
            "对账": issues,
            "对账一致": len(issues) == 0,
        }


@router.get("/服役缺口")
def list_service_gaps(open_only: bool = False):
    with db() as conn:
        return {
            "口径": {
                "red_service_arm": service_gap.RED_SERVICE_ARM,
                "red_service_policy": service_gap.RED_SERVICE_POLICY,
            },
            "缺口": service_gap.list_gaps(conn, open_only=open_only),
            "对账": service_gap.reconcile(conn),
        }
