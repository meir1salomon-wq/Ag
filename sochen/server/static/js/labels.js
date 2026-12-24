// השמות שרואים במסך לכל מה שהמערכת רושמת
import { h, icon } from "./ui.js";

const OUTCOMES = {
  booked: ["נקבע מועד", "good"], ordered: ["הזמנה", "good"], lead: ["התקבלו פרטים", "good"], solved: ["התקלה נפתרה", "good"], retained: ["לקוח שנשאר", "good"],
  callback: ["לחזור ללקוח", "warn"], ticket: ["עבר לטיפול", "warn"], info_sent: ["לשלוח פרטים", "warn"], cancelled: ["בקשת ביטול", "bad"],
  transferred: ["הועבר לנציג", ""], info: ["קיבל תשובות", ""], not_interested: ["אין עניין", ""], undecided: ["עוד מתלבט", ""], opt_out: ["לא להתקשר יותר", "bad"],
  visit_cancelled: ["ביטל מועד", "warn"], no_answer: ["אין מענה", ""], voicemail: ["תא קולי", ""], busy: ["תפוס", ""], wrong_number: ["טעות במספר", ""], bad_number: ["מספר לא תקין", "bad"],
  failed: ["החיוג נכשל", "bad"], interrupted: ["נקטעה", ""], minor: ["ענה ילד", ""],
};
export const outcomeName = (k) => OUTCOMES[k]?.[0] ?? "אחר";
const TONES = { good: ["circle-check", "ok"], warn: ["clock", "warn"], bad: ["circle-alert", "bad"], "": ["circle-minus", "soft"] };
export function outcome(k) {
  const [text, tone] = OUTCOMES[k] ?? ["בשיחה", ""];
  const [ico, cls] = TONES[tone];
  return h("span", { class: "tag" }, h("span", { class: cls, style: { display: "inline-flex" } }, icon(ico)), text);
}

export const objection = (k) => ({
  price: "המחיר", no_money: "אין כסף עכשיו", discount: "ביקש הנחה", think: "צריך לחשוב על זה", consult: "צריך להתייעץ", competitor: "יש הצעה אחרת", cheaper: "מצא בזול יותר",
  shopping_around: "משווה בין מקומות", time: "אין זמן לדבר", busy_life: "אין זמן לזה בחיים", distance: "המרחק", send_info: "תשלחו לי פרטים", trust: "חוסר אמון",
  bad_reviews: "ביקורות רעות", tried_before: "כבר ניסה וזה לא עבד", not_for_me: "חושש שזה לא מתאים לו", commitment: "חשש מהתחייבות", bad_experience: "חוויה רעה בעבר",
  human: "רוצה לדבר עם אדם", pressure: "הרגיש שלוחצים עליו", later: "לא עכשיו", no_need: "אין צורך", not_interested: "לא מעניין", gone: "כבר לא רלוונטי", settled: "כבר סגר עם מישהו אחר",
}[k] ?? k);

export const TICKETS = {
  order: ["לשלוח קישור לתשלום", "send"], send_info: ["לשלוח פרטים", "send"], support: ["תקלה", "settings-2"], retention: ["הטבת שימור", "users"],
  cancel: ["בקשת ביטול", "circle-alert"], complaint: ["תלונה", "circle-alert"], callback: ["לחזור ללקוח", "phone-outgoing"], question: ["להחזיר תשובה", "message-square"],
};

export const mode = (k) => ({ sales: "מכירה", support: "תמיכה", retention: "שימור לקוח", service: "שירות" }[k] ?? "");
export const channel = (c) => (c.channel === "chat" ? "צ׳אט" : c.direction === "outbound" ? "שיחה יוצאת" : "שיחה נכנסת") + (c.channel === "web" ? " מהדפדפן" : "");
export const channelIcon = (c) => (c.channel === "chat" ? "message-square" : c.direction === "outbound" ? "phone-outgoing" : "phone-incoming");

export const QUEUE = { waiting: "ממתין", calling: "בשיחה", done: "בוצע", failed: "לא הצליח", cancelled: "הוסר" };

/** מה הסוכן כבר עשה בשיחה, במילים. */
export const action = (a) => ({
  book: `נקבע: ${a.what ?? "מועד"}`, visit_moved: "המועד הוזז", visit_cancelled: "המועד בוטל", callback: `לחזור ללקוח ${a.when ?? ""}`,
  payment_link: "לשלוח קישור לתשלום", order_withdrawn: "ההזמנה בוטלה", send_info: "לשלוח פרטים", solved: "התקלה נפתרה", cancel_held: "הביטול נעצר, הלקוח חושב על זה",
  ticket: `נפתחה פנייה${a.topic ? `: ${a.topic}` : ""}`, cancel: "נרשמה בקשת ביטול", do_not_call: "המספר נחסם לשיחות יוצאות", transfer: "הועבר לנציג", emergency: "הופנה למוקד חירום",
}[a.kind] ?? a.kind);
