// טופס שנבנה מתוך תיאור של שדות. הערכים נערכים ישירות בתוך אובייקט הנתונים של העסק.
import { act, button, fill, h, hear, icon, iconButton } from "./ui.js";

const blank = (v) => v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length) || (typeof v === "object" && !Object.keys(v).length);

/** גישה לשדה לפי נתיב כמו "agent.name". כתיבה יוצרת את מה שחסר בדרך, וערך ריק מוחק את השדה. */
export function ref(root, path, changed) {
  const keys = path.split("."), last = keys.pop();
  return {
    get: () => keys.reduce((o, k) => o?.[k], root)?.[last],
    set(v) {
      if (blank(v)) { const o = keys.reduce((x, k) => x?.[k], root); if (o) delete o[last]; } else keys.reduce((o, k) => (o[k] ??= {}), root)[last] = v;
      changed();
    },
  };
}

const GROUPS = ["list", "hours", "lines", "many", "services", "problems"];      // כמה פקדים ביחד, ולכן לא תווית של אחד מהם
const wrap = (f, control) => h(GROUPS.includes(f.type) ? "div" : "label", { class: `field ${f.wide || [...GROUPS, "long", "tags"].includes(f.type) ? "full" : ""}` },
  f.label && h("span", {}, f.label), control, f.hint && h("small", {}, f.hint));

const VOICES = { noa: "נועה", maya: "מאיה", lily: "לילי", tamar: "תמר", shira: "שירה", yael: "יעל", emma: "אמה", sara: "שרה", adam: "אדם", daniel: "דניאל", david: "דוד", jonathan: "יונתן", ethan: "איתן", michael: "מיכאל", ariel: "אריאל" };
const DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"];

