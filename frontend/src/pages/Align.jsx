import React, { useEffect, useState } from "react";
import { api } from "../api";
import { SlotLamp, BootLamp, GapBadge } from "../lamp";

export default function Align() {
  const [data, setData] = useState(null);
  const load = () => api.align().then(setData);
  useEffect(() => {
    load();
  }, []);
  if (!data) return <p className="muted">加载中…</p>;

  const slots = data.闪槽投影 || [];
  const boots = data.启动链投影 || [];
  const orders = data.写闪近单 || [];
  const policy = data.回退拨 || {};
  const gaps = data.服役缺口 || [];
  const issues = data.对账 || [];

  return (
    <div className="stack">
      <section className="panel">
        <h1>校验屏</h1>
        <p className="muted">把闪槽角色、启动链色、服役缺口、近单状态拉到同一屏对读。</p>
        <p className="mono">
          回退拨：{policy.mode || "—"} / {policy.hold_sec ?? "—"}s
        </p>
        {data.口径 && (
          <p className="mono policy-note">
            红服役口径：{data.口径.red_service_arm} —— {data.口径.red_service_policy}
          </p>
        )}
        <p className={`mono ${data.对账一致 ? "cyan" : "coral"}`}>
          对账：{data.对账一致 ? "角色/启动色/缺口一致" : `${issues.length} 处裂账`}
        </p>
      </section>

      {!data.对账一致 && (
        <section className="panel">
          <h2 className="coral">对账裂账</h2>
          <table className="table">
            <thead>
              <tr>
                <th>板卡</th>
                <th>问题</th>
              </tr>
            </thead>
            <tbody>
              {issues.map((x, i) => (
                <tr key={i}>
                  <td>#{x.board_id}</td>
                  <td className="coral">{x.issue}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="panel">
        <h2>闪槽投影</h2>
        <table className="table">
          <thead>
            <tr>
              <th>板卡</th>
              <th>槽</th>
              <th>角色灯</th>
              <th>服役</th>
              <th>写态</th>
              <th>板现运行</th>
            </tr>
          </thead>
          <tbody>
            {slots.map((r) => (
              <tr key={`${r.board_id}-${r.slot_key}`}>
                <td>{r.board_name}</td>
                <td>{r.slot_key}</td>
                <td>
                  <SlotLamp role={r.role} color={r.boot_color} service={r.service} />
                </td>
                <td className={r.service?.healthy ? "cyan" : "coral"}>{r.service?.service_state}</td>
                <td>{r.write_state}</td>
                <td className="cyan">{r.active_slot}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h2>启动链投影</h2>
        <table className="table">
          <thead>
            <tr>
              <th>板卡</th>
              <th>启动色</th>
              <th>连败</th>
              <th>服役缺口</th>
              <th>算现运行</th>
              <th>在途槽</th>
            </tr>
          </thead>
          <tbody>
            {boots.map((r) => (
              <tr key={r.board_id}>
                <td>#{r.board_id}</td>
                <td>
                  <BootLamp color={r.color} />
                </td>
                <td>{r.fail_streak}</td>
                <td>
                  <GapBadge gap={r.service_gap} />
                </td>
                <td className={r.counts_as_active ? "cyan" : "muted"}>
                  {r.counts_as_active ? "是" : "否"}
                </td>
                <td>{r.pending_slot || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h2>服役缺口</h2>
        <table className="table">
          <thead>
            <tr>
              <th>#</th>
              <th>板卡</th>
              <th>槽</th>
              <th>状态</th>
              <th>连红</th>
              <th>开于</th>
              <th>收口因由</th>
            </tr>
          </thead>
          <tbody>
            {gaps.length === 0 ? (
              <tr>
                <td colSpan={7} className="muted">
                  暂无缺口
                </td>
              </tr>
            ) : (
              gaps.map((g) => (
                <tr key={g.id}>
                  <td>{g.id}</td>
                  <td>{g.board_name}</td>
                  <td>{g.slot_key}</td>
                  <td>
                    <GapBadge gap={g} />
                  </td>
                  <td>{g.red_count}</td>
                  <td className="muted">{g.opened_at}</td>
                  <td>{g.close_cause || "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h2>写闪近单</h2>
        <table className="table">
          <thead>
            <tr>
              <th>ID</th>
              <th>板卡</th>
              <th>目标槽</th>
              <th>状态</th>
            </tr>
          </thead>
          <tbody>
            {orders.length === 0 ? (
              <tr>
                <td colSpan={4} className="muted">
                  暂无近单
                </td>
              </tr>
            ) : (
              orders.map((r) => (
                <tr key={r.id}>
                  <td>{r.id}</td>
                  <td>#{r.board_id}</td>
                  <td>{r.target_slot}</td>
                  <td>{r.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </div>
  );
}
