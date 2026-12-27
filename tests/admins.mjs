/* הרשאות ושרשרת הפריסה. בדיקות סטטיות, בלי דפדפן ובלי Firestore אמיתי:
   הן לא מוכיחות שהכללים עובדים בענן, אבל תופסות כל פתיחה בעריכה. */
import { readFileSync, readdirSync } from "fs";
const ROOT = new URL("..", import.meta.url).pathname;
const read = (f) => readFileSync(ROOT + f, "utf8");

let pass = 0, fail = 0;
const ok = (n, c, x = "") => c ? (pass++, console.log("  ✓ " + n + (x ? "  " + x : "")))
                               : (fail++, console.log("  ✗ " + n + "  " + x));

const worker = read("worker/src/index.js");
const emailsIn = (src) => [...src.matchAll(/['"]([^'"]+@[^'"]+)['"]/g)].map(m => m[1].toLowerCase()).sort();

console.log("\n26. הרשאות: נתונים, מייסדים ופריסה");

/* ---- הנתונים: רק public/hours פתוח, ורק לקריאה ---- */
const rules = read("firestore.rules").replace(/\/\/.*$/gm, "").replace(/\/\*[\s\S]*?\*\//g, "");
const allows = [...rules.matchAll(/allow ([^:;]+)(?::\s*if ([^;]+))?;/g)].map(m => `${m[1].trim()}:${(m[2] || "true").trim()}`);
ok("firestore.rules: הרשאה פתוחה אחת בלבד, קריאה", allows.filter(a => !a.endsWith(":false")).join() === "read:true", allows.join(" | "));
ok("firestore.rules: הקריאה הפתוחה היא של public/hours", /match \/public\/hours \{\s*allow read: if true;\s*allow write: if false;\s*\}/.test(rules));
ok("firestore.rules: כל השאר סגור", /match \/\{document=\*\*\} \{\s*allow read, write: if false;\s*\}/.test(rules));

/* ---- המייסדים: אותה רשימה בכל מקום ---- */
const founders = emailsIn((/FOUNDER_EMAILS = \[[^\]]*\]/.exec(read("config.js")) || [""])[0]);
const inWorker = emailsIn((/DEFAULT_OWNERS = \[[^\]]*\]/.exec(worker) || [""])[0]);
const inStorage = emailsIn((/function isOwner\(\)[\s\S]*?\}/.exec(read("storage.rules")) || [""])[0]);
ok("config.js · FOUNDER_EMAILS קיים", founders.length > 0);
ok("worker · DEFAULT_OWNERS זהה", String(inWorker) === String(founders), `${inWorker} מול ${founders}`);
ok("storage.rules · isOwner זהה", String(inStorage) === String(founders), `${inStorage} מול ${founders}`);
ok("לשרת אין נתיבים שדורשים התחברות", !/requireUser|isAdminUid/.test(worker));

/* ---- הפריסה: קוד חיצוני נעול לגרסה מדויקת, והרשאות מוגדרות ---- */
const dir = ".github/workflows/";
for (const f of readdirSync(ROOT + dir)){
  const y = read(dir + f);
  const loose = [...y.matchAll(/uses:\s*(\S+)/g)].map(m => m[1]).filter(u => !/@[0-9a-f]{40}$/.test(u));
  ok(`${f}: כל action נעול ל-commit`, !loose.length, loose.join(", "));
  ok(`${f}: permissions מוגדר`, /^permissions:/m.test(y));
}
ok("deploy.yml: הבדיקות (קוד npm חיצוני) לא רצות ליד הסוד",
  !/FIREBASE_SERVICE_ACCOUNT/.test(read(dir + "deploy.yml").split(/^  deploy:/m)[0]) && /needs: test/.test(read(dir + "deploy.yml")));

/* ---- חובות החוק בכל עמוד: הצהרת נגישות (תקנה 35ה), פרטיות (סעיף 11), זהות העוסק ---- */
for (const d of readdirSync(ROOT + "cafe", { recursive: true }).filter(f => /(^|\/)index\.html$/.test(f))){
  const h = read("cafe/" + d);
  ok(`cafe/${d}: קישור למידע המשפטי`, d === "en/index.html" ? h.includes("../#legal") : ["accessibility", "privacy", "terms", "business"].every(x => new RegExp(`href="(\\.\\./)?#${x}"`).test(h)));
  ok(`cafe/${d}: מדיניות תוכן שחוסמת סקריפט זר`, /http-equiv="Content-Security-Policy" content="[^"]*script-src (?![^;]*unsafe)[^;]*;[^"]*object-src .none./.test(h));
  ok(`cafe/${d}: נטענת מדידה (Google Analytics)`, /<script type="module" src="(boot|\.\.\/topic)\.js">/.test(h));
}

console.log(`\n${pass} עברו · ${fail} נכשלו`);
process.exit(fail ? 1 : 0);
