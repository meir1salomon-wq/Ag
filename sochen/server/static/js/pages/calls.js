// כל השיחות, ושיחה בודדת: הקלטה, תמלול, סיכום ותיקון תשובות
import { act, api, ask, button, empty, field, fill, fmt, h, icon, iconButton, phone, toast } from "../ui.js";
import { action, channel, channelIcon, mode, objection, outcome, TICKETS } from "../labels.js";
import { drawWave } from "../strip.js";
import { app, heading, reload } from "../main.js";
import { live } from "../live.js";

export default async function calls(root, [id]) {
  if (id) return detail(root, id);
  const list = h("div", {}), search = h("input", { type: "search", placeholder: "חיפוש לפי שם, טלפון או תוכן", "aria-label": "חיפוש", style: { maxWidth: "300px" }, oninput: draw });
  fill(root, heading("שיחות", { extra: search }), live(), list);
  let rows = [];

  function draw() {
    const words = search.value.trim().split(/\s+/).filter(Boolean);
    const shown = rows.filter((c) => { const text = [c.name, c.phone, fmt.phone(c.phone), c.summary, outcome(c.outcome).textContent].join(" "); return words.every((w) => text.includes(w)); });
    fill(list, h("div", { class: "card" }, !rows.length ? empty("עוד לא היו שיחות", "כל שיחה, מהטלפון או מהדפדפן, תופיע כאן עם הקלטה, תמלול וסיכום.")
      : !shown.length ? empty("לא נמצאו שיחות", "אפשר לנסות מילה אחרת.")
        : h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["מתי", "לקוח", "תוצאה", "מה היה בשיחה", "משך"].map((x, i) => h("th", { class: i > 2 ? "hide-narrow" : "" }, x)), !app.business && app.businesses.length > 1 && h("th", { class: "hide-narrow" }, "עסק"))),
          h("tbody", {}, shown.map((c) => h("tr", { class: "link", tabindex: 0, onclick: () => { location.hash = `#/calls/${c.id}`; }, onkeydown: (e) => { if (e.key === "Enter") location.hash = `#/calls/${c.id}`; } },
            h("td", { class: "num", style: { whiteSpace: "nowrap" } }, h("span", { class: "row", style: { gap: "8px" } }, h("span", { class: "soft", title: channel(c), style: { display: "inline-flex" } }, icon(channelIcon(c))), fmt.when(c.started))),
            h("td", {}, c.name ? [c.name, h("div", { class: "small soft" }, phone(c.phone))] : c.phone ? phone(c.phone) : h("span", { class: "soft" }, c.channel === "phone" ? "מספר חסוי" : channel(c))),
            h("td", {}, c.ended ? outcome(c.outcome) : h("span", { class: "tag" }, "בשיחה")), h("td", { class: "clip hide-narrow" }, c.summary), h("td", { class: "num hide-narrow", style: { whiteSpace: "nowrap" } }, fmt.length(c.seconds)),
            !app.business && app.businesses.length > 1 && h("td", { class: "hide-narrow" }, app.name(c.business)))))))));
  }
  const load = async () => { rows = await api(`/api/calls?business=${app.business}&limit=300`); draw(); };
  const again = (e) => { if (e.detail.kind === "ended") load(); };
  app.addEventListener("live", again);
  await load();
  return () => app.removeEventListener("live", again);
}

