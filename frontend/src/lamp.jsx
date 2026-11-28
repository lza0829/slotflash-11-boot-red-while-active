import React from "react";

// 角色灯：把「降空闲」与「挂缺口」从视觉上分开。
//   run  —— 现运行且服役正常（青）
//   gap  —— 现运行但红灯服役、缺口挂起（红，且带「缺口」字样，不复用空闲样式）
//   idle —— 非现运行（灰）
// 口径以服务端回显的 service 为准，前端不再自行推断 role/color 组合。
export function SlotLamp({ role, color, service }) {
  const state = service?.service_state;
  let cls = "idle";
  let label = `${role ?? "—"}/${color ?? "—"}`;
  if (role === "现运行") {
    if (state === "缺口挂起" || state === "红灯无缺口") {
      cls = "gap";
      label = `现运行/缺口`;
    } else {
      cls = "run";
      label = `现运行/${color}`;
    }
  } else {
    label = `${role ?? "—"}/${color ?? "—"}`;
  }
  const title = service?.detail || "";
  return (
    <span className={`slot-lamp ${cls}`} title={title}>
      <i />
      {label}
    </span>
  );
}

export function BootLamp({ color }) {
  const cls = color === "绿" ? "ok" : color === "红" ? "bad" : color === "黄" ? "warn" : "idle";
  return (
    <span className={`slot-lamp ${cls}`}>
      <i />
      {color}
    </span>
  );
}

// 服役缺口徽标：挂起（红）/ 已消（灰）。
export function GapBadge({ gap }) {
  if (!gap) return <span className="muted">—</span>;
  const open = gap.state === "挂起";
  return (
    <span className={`slot-lamp ${open ? "bad" : "idle"}`} title={gap.reason || gap.close_cause || ""}>
      <i />
      {gap.state}
      {gap.red_count != null ? ` ×${gap.red_count}` : ""}
    </span>
  );
}
