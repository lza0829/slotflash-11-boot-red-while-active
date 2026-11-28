import React, { useEffect, useState } from "react";
import { api } from "../api";
import { SlotLamp, BootLamp, GapBadge } from "../lamp";

export default function Boot() {
  const [rows, setRows] = useState([]);
  const [policy, setPolicy] = useState(null);
  const load = () =>
    Promise.all([api.boot(), api.bootPolicy()]).then(([r, p]) => {
      setRows(r);
      setPolicy(p);
    });
  useEffect(() => {
    load();
  }, []);

  return (
    <section className="panel">
      <h1>启动链</h1>
      <p className="muted">
        切槽启动后对读现运行槽、启动色与服役缺口。现运行槽连红不降空闲，改挂「服役缺口」，翻绿自动消缺。
      </p>
      {policy && (
        <p className="mono policy-note">
          口径：{policy.red_service_arm} —— {policy.red_service_policy}
        </p>
      )}
      <table className="table">
        <thead>
          <tr>
            <th>板卡</th>
            <th>现运行</th>
            <th>角色灯</th>
            <th>启动色</th>
            <th>连败</th>
            <th>服役缺口</th>
            <th>在途槽</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.board_id}>
              <td>{r.board_name}</td>
              <td className="cyan">{r.active_slot}</td>
              <td>
                <SlotLamp
                  role={r.role}
                  color={r.color}
                  service={{ service_state: r.service_state, detail: r.service_detail }}
                />
              </td>
              <td>
                <BootLamp color={r.color} />
              </td>
              <td>{r.fail_streak}</td>
              <td>
                <GapBadge gap={r.service_gap} />
              </td>
              <td>{r.pending_slot || "—"}</td>
              <td className="row">
                <button
                  className="btn"
                  onClick={() => api.switchSlot({ board_id: r.board_id, target_slot: "A" }).then(load)}
                >
                  切 A
                </button>
                <button
                  className="btn"
                  onClick={() => api.switchSlot({ board_id: r.board_id, target_slot: "B" }).then(load)}
                >
                  切 B
                </button>
                <button
                  className="btn danger"
                  onClick={() => api.setBootColor(r.board_id, { color: "红" }).then(load)}
                >
                  打红
                </button>
                <button
                  className="btn"
                  onClick={() => api.setBootColor(r.board_id, { color: "绿" }).then(load)}
                >
                  翻绿
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
