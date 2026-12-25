// שיחה עם הסוכן מהדפדפן, בקול או בכתב
import { api, button, fill, fmt, h, icon, iconButton, phone, segmented, toast } from "../ui.js";
import { action, mode, objection, outcome } from "../labels.js";
import { ChatCall, VoiceCall } from "../call.js";
import { LiveStrip } from "../strip.js";
import { app, heading } from "../main.js";

const STATES = { connecting: "מתחבר", listening: ["מקשיב", "מקשיבה"], thinking: ["חושב", "חושבת"], speaking: ["מדבר", "מדברת"], ended: "השיחה הסתיימה" };

export default function talk(root) {
  const b = app.current;
  if (!b) {
    fill(root, heading("שיחה עם הסוכן"), h("div", { class: "card empty" }, h("strong", {}, "עוד אין עסק"), "מגדירים עסק אחד, ומיד אפשר לדבר איתו.", h("a", { class: "btn primary", href: "#/business" }, "להגדרת עסק")));
    return null;
  }
  const female = b.gender !== "m", say = (k) => (Array.isArray(STATES[k]) ? STATES[k][female ? 1 : 0] : STATES[k]);
  let call = null, strip = null, direction = "inbound", callId = null, reply = null, merged = null, typing = null;

  const state = h("span", { class: "state", role: "status" }), timer = h("span", { class: "soft num" });
  const canvas = h("canvas", { "aria-hidden": "true" });
  const stripBox = h("div", { class: "strip", hidden: true }, canvas, h("span", { class: "lane customer" }, "הלקוח"), h("span", { class: "lane agent" }, b.agent));
  const log = h("div", { class: "talklog", role: "log", "aria-live": "polite" }), controls = h("div", { class: "controls", hidden: true });
  const known = h("div", {});
  let clock = null, started = 0;

  const setState = (k) => { state.dataset.state = k; fill(state, h("i"), say(k)); };
  const bottom = () => { log.scrollTop = log.scrollHeight; };

  function idle() {
    fill(log, h("div", { class: "idle" },
      h("h2", {}, `לדבר עם ${b.agent}, כאילו התקשרת אל ${b.name}`),
      h("p", { class: "soft" }, "מדברים רגיל ומתפרצים באמצע אם רוצים. כדאי לנסות להתנגד, לשאול על המחיר או לבקש לבטל."),
      segmented([["inbound", "הלקוח מתקשר"], ["outbound", `${b.agent} ${female ? "מתקשרת" : "מתקשר"}`]], direction, (v) => { direction = v; }, "מי מתקשר"),
      button("להתחיל שיחה", { class: "call large", onclick: () => begin(true) }, "phone"),
      button("להתכתב במקום לדבר", { class: "plain", onclick: () => begin(false) }, "keyboard")));
    fill(state);
    timer.textContent = "";
    stripBox.hidden = controls.hidden = true;
    card({});
  }

  function bubble(who, text, meta) {
    const words = h("div", {}, text), extra = h("div", { class: "meta" }, meta);
    const el = h("div", { class: `bubble ${who}` }, words, extra);
    typing?.remove();
    log.append(el);
    bottom();
    return { el, words, extra, text };
  }

  function wait() {
    typing?.remove();
    typing = h("div", { class: "bubble agent", "aria-label": `${b.agent} ${female ? "עונה" : "עונה"}` }, h("span", { class: "dots" }, h("i"), h("i"), h("i")));
    log.append(typing);
    bottom();
  }

  const on = {
    call: (e) => { callId = e.id; },
    state: (e) => setState(e.state),
    customer(e) {
      if (merged) { merged.el.remove(); merged = null; }        // הלקוח המשיך לדבר לפני שנענה: האמירה המלאה מחליפה את החלקית
      on.lastCustomer = bubble("customer", e.text);
      reply = null;
      if (!(call instanceof VoiceCall)) wait();
    },
    agent(e) {
      if (reply) { reply.text += ` ${e.text}`; reply.words.textContent = reply.text; bottom(); } else reply = bubble("agent", e.text);
    },
    cut(e) {
      if (!reply) return;
      if (e.heard) { reply.words.textContent = `${e.heard}...`; reply.extra.append("הלקוח נכנס לדברים"); } else { reply.el.remove(); merged = on.lastCustomer; }
      reply = null;
    },
    timing: (e) => { reply?.extra.append(h("span", { class: "num", title: `תגובה ראשונה ${e.wait} · תמלול ${e.stt ?? "?"} · טקסט ${e.text ?? "?"} · קול ${e.voice ?? "?"}` }, e.answer == null ? `תגובה תוך ${fmt.num(e.wait)} שנ׳` : `תשובה תוך ${fmt.num(e.answer)} שנ׳`,
      // כשזה איטי, מראים איפה הלך הזמן. ככה אפשר לדעת מה לתקן במחשב הזה
      (e.answer ?? e.wait) > 3 && e.stt != null ? ` · שמיעה ${fmt.num(e.stt)}${e.llm != null ? `, חשיבה ${fmt.num(e.llm)}` : ""}` : "")); },
    card,
    transfer: (e) => { log.append(h("p", { class: "event" }, "השיחה מועברת לנציג אנושי ", phone(e.to))); bottom(); },
    ended() { /* הצ'אט הסתיים. הסיכום מגיע אחרי הסגירה */ },
    error: (e) => toast(e.text, false),
    closed: finish,
  };

  function card(c) {
    const rows = [
      ["הלקוח", [c.name, c.phone && phone(c.phone), c.email].filter(Boolean).flatMap((x, i) => (i ? [" · ", x] : [x]))],
      ["סוג השיחה", mode(c.mode)],
      ["במילים של הלקוח", c.topic],
      ["מה חשוב לו", (c.learned ?? []).map(([, a]) => h("div", {}, a))],
      ["מה מעכב", (c.objections ?? []).map(objection).join(", ")],
      ["מה נסגר", (c.actions ?? []).length ? h("ul", {}, c.actions.map((a) => h("li", {}, h("span", { class: "ok" }, icon("check")), a.kind === "book" && c.booked ? `${action(a)}, ${fmt.when(c.booked)}` : action(a)))) : ""],
    ].filter(([, v]) => v && v.length !== 0);
    fill(known, rows.length ? h("dl", { class: "known" }, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)]))
      : h("p", { class: "known soft" }, "שם, טלפון, מה חשוב ללקוח ומה סוכם. הפרטים יתמלאו כאן תוך כדי השיחה."));
  }

  async function begin(voice) {
    fill(log);
    callId = reply = merged = null;
    card({});
    setState("connecting");
    const receive = (e) => on[e.kind]?.(e), params = { business: b.id, direction };
    call = voice ? new VoiceCall(params, receive, (lane, v) => strip?.level(lane, v)) : new ChatCall(params, receive);
    const mine = call;
    try { await call.start(); } catch (e) { toast(e.message, false); idle(); call = null; return; }
    if (mine.done) return;
    started = Date.now();
    clock = setInterval(() => { timer.textContent = fmt.clock((Date.now() - started) / 1000); }, 500);
    if (voice) {
      stripBox.hidden = false;
      strip = new LiveStrip(canvas);
      const mute = iconButton("השתקת המיקרופון", "mic", { "aria-pressed": "false", onclick: () => {
        call.muted = !call.muted;
        mute.setAttribute("aria-pressed", call.muted);
        fill(mute, icon(call.muted ? "mic-off" : "mic"), call.muted ? "מושתק" : "");
      } });
      fill(controls, mute, button("לנתק", { class: "hang", onclick: () => call.hangup() }, "phone-off"));
    } else {
      setState("listening");
      const text = h("input", { "aria-label": "הודעה ללקוח", placeholder: "לכתוב כאילו מדברים", autocomplete: "off", maxlength: 600 });
      fill(controls, h("form", { onsubmit: (e) => {
        e.preventDefault();
        if (!text.value.trim() || call.done) return;
        on.customer({ text: text.value.trim() });
        call.send(text.value.trim());
        text.value = "";
      } }, text, h("button", { class: "btn primary", type: "submit", "aria-label": "לשלוח" }, icon("send"))),
      button("לסיים", { onclick: () => call.hangup() }));
      text.focus();
    }
    controls.hidden = false;
  }

  function finish() {
    clearInterval(clock);
    strip?.stop();
    strip = null;
    typing?.remove();
    setState("ended");
    if (!callId) { idle(); return; }
    const box = h("div", { class: "event" }, "מסכם את השיחה...");
    log.append(box);
    fill(controls, button("שיחה חדשה", { class: "call", onclick: () => begin(call instanceof VoiceCall) }, "phone"), h("a", { class: "btn", href: `#/calls/${callId}` }, "לפרטי השיחה"));
    bottom();
    const id = callId;
    (async () => {
      for (let i = 0; i < 90 && box.isConnected; i++) {
        const c = await api(`/api/calls/${id}`).catch(() => null);
        if (c?.ended) { fill(box, outcome(c.outcome), h("p", { style: { marginTop: "4px" } }, c.summary)); bottom(); return; }
        await new Promise((r) => setTimeout(r, 1000));
      }
    })();
  }

  fill(root, heading("שיחה עם הסוכן", { all: false }), h("div", { class: "talk" },
    h("section", { class: "card stage", "aria-label": "השיחה" }, h("div", { class: "who" }, h("div", { class: "grow" }, h("h2", {}, b.agent), h("p", { class: "soft small" }, `${b.name}. ${b.category}`)), state, timer), stripBox, log, controls),
    h("section", { class: "card" }, h("header", {}, h("h2", {}, `מה ${b.agent} ${female ? "הבינה" : "הבין"}`)), known)));
  idle();
  return () => { clearInterval(clock); strip?.stop(); if (call && !call.done) { call.on = () => {}; call.hangup(); } };
}
