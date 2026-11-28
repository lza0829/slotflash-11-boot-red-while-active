"""启动链「现运行槽打红」的服役口径与原子写路径。

已认领口径（唯一，全局贯彻）：
    Arm B —— 现运行槽连红不降空闲，角色仍记「现运行」，但必须挂一条「服役缺口」，
    启动链与校验屏都不得再假装绿灯服役。缺口翻绿自动消、切槽带走时收口，
    历史行保留可核。

为什么不是 Arm A（连红降空闲）：
    任务把「红灯把角色悄悄打回空闲」列为要防的裂账形态；降空闲会让板卡失去现运行槽，
    且缺口与「成功」口径更难自洽。Arm B 用一条缺口账同时收口 角色灯 / 连败计数 / 启动色，
    读侧可仅凭 (role, boot_color, gap) 重放出「是否算现运行」的结论。
"""
from __future__ import annotations

from typing import Any

import sqlite3
from fastapi import HTTPException

from app.services.common import now_iso

RED = "红"
GREEN = "绿"
YELLOW = "黄"
GREY = "灰"

GAP_OPEN = "挂起"
GAP_CLOSED = "已消"

#: 红灯服役口径，供各读侧原样回显，禁止各屏各说各话。
RED_SERVICE_ARM = "现运行挂缺口"
RED_SERVICE_POLICY = (
    "现运行槽连红不降空闲：角色仍记现运行，红灯服役以「服役缺口」单独挂账；"
    "缺口翻绿自动消缺，切槽带走时收口，历史保留可核。"
)


# --------------------------------------------------------------------------- #
# 读侧：纯函数重放，读到的数据即可判定，不依赖进程内状态。
# --------------------------------------------------------------------------- #
def derive_slot_service(role: str, boot_color: str, gap_state: str | None) -> dict[str, Any]:
    """按 (角色, 启动色, 缺口状态) 重放「红灯下还算不算现运行」。"""
    if role == "现运行":
        if gap_state == GAP_OPEN:
            return {
                "counts_as_active": True,
                "service_state": "缺口挂起",
                "healthy": False,
                "consistent": True,
                "detail": "现运行槽红灯服役，缺口可核",
            }
        if boot_color == RED:
            # 正常写路径不可能落成这个组合；读侧如实暴露，供对账抓脏。
            return {
                "counts_as_active": True,
                "service_state": "红灯无缺口",
                "healthy": False,
                "consistent": False,
                "detail": "读侧不一致：现运行槽红灯却没有缺口",
            }
        return {
            "counts_as_active": True,
            "service_state": "正常",
            "healthy": True,
            "consistent": True,
            "detail": "现运行正常",
        }
    return {
        "counts_as_active": False,
        "service_state": "非现运行",
        "healthy": True,
        "consistent": gap_state is None,
        "detail": "非现运行槽不应挂缺口" if gap_state is not None else "非现运行",
    }


