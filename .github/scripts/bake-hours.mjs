#!/usr/bin/env node
/* אופה את שעות השבוע הנוכחי מתוך public/hours אל cafe/index.html, ואת שעות השבת אל cafe/shabbat/index.html.

   הדפדפן ממלא את טבלת השעות ב-JavaScript (cafe/cafe.js), אבל מנועי חיפוש
   ועוזרי AI קוראים את ה-HTML בלי להריץ אותו, ומצאו טבלה ריקה. הם לקחו את
   השעות מאתרי אינדקס, וכל אחד מהם מפרסם לוח אחר.

   שעות קבועות ב-HTML כבר היו כאן פעם, והתיישנו. לכן מה שנאפה מתוארך:
     · data-week על ה-<tbody> — יום ראשון של השבוע שהשעות שייכות לו.
     · "השעות לשבוע 4.10 – 10.10." ליד הטבלה.
     · validFrom / validThrough על כל שורה ב-JSON-LD.
   שבוע שלא פורסם נאפה כטבלה ריקה, ו-cafe.js מוחק בדפדפן שעות של שבוע שעבר.

   מריץ: .github/workflows/hours.yml, פעם בשעה.   ידנית: node .github/scripts/bake-hours.mjs */
import { readFileSync, writeFileSync } from "fs";
import { pathToFileURL } from "url";

const ROOT = new URL("../..", import.meta.url).pathname;
const DAYS = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"];
const EN_DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

// אותו פענוח ואותו פורמט כמו ב-cafe/cafe.js, שלא נטען ב-Node כי הוא נוגע ב-document.
// tests/hours.mjs משווה את הטבלה האפויה לטבלה שהדף מצייר מאותו מסמך.
const toMin = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + (m || 0); };
const fmt = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
const parseDay = (line) => String(line || "").split(/[,·]/).map(x => x.trim()).filter(Boolean)
  .map(r => r.split(/[–-]/).map(x => x.trim()))
  .filter(p => p.length === 2 && p.every(x => /^\d{1,2}:\d{2}$/.test(x)))
  .map(([a, b]) => [toMin(a), toMin(b)]).filter(([a, b]) => b > a);

/** התאריך בישראל, YYYY-MM-DD. ה-runner של GitHub רץ ב-UTC. */
export const ilToday = (d = new Date()) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jerusalem" }).format(d);
export const plusDays = (ymd, n) => { const x = new Date(ymd + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
export const sundayOf = (ymd) => plusDays(ymd, -new Date(ymd + "T12:00:00Z").getUTCDay());
const dm = (ymd) => `${+ymd.slice(8)}.${+ymd.slice(5, 7)}`;

function swap(html, re, to){
  if (!re.test(html)) throw new Error("לא נמצא: " + re);
  return html.replace(re, to);
}

/** השבוע שהתאריך נופל בו, והטווחים של כל יום. days=null כשהשבוע לא פורסם. */
function weekOf(doc, today){
  const week = sundayOf(today);
  const vals = doc?.fields?.weeks?.mapValue?.fields?.[week]?.arrayValue?.values;
  return { week, through: plusDays(week, 6), days: Array.isArray(vals) && vals.length === 7 ? vals.map(v => parseDay(v.stringValue)) : null };
}
const ranges = (day) => day.map(([a, b]) => fmt(a) + "–" + fmt(b)).join(" · ");

/** html של דף הנחיתה + מסמך public/hours (כפי ש-REST של Firestore מחזיר) + התאריך בישראל
    ← אותו html עם שעות השבוע, או בלי שעות בכלל אם השבוע לא פורסם. */
export function bake(html, doc, today){
  const { week, through, days } = weekOf(doc, today);

  const rows = DAYS.map((name, i) => {
    const td = !days ? '<td dir="ltr"></td>'
      : days[i].length ? `<td dir="ltr">${ranges(days[i])}</td>`
      : '<td class="closed">סגור</td>';
    return `          <tr data-d="${i}"><th scope="row">${name}</th>${td}</tr>`;
  }).join("\n");
  html = swap(html, /<tbody id="hours"[^>]*>[\s\S]*?<\/tbody>/,
    `<tbody id="hours"${days ? ` data-week="${week}"` : ""}>\n${rows}\n        </tbody>`);

  html = swap(html, /(<p class="hours-note" id="hours-note">)(?:<b>[^<]*<\/b>)?/,
    `$1${days ? `<b>השעות לשבוע ${dm(week)} – ${dm(through)}. </b>` : ""}`);

  const LD = /(<script type="application\/ld\+json">\n)([\s\S]*?)(\n<\/script>)/;
  const ld = JSON.parse(LD.exec(html)?.[2] ?? "null");
  if (!ld || ld["@type"] !== "CafeOrCoffeeShop") throw new Error("ה-JSON-LD של העגלה לא נמצא");
  delete ld.openingHoursSpecification;
  if (days) ld.openingHoursSpecification = days.flatMap((day, i) => day.map(([a, b]) => ({
    "@type": "OpeningHoursSpecification", dayOfWeek: EN_DAYS[i], opens: fmt(a), closes: fmt(b), validFrom: week, validThrough: through })));
  return html.replace(LD, (_, open, __, close) => open + JSON.stringify(ld, null, 1) + close);
}

/** דף "בשבת": שעות השבת של השבוע הנוכחי, עם התאריך, בתחילת הפסקה #sat. בלי שבוע שפורסם אין שעות. */
export function bakeSat(html, doc, today){
  const { through, days } = weekOf(doc, today);
  const text = !days ? "" : `<b>שבת ${dm(through)}: ${days[6].length ? `<span dir="ltr">${ranges(days[6])}</span>` : "סגור"}. </b>`;
  return swap(html, /(<p id="sat">)(?:<b>.*?<\/b>)?/, `$1${text}`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href){
  const cfg = readFileSync(ROOT + "config.js", "utf8");
  const pick = (k) => new RegExp(k + ':\\s*"([^"]+)"').exec(cfg)[1];
  const url = `https://firestore.googleapis.com/v1/projects/${pick("projectId")}/databases/(default)/documents/public/hours?key=${pick("apiKey")}`;
  const r = await fetch(url);
  // רשת שנפלה: לא נוגעים בקובץ. מה שכבר נאפה מתוארך, והריצה הבאה תנסה שוב.
  if (!r.ok){ console.error("public/hours לא נקרא: HTTP " + r.status); process.exit(1); }
  const today = ilToday(), doc = await r.json(), sm = ROOT + "sitemap.xml";
  for (const [dir, fn] of [["cafe/", bake], ["cafe/shabbat/", bakeSat]]){
    const path = ROOT + dir + "index.html", before = readFileSync(path, "utf8"), after = fn(before, doc, today);
    if (after === before){ console.log(dir + ": אין שינוי בשעות."); continue; }
    writeFileSync(path, after);
    writeFileSync(sm, swap(readFileSync(sm, "utf8"), new RegExp(`(?<=/${dir}</loc><lastmod>)[^<]*`), today));
    console.log(dir + ": השעות נאפו לשבוע " + sundayOf(today) + ".");
  }
}