const CONTROLS = {
  text: (f, r) => h("input", { value: r.get() ?? "", placeholder: f.placeholder, dir: f.dir, oninput: (e) => r.set(e.target.value) }),
  long: (f, r) => h("textarea", { value: String(r.get() ?? "").trim(), rows: f.rows ?? 3, placeholder: f.placeholder, oninput: (e) => r.set(e.target.value) }),
  number: (f, r) => h("input", { type: "number", step: f.step ?? "any", min: 0, value: r.get() ?? "", placeholder: f.placeholder, oninput: (e) => r.set(e.target.value === "" ? undefined : +e.target.value) }),
  tags: (f, r) => h("input", { value: (r.get() ?? []).join(", "), placeholder: f.placeholder, oninput: (e) => r.set(e.target.value.split(",").map((x) => x.trim()).filter(Boolean)) }),
  bool: (f, r) => h("span", { class: "check" }, h("input", { type: "checkbox", checked: r.get() ?? f.value ?? false, onchange: (e) => r.set(e.target.checked) }), f.text),
  choice(f, r) {
    const el = h("select", { onchange: (e) => r.set(e.target.value) });
    const draw = () => { fill(el, (typeof f.options === "function" ? f.options() : f.options).map(([v, t]) => h("option", { value: v }, t))); el.value = r.get() ?? f.value ?? ""; };
    if (typeof f.options === "function") el.addEventListener("focus", draw);
    draw();
    return el;
  },
  many: (f, r) => h("div", { class: "row wrap" }, f.options.map(([v, t]) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: (r.get() ?? f.value ?? []).includes(v), onchange: (e) => {
    const now = new Set(r.get() ?? f.value ?? []);
    now[e.target.checked ? "add" : "delete"](v);
    r.set(f.options.map(([x]) => x).filter((x) => now.has(x)));
  } }), t))),
  /** ``voices``: מה מותקן. ``sample``: מה אומרים כדי לשמוע את הקול. */
  voice(f, r) {
    const named = [...new Set([...Object.keys(VOICES), ...(f.voices ?? [])])];
    const el = h("select", { onchange: (e) => r.set(e.target.value) }, named.map((v) => h("option", { value: v }, VOICES[v] ?? v)));
    el.value = r.get() ?? "noa";
    return h("div", { class: "row" }, el, button("לשמוע", { onclick: act(() => hear(f.sample(el.value), el.value, f.speed?.() ?? 1)) }, "volume-2"));
  },
  /** מה מוכרים. מה שנהוג אצל עסק כזה כבר רשום: מסמנים מה יש, ורק אז כותבים מחיר. */
  services(f, r) {
    const list = r.get() ?? [], box = h("div", { class: "stack tight" });
    const row = (p) => {
      const put = (k, v) => { p[k] = v; r.set(list); }, number = (k) => (e) => put(k, e.target.value === "" ? undefined : +e.target.value);
      const cell = (label, el, cls = "") => h("label", { class: `field ${cls}` }, h("span", {}, label), el);
      const price = h("input", { type: "number", min: 0, step: "any", value: p.price ?? "", placeholder: p.eg !== undefined ? `למשל ${p.eg}` : "", oninput: number("price") });
      const more = h("div", { class: "more", hidden: p.on === false },
        cell("מחיר בשקלים", price), cell("עבור מה", h("input", { value: p.per ?? "", placeholder: "לטיפול, לחודש", oninput: (e) => put("per", e.target.value) })),
        f.timed && cell("כמה דקות זה לוקח", h("input", { type: "number", min: 5, step: 5, value: p.minutes ?? "", placeholder: "60", oninput: number("minutes") })),
        cell("מה כלול", h("input", { value: p.details ?? "", placeholder: p.eg_details ? `למשל: ${p.eg_details}` : "מה מקבלים במחיר הזה", oninput: (e) => put("details", e.target.value) }), "full"));
      const name = h("input", { value: p.name ?? "", placeholder: "שם השירות או המוצר", "aria-label": "שם", oninput: (e) => put("name", e.target.value) });
      const el = h("div", { class: `service ${p.on === false ? "off" : ""}` }, h("div", { class: "row" }, h("input", { type: "checkbox", checked: p.on !== false, "aria-label": `יש אצלי ${p.name ?? ""}`, onchange: (e) => {
        put("on", e.target.checked);
        more.hidden = !e.target.checked;
        el.classList.toggle("off", !e.target.checked);
        if (e.target.checked) price.focus();
      } }), name), more);
      return el;
    };
    const plus = h("div", {}, button("להוסיף עוד", { class: "slim", onclick: () => { const p = { on: true, name: "" }; list.push(p); r.set(list); const el = row(p); plus.before(el); el.querySelector("input:not([type=checkbox])").focus(); } }, "plus"));
    return fill(box, list.map(row), plus);
  },
  /** תקלות שהצעדים שלהן כבר כתובים. בעל העסק קורא, ומסמן מה מתאים אצלו. */
  problems(f, r) {
    const on = new Set(r.get() ?? []);
    return h("div", { class: "stack tight" }, f.options.map(([id, name, steps]) => h("details", { class: "rowbox" }, h("summary", {}, icon("chevron-left"),
      h("input", { type: "checkbox", checked: on.has(id), "aria-label": name, onclick: (e) => e.stopPropagation(), onchange: (e) => { on[e.target.checked ? "add" : "delete"](id); r.set(f.options.map(([x]) => x).filter((x) => on.has(x))); } }),
      h("span", { class: "name" }, name), h("span", { class: "small soft" }, steps.length === 1 ? "צעד אחד" : `${steps.length} צעדים`)), h("ol", { class: "steps" }, steps.map((x) => h("li", {}, x))))));
  },
  lines(f, r) {
    const box = h("div", { class: "stack tight" });
    const draw = (focus) => {
      const list = r.get() ?? [];
      fill(box, list.map((v, i) => h("div", { class: "row" }, h("input", { value: v, "aria-label": `${f.label ?? f.item} ${i + 1}`, oninput: (e) => { list[i] = e.target.value; r.set(list); }, onblur: (e) => { if (!e.target.value.trim() && list.length > i) { list.splice(i, 1); r.set(list); draw(); } } }),
        iconButton("להסיר", "x", { class: "slim", onclick: () => { list.splice(i, 1); r.set(list); draw(); } }))),
      h("div", {}, button(f.add ?? "להוסיף", { class: "slim", onclick: () => { r.set([...list, " "]); draw(true); } }, "plus")));
      if (focus) { const inputs = box.querySelectorAll("input"), el = inputs[inputs.length - 1]; el.value = ""; el.focus(); }
    };
    draw();
    return box;
  },
  hours(f, r) {
    const now = () => ({ ...(r.get() ?? {}) });
    return h("div", { class: "stack tight" }, DAYS.map((d) => {
      const [from, to] = String(now()[d] ?? f.usual?.[d] ?? "").split("-"), open = !!now()[d];
      const a = h("input", { type: "time", value: (from || "09:00").padStart(5, "0"), "aria-label": `${d}, פתיחה` }), b = h("input", { type: "time", value: (to || "17:00").padStart(5, "0"), "aria-label": `${d}, סגירה` });
      const on = h("input", { type: "checkbox", checked: open });
      const times = h("span", { class: "row", hidden: !open }, a, "עד", b), shut = h("span", { class: "soft", hidden: open }, "סגור");
      const save = () => {
        const v = now();
        if (on.checked && a.value && b.value) v[d] = `${a.value}-${b.value}`; else delete v[d];
        times.hidden = !on.checked;
        shut.hidden = on.checked;
        r.set(Object.fromEntries(DAYS.filter((x) => v[x]).map((x) => [x, v[x]])));
      };
      for (const el of [a, b, on]) el.addEventListener("change", save);
      return h("div", { class: "row", style: { minHeight: "38px" } }, h("label", { class: "check", style: { width: "92px" } }, on, d), times, shut);
    }));
  },
  list(f, r) {
    const box = h("div", { class: "stack tight" });
    const draw = (focus) => {
      const list = r.get() ?? [];
      const open = new Set([...box.querySelectorAll(":scope > details")].filter((d) => d.open).map((d) => d.item));
      fill(box, list.map((item, i) => {
        const name = h("span", { class: "name" }), title = () => { name.textContent = f.title(item) || `${f.one} ${i + 1}`; };
        title();
        const row = h("details", { class: "rowbox", open: open.has(item) || (focus && i === list.length - 1) }, h("summary", {}, icon("chevron-left"), name,
          iconButton(`להסיר ${f.one}`, "trash-2", { class: "slim", onclick: (e) => { e.preventDefault(); list.splice(i, 1); r.set(list); draw(); } })));
        const inside = h("div", { class: "formgrid" });
        const show = () => { if (row.open && !inside.childElementCount) fill(inside, fields(typeof f.fields === "function" ? f.fields(item, list, draw) : f.fields, item, () => { r.set(list); title(); })); };
        row.item = item;
        row.append(inside);
        row.addEventListener("toggle", show);
        show();
        return row;
      }),
      h("div", {}, button(`להוסיף ${f.one}`, { class: "slim", onclick: () => { r.set([...list, f.make?.(list) ?? { _: "" }]); draw(true); } }, "plus")));
      if (focus) box.querySelector(":scope > details:last-of-type")?.querySelector("input, textarea, select")?.focus();
    };
    draw();
    return box;
  },
  pairs(f, r) {
    const box = h("div", { class: "stack tight" }), rows = Object.entries(r.get() ?? {});
    const save = () => r.set(Object.fromEntries(rows.filter(([a, b]) => a.trim() && b.trim())));
    const draw = () => fill(box, rows.map((p, i) => h("div", { class: "row" }, h("input", { value: p[0], placeholder: f.from, "aria-label": f.from, oninput: (e) => { p[0] = e.target.value; save(); } }), h("input", { value: p[1], placeholder: f.to, "aria-label": f.to, oninput: (e) => { p[1] = e.target.value; save(); } }),
      iconButton("להסיר", "x", { class: "slim", onclick: () => { rows.splice(i, 1); save(); draw(); } }))), h("div", {}, button("להוסיף", { class: "slim", onclick: () => { rows.push(["", ""]); draw(); } }, "plus")));
    draw();
    return box;
  },
};

/** שדה אחד, עם גישה לערך שלו (get ו-set). */
export const one = (f, r) => wrap(f, f.control ? f.control(r) : CONTROLS[f.type ?? "text"](f, r));
export const fields = (list, data, changed) => list.filter(Boolean).map((f) => one(f, ref(data, f.key, changed)));

/** מנקה לפני שמירה: רווחים מיותרים, שורות ריקות ושדות עזר של הטופס. */
export function clean(x) {
  if (typeof x === "string") return x.trim();
  if (Array.isArray(x)) return x.map(clean).filter((v) => !blank(v));
  if (x && typeof x === "object") return Object.fromEntries(Object.entries(x).filter(([k]) => k !== "_").map(([k, v]) => [k, clean(v)]).filter(([, v]) => !blank(v)));
  return x;
}
