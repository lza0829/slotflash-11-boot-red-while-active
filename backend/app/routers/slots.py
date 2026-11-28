from __future__ import annotations

from fastapi import APIRouter

from app.db import db
from app.services import service_gap

router = APIRouter(tags=["闪槽"])


@router.get("/闪槽")
def list_slots():
    with db() as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.board_id, b.name AS board_name, s.slot_key, s.role,
                   s.firmware_id, f.version AS firmware_version, s.write_state, s.boot_color,
                   b.active_slot,
                   g.id AS gap_id, g.state AS gap_state, g.red_count AS gap_red_count
            FROM slots s
            JOIN boards b ON b.id = s.board_id
            LEFT JOIN firmwares f ON f.id = s.firmware_id
            LEFT JOIN service_gaps g
                   ON g.board_id = s.board_id AND g.slot_key = s.slot_key AND g.state = '挂起'
            ORDER BY s.board_id, s.slot_key
            """
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["service"] = service_gap.derive_slot_service(
                d["role"], d["boot_color"], d["gap_state"]
            )
            d["is_active_slot"] = d["slot_key"] == d["active_slot"]
            out.append(d)
        return out
