import React, { useEffect, useState } from "react";
import { api } from "../api";
import { SlotLamp } from "../lamp";

export default function Slots() {
  const [rows, setRows] = useState([]);
  const load = () => api.slots().then(setRows);
  useEffect(() => {
    load();
  }, []);

  return (
    <section className="panel">
      <h1>闪槽</h1>
      <p className="muted">
        每块板 A/B 双槽。现运行槽与空闲槽角色要能一眼分清；现运行红灯服役会显示为「现运行/缺口」，不混同空闲。
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>板卡</th>
            <th>槽</th>
            <th>角色灯</th>
            <th>服役</th>
            <th>固件</th>
            <th>写态</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.board_name}</td>
              <td>
                {r.slot_key}
                {r.is_active_slot ? <span className="muted"> ●</span> : null}
              </td>
              <td>
                <SlotLamp role={r.role} color={r.boot_color} service={r.service} />
              </td>
              <td className={r.service?.healthy ? "cyan" : "coral"}>{r.service?.service_state}</td>
              <td>{r.firmware_version || "—"}</td>
              <td>{r.write_state}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
