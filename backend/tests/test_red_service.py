"""现运行槽连红：Arm B「不降空闲、挂缺口」的口径与全部夹具。"""
from __future__ import annotations

from conftest import boot_row, gaps, align


def red(c, board_id=1):
    return c.post(f"/api/启动链/{board_id}/探针色", json={"color": "红"})


def green(c, board_id=1):
    return c.post(f"/api/启动链/{board_id}/探针色", json={"color": "绿"})


def switch(c, board_id, slot):
    return c.post("/api/启动链/切槽", json={"board_id": board_id, "target_slot": slot})


def slots(c):
    return c.get("/api/闪槽").json()


# --------------------------------------------------------------------------- #
# 口径钉子
# --------------------------------------------------------------------------- #
def test_policy_is_arm_b(client):
    p = client.get("/api/启动链/口径").json()
    assert p["red_service_arm"] == "现运行挂缺口"
    assert "不降空闲" in p["red_service_policy"]


# --------------------------------------------------------------------------- #
# 夹具一：连红挂缺口（Arm B 主路径）
# --------------------------------------------------------------------------- #
def test_red_keeps_active_and_opens_gap(client):
    for i in range(1, 4):
        r = red(client)
        assert r.status_code == 200
        row = boot_row(client)
        assert row["color"] == "红"
        assert row["role"] == "现运行", "连红不得把角色打回空闲"
        assert row["fail_streak"] == i
        assert row["service_gap"] is not None and row["service_gap"]["state"] == "挂起"
        assert row["counts_as_active"] is True
        assert row["healthy"] is False

    # 连击计数与角色列同源，不得各说各话
    row = boot_row(client)
    assert row["service_gap"]["red_count"] == row["fail_streak"] == 3

    open_gaps = gaps(client, open_only=True)
    assert len(open_gaps) == 1
    assert open_gaps[0]["slot_key"] == "A"


def test_red_single_gap_no_double_accounting(client):
    red(client)
    red(client)
    red(client)
    assert len(gaps(client, open_only=True)) == 1, "连红只能有一条挂起缺口"
    a = align(client)
    assert a["对账一致"] is True, a["对账"]


# --------------------------------------------------------------------------- #
# 夹具二：连红降空闲对照 —— 口径保证不会发生
# --------------------------------------------------------------------------- #
def test_red_never_demotes_to_idle(client):
    red(client)
    red(client)
    rows = [s for s in slots(client) if s["board_id"] == 1]
    active = [s for s in rows if s["slot_key"] == "A"][0]
    assert active["role"] == "现运行"
    assert active["service"]["service_state"] == "缺口挂起"
    # 其它槽仍是空闲，且不挂缺口
    other = [s for s in rows if s["slot_key"] == "B"][0]
    assert other["role"] == "空闲"
    assert other["service"]["service_state"] == "非现运行"
    assert other["service"]["consistent"] is True


# --------------------------------------------------------------------------- #
# 夹具三：打红并发切槽
# --------------------------------------------------------------------------- #
def test_red_and_switch_are_serialized(client):
    """打红与切槽都在单事务内收敛，最终态必须对账一致。"""
    red(client)
    red(client)
    r = switch(client, 1, "B")
    assert r.status_code == 200

    row = boot_row(client)
    assert row["active_slot"] == "B"
    assert row["color"] == "绿"
    assert row["fail_streak"] == 0
    assert row["service_gap"] is None, "切槽必须带走并收口旧缺口"
    assert gaps(client, open_only=True) == []
    assert align(client)["对账一致"] is True

    # 切回 A 后旧缺口不得复活
    switch(client, 1, "A")
    assert gaps(client, open_only=True) == []
    assert align(client)["对账一致"] is True


# --------------------------------------------------------------------------- #
# 夹具四：半截脏角色回滚 / 收敛
# --------------------------------------------------------------------------- #
def test_dirty_roles_are_converged_on_write(client):
    """人为写脏另一槽角色后，任一次打红都应把角色列收敛回单现运行。"""
    import sqlite3, os, app.config as config

    conn = sqlite3.connect(config.DB_PATH)
    conn.execute("UPDATE slots SET role='现运行' WHERE board_id=1 AND slot_key='B'")
    conn.commit()
    conn.close()

    # 读侧如实暴露裂账
    assert align(client)["对账一致"] is False

    red(client)
    rows = [s for s in slots(client) if s["board_id"] == 1]
    assert sum(1 for s in rows if s["role"] == "现运行") == 1
    assert align(client)["对账一致"] is True, align(client)["对账"]


def test_failed_write_does_not_leave_half_state(client):
    """打红时现运行槽缺失：整事务回滚，启动链不落红。"""
    import sqlite3, app.config as config

    conn = sqlite3.connect(config.DB_PATH)
    conn.execute("DELETE FROM slots WHERE board_id=1 AND slot_key='A'")
    conn.commit()
    conn.close()

    r = red(client)
    assert r.status_code == 409
    boot = client.get("/api/启动链").json()
    row = next(x for x in boot if x["board_id"] == 1)
    assert row["color"] != "红", "失败的打红不得留下半截红灯"
    assert row["fail_streak"] == 0


