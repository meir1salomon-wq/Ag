// כלי בסיס: בניית אלמנטים, פניות לשרת, תאריכים ומספרים. כל טקסט נכנס כטקסט, אף פעם לא כ-HTML.

export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "data") Object.assign(el.dataset, v);
    else if (k === "style") Object.assign(el.style, v);
    else if (k === "value" || k === "checked" || k === "disabled" || k === "indeterminate") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, kids);
  return el;
}

function add(el, kids) {
  for (const kid of kids.flat(Infinity)) if (kid !== null && kid !== undefined && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
}

export function fill(el, ...kids) {
  el.replaceChildren();
  add(el, kids);
  return el;
}

const SVG = "http://www.w3.org/2000/svg";
export function s(tag, props = {}, ...kids) {
  const el = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(props)) if (v !== undefined && v !== null) el.setAttribute(k, v);
  add(el, kids);
  return el;
}

export const icon = (name, cls = "") => s("svg", { class: `icon ${cls}`, "aria-hidden": "true" }, s("use", { href: `/static/icons.svg#${name}` }));

export const button = (label, props = {}, ico) => h("button", { type: "button", ...props, class: `btn ${props.class ?? ""}` }, ico && icon(ico), label);
export const iconButton = (label, ico, props = {}) =>
  h("button", { type: "button", "aria-label": label, title: label, ...props, class: `btn plain ${props.class ?? ""}` }, icon(ico));

export class ApiError extends Error { constructor(message, status) { super(message); this.status = status; } }

export async function api(path, { method, body } = {}) {
  let r;
  try {
    r = await fetch(path, { method: method ?? (body ? "POST" : "GET"), headers: body ? { "Content-Type": "application/json" } : undefined, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError("אין תקשורת עם השרת. ודאו שהתוכנה פועלת במחשב.", 0);
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 401 && path !== "/api/login") { dispatchEvent(new Event("need-login")); }
  if (!r.ok) throw new ApiError(data.error ?? "הפעולה לא הצליחה.", r.status);
  return data;
}

export function toast(text, ok = true) {
  const el = h("div", { class: "toast" }, icon(ok ? "check" : "circle-alert"), text);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), ok ? 3500 : 7000);
}

/** מריץ פעולה מכפתור: נועל אותו בזמן העבודה, ומציג הודעה אם נכשלה. */
export const act = (fn) => async (e) => {
  e.preventDefault?.();
  const b = e.submitter ?? e.currentTarget;
  if (b) b.disabled = true;
  try { return await fn(e); } catch (err) { if (!(err instanceof ApiError)) console.error(err); toast(err.message, false); } finally { if (b) b.disabled = false; }
};

let sample = null;
/** משמיע משפט בקול של הסוכן, כמו שהלקוח ישמע אותו. */
export async function hear(text, voice = "noa", speed = 1) {
  sample?.pause();
  const r = await fetch(`/api/voice?voice=${encodeURIComponent(voice)}&speed=${speed}&text=${encodeURIComponent(text)}`);
  if (!r.ok) throw new ApiError((await r.json().catch(() => ({}))).error ?? "אי אפשר להשמיע כרגע.", r.status);
  sample = new Audio(URL.createObjectURL(await r.blob()));
  await sample.play();
}

/** חלון עם טופס. ``build`` מחזירה את התוכן, ו-``submit`` מקבלת את הערכים. חלון שנשלח בהצלחה נסגר. */
export function ask({ title, build, confirm = "אישור", danger = false, submit }) {
  const error = h("div", { class: "note bad", role: "alert", hidden: true });
  const ok = h("button", { class: `btn ${danger ? "hang" : "primary"}`, type: "submit" }, confirm);
  const form = h("form", {
    onsubmit: async (e) => {
      e.preventDefault();
      ok.disabled = true;
      error.hidden = true;
      try { await submit(Object.fromEntries(new FormData(form)), form); box.close(); } catch (err) { fill(error, icon("circle-alert"), h("span", {}, err.message)); error.hidden = false; } finally { ok.disabled = false; }
    },
  }, h("h2", {}, title), build?.(), error, h("div", { class: "actions" }, button("ביטול", { onclick: () => box.close() }), ok));
  const box = h("dialog", { "aria-label": title, onclose: () => box.remove() }, form);
  document.body.append(box);
  box.showModal();
  return box;
}

export const field = (label, control, hint, cls = "") => h("label", { class: `field ${cls}` }, h("span", {}, label), control, hint && h("small", {}, hint));
export const empty = (title, text, ...more) => h("div", { class: "empty" }, h("strong", {}, title), text && h("p", {}, text), more);

/** בורר בין כמה אפשרויות. */
export function segmented(options, value, change, label) {
  const el = h("div", { class: "seg", role: "group", "aria-label": label });
  const draw = () => fill(el, options.map(([v, text]) => h("button", { type: "button", "aria-pressed": String(v === value), onclick: () => { value = v; draw(); change(v); } }, text)));
  draw();
  return el;
}

// ---------- מספרים ותאריכים

const num = new Intl.NumberFormat("he-IL", { maximumFractionDigits: 1 });
const day = new Intl.DateTimeFormat("he-IL", { weekday: "long", day: "numeric", month: "long" });
const short = new Intl.DateTimeFormat("he-IL", { day: "numeric", month: "numeric" });
const hour = new Intl.DateTimeFormat("he-IL", { hour: "2-digit", minute: "2-digit" });

export const fmt = {
  num: (n) => num.format(n),
  percent: (a, b) => (b ? `${Math.round((100 * a) / b)}%` : "אין נתונים"),
  time: (d) => hour.format(new Date(d)),
  day: (d) => day.format(new Date(d)),
  short: (d) => short.format(new Date(d)),
  length(sec) {
    sec = Math.round(sec ?? 0);
    return sec < 60 ? `${sec} שנ׳` : `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")} דק׳`;
  },
  clock: (sec) => `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, "0")}`,
  when(d) {
    d = new Date(d);
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const days = Math.round((new Date(d).setHours(0, 0, 0, 0) - today) / 864e5);
    const near = { 0: "היום", 1: "מחר", "-1": "אתמול" }[days];
    return `${near ?? short.format(d)} ${hour.format(d)}`;
  },
  phone(p) {
    if (!p) return "";
    const m = /^(0(?:5\d|7\d|[2-4689]))(\d{3})(\d{4})$/.exec(p);
    return m ? `${m[1]}-${m[2]}-${m[3]}` : p;
  },
};

export const phone = (p) => h("span", { class: "ltr num" }, fmt.phone(p));
