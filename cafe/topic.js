// מדידה לדפי הנושא: אותו Google Analytics 4 של cafe.js, בלי עוגיות ובלי פיקסל של מטא (אין כאן חלון הסכמה).
if (!/^(localhost|127\.0\.0\.1)$/.test(location.hostname)){ // הבדיקות לא שולחות ביקורים
  window.dataLayer = window.dataLayer || [];
  window.gtag = function(){ window.dataLayer.push(arguments); };
  gtag("js", new Date());
  gtag("config", "G-01HQG89GLD", { client_storage: "none", allow_google_signals: false, allow_ad_personalization_signals: false });
  // כמו ב-cafe.js: gtag.js נטען בנגיעה הראשונה, ולכל המאוחר אחרי 10 שניות.
  let on = false;
  const load = () => { if (on) return; on = true; const s = document.createElement("script"); s.async = true; s.src = "https://www.googletagmanager.com/gtag/js?id=G-01HQG89GLD"; document.head.append(s); };
  ["pointerdown", "keydown", "scroll", "touchstart"].forEach(t => addEventListener(t, load, { once: true, passive: true }));
  setTimeout(load, 10000);
  const GOALS = { "waze.com": "click_waze", "google.com/maps": "click_maps", "wa.me": "click_whatsapp", "tel:": "click_phone", "instagram.com": "click_instagram", "g.page": "click_review" };
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[href]");
    const k = a && Object.keys(GOALS).find(k => a.href.includes(k));
    if (k) gtag("event", GOALS[k], { transport_type: "beacon" });
  });
}