# --------------------------------------------------------------------------- #
# 夹具五：连红中途切走再切回
# --------------------------------------------------------------------------- #
def test_red_then_switch_away_and_back(client):
    red(client)
    red(client)
    assert len(gaps(client, open_only=True)) == 1

    switch(client, 1, "B")
    assert gaps(client, open_only=True) == []

    switch(client, 1, "A")
    row = boot_row(client)
    assert row["active_slot"] == "A"
    assert row["color"] == "绿"
    assert row["service_gap"] is None
    # 历史缺口保留，但已收口
    all_gaps = gaps(client)
    assert len(all_gaps) == 1
    assert all_gaps[0]["state"] == "已消"
    assert all_gaps[0]["close_cause"] == "切槽"


# --------------------------------------------------------------------------- #
# 夹具六：挂缺口后翻绿是否自动消缺
# --------------------------------------------------------------------------- #
def test_green_auto_closes_gap(client):
    red(client)
    red(client)
    assert len(gaps(client, open_only=True)) == 1

    green(client)
    row = boot_row(client)
    assert row["color"] == "绿"
    assert row["fail_streak"] == 0
    assert row["service_gap"] is None
    assert row["healthy"] is True
    assert gaps(client, open_only=True) == []

    closed = gaps(client)
    assert len(closed) == 1
    assert closed[0]["state"] == "已消"
    assert closed[0]["close_cause"] == "翻绿"
    assert align(client)["对账一致"] is True


def test_red_after_green_opens_fresh_gap(client):
    red(client)
    green(client)
    red(client)
    open_gaps = gaps(client, open_only=True)
    assert len(open_gaps) == 1
    assert open_gaps[0]["state"] == "挂起"
    # 全部历史 = 一条已消 + 一条挂起
    assert len(gaps(client)) == 2


# --------------------------------------------------------------------------- #
# 夹具七：角色灯分得开「降空闲」与「挂缺口」
# --------------------------------------------------------------------------- #
def test_lamp_states_distinguish_gap_from_idle(client):
    red(client)
    rows = {s["slot_key"]: s for s in slots(client) if s["board_id"] == 1}
    assert rows["A"]["service"]["service_state"] == "缺口挂起"
    assert rows["B"]["service"]["service_state"] == "非现运行"
    # 二者 counts_as_active 不同，前端据此分色
    assert rows["A"]["service"]["counts_as_active"] is True
    assert rows["B"]["service"]["counts_as_active"] is False


# --------------------------------------------------------------------------- #
# 夹具八：失败连击计数与角色列不得长期各说各话
# --------------------------------------------------------------------------- #
def test_streak_and_gap_count_stay_in_sync(client):
    for _ in range(5):
        red(client)
    row = boot_row(client)
    assert row["fail_streak"] == 5
    assert row["service_gap"]["red_count"] == 5
    assert align(client)["对账"] == []


def test_cross_board_isolation(client):
    red(client, board_id=1)
    red(client, board_id=1)
    row2 = boot_row(client, board_id=2)
    # 板 2 种子态为黄、无缺口，不受板 1 连红影响
    assert row2["board_id"] == 2
    assert row2["service_gap"] is None
    assert row2["role"] == "现运行"
    n_open = {g["board_id"] for g in gaps(client, open_only=True)}
    assert n_open == {1}


# --------------------------------------------------------------------------- #
# 夹具九：黄灯不得蒙混消缺
# --------------------------------------------------------------------------- #
def test_yellow_does_not_clear_gap(client):
    red(client)
    assert len(gaps(client, open_only=True)) == 1
    r = client.post("/api/启动链/1/探针色", json={"color": "黄"})
    assert r.status_code == 200
    row = boot_row(client)
    assert row["color"] == "黄"
    assert row["service_gap"] is not None, "只有翻绿或切槽才销缺，黄灯不算"
    assert row["service_state"] == "缺口挂起"
    assert row["healthy"] is False


# --------------------------------------------------------------------------- #
# 夹具十：并发打红 / 切槽串行化，库层不出双账
# --------------------------------------------------------------------------- #
def test_concurrent_red_and_switch_keep_books(client):
    import threading

    errors = []

    def hammer_red():
        try:
            for _ in range(10):
                r = red(client)
                assert r.status_code == 200
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    def hammer_switch():
        try:
            for i in range(8):
                r = switch(client, 1, "B" if i % 2 == 0 else "A")
                assert r.status_code == 200
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ts = [threading.Thread(target=hammer_red), threading.Thread(target=hammer_switch)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()

    assert not errors, errors
    a = align(client)
    assert a["对账一致"] is True, a["对账"]
    # 同一时刻最多一条挂起缺口
    assert len(gaps(client, open_only=True)) <= 1


# --------------------------------------------------------------------------- #
# 夹具十一：切到当前现运行槽是空操作，不得借切槽逃掉缺口
# --------------------------------------------------------------------------- #
def test_switch_to_same_slot_is_noop_and_keeps_gap(client):
    red(client)
    assert len(gaps(client, open_only=True)) == 1
    r = switch(client, 1, "A")  # A 已是现运行
    assert r.status_code == 200
    row = boot_row(client)
    assert row["color"] == "红"
    assert row["service_gap"] is not None
    assert len(gaps(client, open_only=True)) == 1