# --------------------------------------------------------------------------- #
# 内部：一致性维护
# --------------------------------------------------------------------------- #
def _board(conn: sqlite3.Connection, board_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM boards WHERE id=?", (board_id,)).fetchone()
    if not row:
        raise HTTPException(404, "板卡不存在")
    return row


def _boot(conn: sqlite3.Connection, board_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM boot_chain WHERE board_id=?", (board_id,)).fetchone()
    if not row:
        raise HTTPException(404, "启动链不存在")
    return row


def _slot(conn: sqlite3.Connection, board_id: int, slot_key: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM slots WHERE board_id=? AND slot_key=?", (board_id, slot_key)
    ).fetchone()


def _open_gap(conn: sqlite3.Connection, board_id: int, slot_key: str | None) -> sqlite3.Row | None:
    if slot_key is None:
        return None
    return conn.execute(
        "SELECT * FROM service_gaps WHERE board_id=? AND slot_key=? AND state=?",
        (board_id, slot_key, GAP_OPEN),
    ).fetchone()


def _event(conn: sqlite3.Connection, kind: str, ref: str, detail: str, ts: str) -> None:
    conn.execute(
        "INSERT INTO events(kind, ref, detail, at) VALUES (?,?,?,?)",
        (kind, ref, detail, ts),
    )


def _assert_single_active(conn: sqlite3.Connection, board_id: int, active_slot: str) -> None:
    """把角色列收敛为：且仅现运行槽为「现运行」，其余置「空闲」。

    这是「半截脏角色」的写侧兜底：无论此前谁写脏了，打红/切槽同事务里都会重新收敛。
    """
    conn.execute(
        "UPDATE slots SET role=? WHERE board_id=? AND slot_key=?",
        ("现运行", board_id, active_slot),
    )
    conn.execute(
        "UPDATE slots SET role=? WHERE board_id=? AND slot_key!=?",
        ("空闲", board_id, active_slot),
    )


def _open_or_update_gap(
    conn: sqlite3.Connection, board_id: int, slot_key: str, streak: int, ts: str
) -> sqlite3.Row:
    row = _open_gap(conn, board_id, slot_key)
    if row:
        # red_count 与 boot_chain.fail_streak 同源同值，避免两个计数器各说各话。
        conn.execute(
            "UPDATE service_gaps SET red_count=?, last_red_at=? WHERE id=?",
            (streak, ts, row["id"]),
        )
        return conn.execute("SELECT * FROM service_gaps WHERE id=?", (row["id"],)).fetchone()
    cur = conn.execute(
        """
        INSERT INTO service_gaps(board_id, slot_key, reason, state, red_count, opened_at, last_red_at)
        VALUES (?,?,?,?,?,?,?)
        """,
        (board_id, slot_key, "现运行槽启动连红", GAP_OPEN, streak, ts, ts),
    )
    return conn.execute("SELECT * FROM service_gaps WHERE id=?", (cur.lastrowid,)).fetchone()


def _close_open_gaps(
    conn: sqlite3.Connection, board_id: int, ts: str, cause: str, slot_key: str | None = None
) -> int:
    if slot_key is None:
        cur = conn.execute(
            "UPDATE service_gaps SET state=?, closed_at=?, close_cause=? WHERE board_id=? AND state=?",
            (GAP_CLOSED, ts, cause, board_id, GAP_OPEN),
        )
    else:
        cur = conn.execute(
            "UPDATE service_gaps SET state=?, closed_at=?, close_cause=? "
            "WHERE board_id=? AND slot_key=? AND state=?",
            (GAP_CLOSED, ts, cause, board_id, slot_key, GAP_OPEN),
        )
    return cur.rowcount


# --------------------------------------------------------------------------- #
# 写侧：打红 / 翻绿 / 切槽。均在单事务内完成，调用方负责 db(immediate=True)。
# --------------------------------------------------------------------------- #
def mark_red(
    conn: sqlite3.Connection, board_id: int, requested_streak: int | None = None
) -> dict[str, Any]:
    """现运行槽打红：启动色、连败计数、角色列、服役缺口同一事务落盘。"""
    board = _board(conn, board_id)
    boot = _boot(conn, board_id)
    ts = now_iso()

    active = board["active_slot"]
    slot = _slot(conn, board_id, active)
    if slot is None:
        raise HTTPException(409, f"现运行槽 {active} 缺失，拒绝落红")

    # 连击计数服务端自增为准；显式传入更大值时才采纳，始终单调。
    streak = max(int(requested_streak or 0), int(boot["fail_streak"]) + 1, 1)

    # 角色列收敛（防半截脏角色），现运行槽启动色同步为红。
    _assert_single_active(conn, board_id, active)
    conn.execute(
        "UPDATE slots SET boot_color=? WHERE board_id=? AND slot_key=?",
        (RED, board_id, active),
    )
    conn.execute(
        "UPDATE boot_chain SET color=?, fail_streak=?, updated_at=? WHERE board_id=?",
        (RED, streak, ts, board_id),
    )
    gap = _open_or_update_gap(conn, board_id, active, streak, ts)
    _event(
        conn,
        "打红",
        f"board-{board_id}",
        f"现运行槽 {active} 连红 x{streak}，缺口#{gap['id']}挂起",
        ts,
    )
    return snapshot(conn, board_id)


def mark_green(conn: sqlite3.Connection, board_id: int) -> dict[str, Any]:
    """启动色翻绿：连败清零、角色仍现运行、开放缺口自动消缺（留历史）。"""
    return mark_non_red(conn, board_id, GREEN, 0)


def mark_non_red(
    conn: sqlite3.Connection, board_id: int, color: str, streak: int | None = None
) -> dict[str, Any]:
    """启动色落到非红。

    绿：连败清零、开放缺口自动消缺。
    黄/灰：仅改色记账，不动服役缺口 —— 挂了缺口只有翻绿或切槽才销，避免被「假装黄灯」蒙混。
    """
    board = _board(conn, board_id)
    boot = _boot(conn, board_id)
    ts = now_iso()
    active = board["active_slot"]
    new_streak = 0 if color == GREEN else (
        int(boot["fail_streak"]) if streak is None else int(streak)
    )

    conn.execute(
        "UPDATE boot_chain SET color=?, fail_streak=?, updated_at=? WHERE board_id=?",
        (color, new_streak, ts, board_id),
    )
    if _slot(conn, board_id, active):
        _assert_single_active(conn, board_id, active)
        conn.execute(
            "UPDATE slots SET boot_color=? WHERE board_id=? AND slot_key=?",
            (color, board_id, active),
        )

    closed = 0
    if color == GREEN:
        closed = _close_open_gaps(conn, board_id, ts, "翻绿")
    _event(
        conn,
        "翻绿" if color == GREEN else "探针色",
        f"board-{board_id}",
        f"启动色->{color}" + (f"，自动消缺 {closed} 条" if color == GREEN else "（服役账不动）"),
        ts,
    )
    return snapshot(conn, board_id)


def mark_color(
    conn: sqlite3.Connection, board_id: int, color: str, requested_streak: int | None = None
) -> dict[str, Any]:
    """探针色总入口：红走 mark_red，其余非红走 mark_non_red。"""
    if color == RED:
        return mark_red(conn, board_id, requested_streak)
    return mark_non_red(conn, board_id, color, requested_streak)


def switch_slot(conn: sqlite3.Connection, board_id: int, target_slot: str) -> dict[str, Any]:
    """切槽：收口旧现运行槽缺口、改角色、复位启动色，同一事务。"""
    board = _board(conn, board_id)
    _boot(conn, board_id)
    target = _slot(conn, board_id, target_slot)
    if target is None:
        raise HTTPException(400, f"槽位 {target_slot} 不存在")
    ts = now_iso()
    old_active = board["active_slot"]

    # 切到当前现运行槽是空操作：否则会把红灯缺口「假装切槽」消掉、逃过服役账。
    if target_slot == old_active:
        return snapshot(conn, board_id)

    # 切走即收口旧槽开放缺口（含目标槽此前残留，防止切回后双账）。
    closed = _close_open_gaps(conn, board_id, ts, "切槽")
    _assert_single_active(conn, board_id, target_slot)
    conn.execute(
        "UPDATE slots SET boot_color=? WHERE board_id=? AND slot_key=?",
        (GREEN, board_id, target_slot),
    )
    old = _slot(conn, board_id, old_active)
    if old is not None and old_active != target_slot:
        conn.execute(
            "UPDATE slots SET boot_color=? WHERE board_id=? AND slot_key=?",
            (GREY, board_id, old_active),
        )
    conn.execute("UPDATE boards SET active_slot=? WHERE id=?", (target_slot, board_id))
    conn.execute(
        "UPDATE boot_chain SET pending_slot=NULL, color=?, fail_streak=0, updated_at=? WHERE board_id=?",
        (GREEN, ts, board_id),
    )
    _event(
        conn,
        "切槽",
        f"board-{board_id}",
        f"{old_active}->{target_slot}，收口缺口 {closed} 条",
        ts,
    )
    return snapshot(conn, board_id)


# --------------------------------------------------------------------------- #
# 读侧：单板快照 & 列表装配
# --------------------------------------------------------------------------- #
def snapshot(conn: sqlite3.Connection, board_id: int) -> dict[str, Any]:
    board = _board(conn, board_id)
    boot = _boot(conn, board_id)
    active = board["active_slot"]
    slot = _slot(conn, board_id, active)
    gap = _open_gap(conn, board_id, active)
    gap_state = gap["state"] if gap else None
    role = slot["role"] if slot else None
    service = derive_slot_service(role, boot["color"], gap_state)
    return {
        "board_id": board_id,
        "board_name": board["name"],
        "active_slot": active,
        "pending_slot": boot["pending_slot"],
        "color": boot["color"],
        "fail_streak": boot["fail_streak"],
        "updated_at": boot["updated_at"],
        "role": role,
        "service_gap": dict(gap) if gap else None,
        "service_state": service["service_state"],
        "service_detail": service["detail"],
        "counts_as_active": service["counts_as_active"],
        "healthy": service["healthy"],
        "consistent": service["consistent"],
        "red_service_arm": RED_SERVICE_ARM,
    }


def list_gaps(conn: sqlite3.Connection, open_only: bool = False) -> list[dict[str, Any]]:
    sql = """
        SELECT g.*, b.name AS board_name
        FROM service_gaps g JOIN boards b ON b.id=g.board_id
    """
    if open_only:
        sql += " WHERE g.state=?"
    sql += " ORDER BY g.id DESC"
    rows = conn.execute(sql, (GAP_OPEN,) if open_only else ()).fetchall()
    return [dict(r) for r in rows]


def reconcile(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """全库对账：角色 / 启动色 / 缺口三者不一致的板卡逐条列出（正常应为空）。"""
    issues: list[dict[str, Any]] = []
    boards = conn.execute("SELECT * FROM boards ORDER BY id").fetchall()
    for b in boards:
        boot = conn.execute(
            "SELECT * FROM boot_chain WHERE board_id=?", (b["id"],)
        ).fetchone()
        if not boot:
            issues.append({"board_id": b["id"], "issue": "启动链缺失"})
            continue
        slot = _slot(conn, b["id"], b["active_slot"])
        if not slot:
            issues.append({"board_id": b["id"], "issue": "现运行槽缺失"})
            continue
        role = slot["role"]
        if role != "现运行":
            issues.append({"board_id": b["id"], "issue": f"现运行槽角色为 {role}"})
        if slot["boot_color"] != boot["color"]:
            issues.append(
                {
                    "board_id": b["id"],
                    "issue": f"启动色裂账 slot={slot['boot_color']} chain={boot['color']}",
                }
            )
        gap = _open_gap(conn, b["id"], b["active_slot"])
        if boot["color"] == RED and not gap:
            issues.append({"board_id": b["id"], "issue": "现运行红灯无缺口"})
        if gap and boot["color"] != RED:
            issues.append(
                {"board_id": b["id"], "issue": f"缺口挂起但启动色为 {boot['color']}"}
            )
        if gap and gap["red_count"] != boot["fail_streak"]:
            issues.append(
                {
                    "board_id": b["id"],
                    "issue": f"连败计数裂账 gap={gap['red_count']} streak={boot['fail_streak']}",
                }
            )
        # 同一板出现多条现运行角色也算裂账
        n_active = conn.execute(
            "SELECT COUNT(*) AS c FROM slots WHERE board_id=? AND role='现运行'", (b["id"],)
        ).fetchone()["c"]
        if n_active != 1:
            issues.append({"board_id": b["id"], "issue": f"现运行角色数={n_active}"})
    return issues