async function detail(root, id) {
  const c = await api(`/api/calls/${id}`), female = app.businesses.find((b) => b.id === c.business)?.gender !== "m";
  const audio = c.has_recording ? new Audio(`/api/calls/${id}/recording`) : null;
  const bubbles = [];
  const again = (e) => { if (e.detail.kind === "ended" && e.detail.id === id) reload(); };
  if (!c.ended) app.addEventListener("live", again);

  // ---- הקלטה
  function player() {
    if (!audio) return null;
    const canvas = h("canvas", { "aria-hidden": "true" }), time = h("time", {}), toggle = h("button", { class: "btn primary round", type: "button", onclick: () => (audio.paused ? audio.play().catch(() => toast("ההקלטה לא נפתחה.", false)) : audio.pause()) });
    const total = () => (Number.isFinite(audio.duration) ? audio.duration : c.seconds) || 1;
    const slide = h("input", { type: "range", class: "sr", min: 0, max: Math.round(c.seconds), "aria-label": "מיקום בהקלטה", oninput: (e) => { audio.currentTime = +e.target.value; } });
    const draw = () => {
      if (c.wave) drawWave(canvas, c.wave, audio.currentTime / total());
      time.textContent = `${fmt.clock(audio.currentTime)} / ${fmt.clock(total())}`;
      slide.value = audio.currentTime;
      const at = bubbles.findLast((b) => b.at <= audio.currentTime + 0.2);
      for (const b of bubbles) b.el.classList.toggle("now", b === at && !audio.paused);
    };
    const label = () => { toggle.setAttribute("aria-label", audio.paused ? "להשמיע" : "לעצור"); fill(toggle, icon(audio.paused ? "play" : "pause")); draw(); };
    for (const e of ["play", "pause", "ended"]) audio.addEventListener(e, label);
    audio.addEventListener("timeupdate", draw);
    audio.addEventListener("loadedmetadata", draw);
    canvas.addEventListener("click", (e) => { audio.currentTime = (e.offsetX / canvas.clientWidth) * total(); });
    label();
    addEventListener("resize", draw);
    requestAnimationFrame(draw);
    return h("div", { class: "player" }, toggle, canvas, slide, time);
  }

  function teach(question, answer) {
    ask({
      title: "איך היה נכון לענות?", confirm: "ללמד", build: () => [
        h("p", { class: "soft" }, "מעכשיו, כשלקוח ישאל את זה, זאת תהיה התשובה. אפשר לשנות אותה אחר כך בהגדרת העסק."),
        field("כשלקוח שואל", h("input", { name: "question", required: true, value: question })), field("התשובה הנכונה", h("textarea", { name: "answer", required: true, autofocus: true, placeholder: answer }))],
      async submit(v) { await api("/api/teach", { body: { business: c.business, ...v } }); toast("נלמד. התשובה כבר פעילה."); },
    });
  }

  let asked = "";
  const lines = c.turns.map((t) => {
    if (t.role === "event") return h("p", { class: "event" }, t.text, t.meta.heard && `, אחרי: "${t.meta.heard}"`);
    const mine = t.role === "agent", question = asked;
    if (!mine) asked = t.text;
    const el = h("div", { class: `bubble ${mine ? "agent" : "customer"} ${audio ? "seek" : ""}`, onclick: (e) => { if (audio && !e.target.closest("button")) { audio.currentTime = Math.max(0, t.at - (mine ? 0 : Math.min(3, t.text.length / 14))); audio.play(); } } },
      t.text, h("div", { class: "meta" }, h("span", { class: "num" }, fmt.clock(t.at)), mine && question && h("button", { type: "button", onclick: () => teach(question, t.text) }, "לתקן את התשובה")));
    bubbles.push({ el, at: t.at });
    return el;
  });

  const st = c.state, facts = [
    ["טלפון", c.phone && phone(c.phone)], ["אימייל", st.email], ["סוג השיחה", mode(c.mode)], ["במילים של הלקוח", st.topic],
    ["מה חשוב לו", (st.learned ?? []).map(([q, a]) => h("div", {}, a, h("div", { class: "small soft", style: { fontWeight: 400 } }, q)))],
    ["מה עיכב", Object.keys(st.objections ?? {}).map(objection).join(", ")], ["מה נעשה", (st.actions ?? []).map((a) => h("div", {}, action(a), ["book", "visit_moved"].includes(a.kind) && a.slot && `, ${fmt.when(a.slot)}`))],
    ["מה עכשיו", st.next_step], ["זמן עד תשובה", c.answer_wait != null && `${fmt.num(c.answer_wait)} שניות`],
    ["זמן עד תגובה ראשונה", c.wait !== null && `${fmt.num(c.wait)} שניות`],
  ].filter(([, v]) => v && v.length !== 0);

  const block = () => ask({
    title: c.blocked ? "להסיר מרשימת החסימה?" : "לא להתקשר יותר למספר הזה?", confirm: c.blocked ? "להסיר" : "לחסום", danger: !c.blocked,
    build: () => h("p", {}, c.blocked ? "הסוכן יוכל שוב להתקשר ללקוח." : "הסוכן לא יתקשר אליו יותר. הלקוח עדיין יכול להתקשר אליכם."),
    async submit() { await api("/api/blocked", { body: { phone: c.phone, remove: c.blocked } }); reload(); },
  });
  fill(root, h("div", { class: "head" }, h("a", { class: "btn plain", href: "#/calls", "aria-label": "חזרה לכל השיחות" }, icon("chevron-right")),
    h("h1", {}, c.name || (c.phone ? phone(c.phone) : "שיחה"), h("div", { class: "small soft", style: { fontWeight: 400 } }, `${channel(c)}, ${fmt.when(c.started)}, ${fmt.length(c.seconds)}. ${app.name(c.business)}`)),
    c.phone && button(c.blocked ? "חסום לשיחות יוצאות" : "לא להתקשר יותר", { onclick: block }, "ban"),
    c.phone && !c.blocked && h("a", { class: "btn call", href: `#/dial/${c.phone}/${encodeURIComponent(c.name ?? "")}` }, icon("phone"), "להתקשר")),
  h("div", { class: "detail" },
    h("section", { class: "card", "aria-label": "תמלול" }, player(), lines.length ? h("div", { class: "transcript" }, lines) : empty("אין תמלול", "השיחה לא התקיימה.")),
    h("div", { class: "stack" },
      h("section", { class: "card pad stack tight" }, c.ended ? outcome(c.outcome) : "השיחה עוד מתנהלת", h("p", {}, c.summary)),
      facts.length > 0 && h("section", { class: "card" }, h("dl", { class: "known" }, facts.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))),
      c.tickets.length > 0 && h("section", { class: "card" }, h("header", {}, h("h2", {}, "הבטחות מהשיחה")), c.tickets.map((t) => h("div", { class: `item ${t.status === "open" ? "" : "done"}` }, icon(t.status === "open" ? TICKETS[t.kind]?.[1] ?? "clock" : "check"), h("div", {}, h("div", {}, t.title), h("p", { class: "small soft" }, t.details))))))));
  return () => { audio?.pause(); app.removeEventListener("live", again); };
}
