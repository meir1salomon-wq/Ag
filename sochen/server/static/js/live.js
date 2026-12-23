// שיחות שמתנהלות ממש עכשיו, עם התמלול שלהן
import { act, api, button, fill, h, icon, phone } from "./ui.js";
import { channel, channelIcon } from "./labels.js";
import { app } from "./main.js";

const STATE = { listening: "הלקוח מדבר", thinking: "חושבים על תשובה", speaking: "הסוכן מדבר" };

/** ``quiet``: כשאין שיחות לא מוצג כלום. */
export function live({ quiet = false } = {}) {
  const box = h("section", { class: "card", hidden: true, style: { marginBottom: "20px" } }), now = new Map();
  let dialing = [];

  function draw() {
    if (!box.isConnected && box.dataset.shown) { app.removeEventListener("live", on); return; }
    box.dataset.shown = "1";
    const shown = [...now.values()].filter((c) => !app.business || c.business === app.business);
    box.hidden = quiet && !shown.length && !dialing.length;
    fill(box, h("header", {}, h("h2", {}, shown.length === 1 ? "שיחה אחת עכשיו" : shown.length ? `${shown.length} שיחות עכשיו` : dialing.length ? "מחייגים" : "אין שיחות כרגע")),
      dialing.map((d) => h("div", { class: "item" }, icon("phone-outgoing"), h("div", { class: "grow" }, "מתקשרים אל ", phone(d.phone)))),
      shown.map((c) => h("div", { class: "item" }, icon(channelIcon(c)),
        h("div", { class: "grow stack tight" }, h("div", { class: "row" }, h("strong", {}, c.phone ? phone(c.phone) : channel(c)), h("span", { class: "soft small" }, `${app.name(c.business)} · ${STATE[c.state] ?? "מתחילים"}`)),
          c.turns.slice(-3).map((t) => h("p", { class: "small" }, h("span", { class: "soft" }, t.role === "agent" ? "הסוכן: " : "הלקוח: "), t.text))),
        button("לנתק", { class: "slim danger", onclick: act(() => api(`/api/live/${c.id}/hangup`, { method: "POST" })) }))));
  }

  function on({ detail: e }) {
    if (e.kind === "dialing") dialing.push(e);
    else if (e.kind === "started") { dialing = dialing.filter((d) => d.phone !== e.phone); now.set(e.id, { ...e, turns: [] }); } else if (e.kind === "ended" || e.kind === "refused") { dialing = []; now.delete(e.id); } else if (e.kind === "call") {
      const c = now.get(e.id);
      if (!c) return;
      if (e.event === "state") c.state = e.data.state;
      if (e.event === "customer") c.turns.push({ role: "customer", text: e.data.text });
      if (e.event === "agent") { const last = c.turns.at(-1); if (last?.role === "agent") last.text += ` ${e.data.text}`; else c.turns.push({ role: "agent", text: e.data.text }); }
    } else return;
    draw();
  }
  app.addEventListener("live", on);
  api("/api/live").then((list) => { for (const c of list) now.set(c.id, c); draw(); }).catch(() => {});
  return box;
}
