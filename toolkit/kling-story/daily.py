"""One day's hours stories, all in the moving format (owner, 31.10 and 5.11.2026: no static hours story, ever).

usage (hours exactly as published through בוט קורטדו, never guessed):
  python3 daily.py --date 2026-11-07 --hours 09:00–13:00 15:00–19:00 --out ../../2026-11-07
  python3 daily.py --date 2026-11-10 --reopens 2026-11-11 16:30–18:30 --out ../../2026-11-10   # a closed day

Open day:   open-tomorrow (evening before: a minute after today's last range closes, from --today; 18:30 without it) · open-today (09:00) · open-now-HHMM (when a range that starts
            after 09:00 opens — the 09:00 story already covers an earlier one).
Closed day: closed-tomorrow (evening before, same time as open-tomorrow) · closed-today (09:00), both saying when we reopen.
Writes <name>.mp4 and <name>.jpg (its last frame) into --out and prints one JSON line per story: file, at
(Israel time, for the outbox row) and what is written on it. Look at every jpg before queueing.
"""
import argparse, datetime, json, os, pathlib, re, subprocess, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
DAYS = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]  # date.weekday()
PLACE = "קפה קורטדו · קיבוץ שניר"
# a range that starts before 15:00 is a morning; end_top keeps "כולם מוזמנים" clear of the item.
# No QR codes on any story (owner, 7.11.2026: "לא יוצא יותר ברקודים").
SCENES = {
    # owner, 6.11.2026: tea instead of the iced coffee, with a sahlab and a hot coffee beside it
    "morning": {"menu": "כריכים, מאפים וקפה על הדשא", "env": {"BASE": str(HERE / "base-hot.mp4"), "LOGO": "none"},
                "layout": {"end_top": 1086}},
    "evening": {"menu": "פיצה וקפה חם על הדשא", "env": {"BASE": str(HERE / "base-pizza.mp4"), "LOGO": "none"},
                "layout": {"end_top": 1180}},
    # owner, 1.1.2027: jachnun with grated tomato and egg instead of the drinks (the living morning clip, still plate)
    "jachnun": {"menu": "ג'חנון עם רסק עגבניות וביצה", "env": {"BASE": str(HERE / "base-jachnun.mp4"), "LOGO": "none"},
                "layout": {"end_top": 1086}},
    # owner, 7.11.2026: the format for rain days. The morning frame with nobody there, the cart shut, a grey winter
    # sky (scene-rain.jpg), falling drops on top (rain.html) and rainy piano (rain.wav)
    "rain": {"menu": "", "env": {"BASE": str(HERE / "base-rain.mp4"), "LOGO": "none", "SOUND": str(HERE / "rain.wav")},
             "layout": {}},
    # owner, 7.11.2026: a closed day must look closed: the cart shut, nobody on the lawn, a wintry sky, the tea,
    # sahlab and hot coffee in front. Same frame as rain, without the drops and with the calm music
    "closed": {"menu": "", "env": {"BASE": str(HERE / "base-rain.mp4"), "LOGO": "none"}, "layout": {}},
}
# days without the winter rain line, even by default (owner, 7.11.2026: the fair, Saturday 14.11)
NO_NOTE = {"2026-11-14"}
# guests on a given open day, in the owner's words: replaces the menu and the small line on open-tomorrow/open-today.
# Keep the winter rain line inside "note" (owner, 7.11.2026: standing on every open day).
# owner, 15.11.2026: Friday 20.11 ללוש (@lalush_dough) from 09:00 with sourdough breads and cakes, and החומוס של אריקה 12:00–15:00
# owner, 15.11.2026: "שטיפה תדגיש" — both guests in the terracotta pill
PILL = "background:#C9774A;color:#fff;font-weight:800;border-radius:22px;padding:2px 18px;text-shadow:none"
# owner, 19.11.2026: "ללוש מגיעים ב-9 ועד גמר המלאי, והחומוס מגיע מ-1 עד 3"
SPECIAL = {"2026-11-20": {"menu": f"<span style='{PILL};font-size:42px'>ללוש: לחמי מחמצת מ-09:00 עד גמר המלאי</span>",
                          "note": f"<span style='{PILL};font-size:40px'>החומוס של אריקה 13:00–15:00</span>"
                                  "<br>אם יירד גשם ניאלץ לסגור · עדכונים ברשתות"},
           "2027-01-02": {"menu": SCENES["jachnun"]["menu"], "scene": "jachnun"}}
SORRY = "סליחה מכל הלב"
RANGE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d–([01]\d|2[0-3]):[0-5]\d$")


def hours(x):
    x = x.replace("-", "–")
    if not RANGE.match(x) or x[:5] >= x[6:]:
        raise argparse.ArgumentTypeError(f"not HH:MM–HH:MM: {x}")
    return x


def evening(today=()):
    # owner, 11.12.2026: tomorrow's story goes up a minute after today closes ("עד 8" → 20:01); today closed/unknown = 18:30
    if not today:
        return "18:30"
    t = datetime.datetime.strptime(max(r[6:] for r in today), "%H:%M") + datetime.timedelta(minutes=1)
    return t.strftime("%H:%M")


def plan(date, times=(), reopens=None, note=None, rain=False, today=()):
    eve, am = f"{date - datetime.timedelta(1)}T{evening(today)}", f"{date}T09:00"
    day = {"day": DAYS[date.weekday()], "date": f"{date.day}.{date.month}", "place": PLACE}
    if rain:  # closed because of rain (owner, 7.11.2026); reopens is optional: unknown = "נתראה כשיתבהר"
        back = reopens and f"נתראה {'מחר' if reopens[0] == date + datetime.timedelta(1) else 'ב' + DAYS[reopens[0].weekday()]}, {', '.join(reopens[1])}"
        return [dict(day, name=n, at=at, head=h, times=[], menu=m, note=f"{SORRY} · {back or 'נתראה כשיתבהר'}", end=False, scene="rain")
                for n, at, h, m in [("rain-tomorrow", eve, "מחר סגורים", "מחר צפוי גשם חזק, אז נשארים בבית"),
                                    ("rain-today", am, "היום סגורים", "הגשם חזק מדי, אז היום נשארנו בבית")]]
    if not times:
        back, when = reopens
        on = "ב" + DAYS[back.weekday()]
        return [dict(day, name=n, at=at, head=h, times=[], menu=f"נתראה {w}, {', '.join(when)}", end=False, scene="closed")
                for n, at, h, w in [("closed-tomorrow", eve, "מחר סגורים", on),
                                    ("closed-today", am, "היום סגורים", "מחר" if back == date + datetime.timedelta(1) else on)]]
    if note:  # one small line under the menu, e.g. closing early in rain; only when the owner asked for it
        day["note"] = note
    scene = lambda r: "morning" if r[:5] < "15:00" else "evening"
    menu = SCENES[scene(times[0])]["menu"] if len({scene(r) for r in times}) == 1 else "בבוקר כריכים ומאפים · בערב פיצה"
    out = [{**dict(day, name=n, at=at, head=h, times=list(times), menu=menu, scene=scene(times[0])), **SPECIAL.get(str(date), {})}
           for n, at, h in [("open-tomorrow", eve, "פתוחים מחר"), ("open-today", am, "פתוחים היום")]]
    return out + [dict(day, name="open-now-" + r[:5].replace(":", ""), at=f"{date}T{r[:5]}", head="פתוחים עכשיו",
                       times=[r], menu=SCENES[scene(r)]["menu"], scene=scene(r)) for r in times if r[:5] > "09:00"]


def rain_frames(dst, n=194):
    """Transparent 1080x1920 PNGs of falling drops (rain.html), one per frame at 24fps."""
    from playwright.sync_api import sync_playwright
    dst.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto((HERE / "rain.html").as_uri()); pg.wait_for_timeout(200)
        for i in range(n):
            pg.evaluate(f"document.getAnimations().forEach(a=>{{a.pause();a.currentTime={i * 1000 / 24}}})")
            pg.screenshot(path=str(dst / f"{i:03d}.png"), omit_background=True)
        b.close()


def build(s, out):
    sc = SCENES[s["scene"]]
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        extra = {}
        if s["scene"] == "rain":
            rain_frames(t / "rain"); extra["RAIN"] = str(t / "rain")
        # a time range inside the menu line stays left-to-right (bare, it renders as 18:30–16:30)
        ltr = lambda x: re.sub(r"\d\d:\d\d–\d\d:\d\d", r"<span style='direction:ltr;unicode-bidi:isolate'>\g<0></span>", x)
        fix = {"menu": ltr(s["menu"]), **({"note": ltr(s["note"])} if s.get("note") else {})}  # the note too (20.11: 12:00–15:00)
        (t / "today.json").write_text(json.dumps({**s, **sc["layout"], **fix}, ensure_ascii=False), encoding="utf-8")
        subprocess.run([sys.executable, HERE / "overlay_today.py", t / "today.json", t / "layers",
                        HERE.parent / "assets/fonts"], check=True, capture_output=True)
        mp4 = out / f"{s['name']}.mp4"
        # calm.wav for every story (owner, 31.10.2026: "נעימה, זרימה", not the happy soundtrack.wav)
        subprocess.run(["bash", HERE / "make_today.sh", t / "layers", mp4], check=True, capture_output=True,
                       env={**os.environ, "SOUND": str(HERE / "calm.wav"), **sc["env"], **extra,
                            # no time rows (closed / rain): the second line sits right under the note
                            "LINE_B_DY": str(-45 if not s["times"] and s.get("note") else
                                             96 * max(0, len(s["times"]) - 1) + 56 * (1 + s["note"].count("<br>") if s.get("note") else 0))})
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "7.8", "-i", mp4, "-frames:v", "1", "-q:v", "2",
                    mp4.with_suffix(".jpg")], check=True)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--date", required=True, type=datetime.date.fromisoformat)
    a.add_argument("--hours", nargs="+", type=hours, default=[], help="the day's published ranges")
    a.add_argument("--today", nargs="+", type=hours, default=[],
                   help="today's published ranges (the day before --date): the evening story goes up a minute after the last closes")
    a.add_argument("--reopens", nargs="+", metavar=("DATE", "RANGE"), help="closed day: the next open date and its ranges")
    # owner, 7.11.2026: the rain line is standing on every open day for the winter; --note '' drops it (summer)
    a.add_argument("--note", default="אם יירד גשם ניאלץ לסגור · עדכונים ברשתות",
                   help="open day: a small line under the menu, in the owner's words; '' for none")
    a.add_argument("--rain", action="store_true", help="closed because of rain: the rain format (--reopens optional)")
    a.add_argument("--out", required=True, type=pathlib.Path)
    o = a.parse_args()
    if str(o.date) in NO_NOTE and "--note" not in sys.argv:
        o.note = ""
    if o.rain and o.hours:
        a.error("--rain is for a day we close; give --reopens (or nothing) instead of --hours")
    if (not o.rain and bool(o.hours) == bool(o.reopens)) or (o.reopens and len(o.reopens) < 2):
        a.error("give --hours for an open day, or --reopens DATE RANGE... for a closed one (add --rain for a rain day)")
    back = o.reopens and (datetime.date.fromisoformat(o.reopens[0]), [hours(r) for r in o.reopens[1:]])
    if back and back[0] <= o.date:
        a.error("--reopens must be after --date")
    o.out.mkdir(parents=True, exist_ok=True)
    for s in plan(o.date, o.hours, back, o.note, o.rain, o.today):
        build(s, o.out)
        print(json.dumps({"file": s["name"] + ".jpg", **{k: s[k] for k in ("at", "head", "day", "date", "times", "menu")}},
                         ensure_ascii=False), flush=True)


if __name__ == "__main__":
    # self-check: which stories a day gets, when they go up, and on which scene
    D = datetime.date
    sat = plan(D(2026, 11, 7), ["09:00–13:00", "15:00–19:00"])
    assert [(s["name"], s["at"], s["scene"]) for s in sat] == [
        ("open-tomorrow", "2026-11-06T18:30", "morning"), ("open-today", "2026-11-07T09:00", "morning"),
        ("open-now-1500", "2026-11-07T15:00", "evening")] and sat[2]["times"] == ["15:00–19:00"] and sat[0]["day"] == "שבת"
    thu = plan(D(2026, 11, 5), ["16:30–18:30"])
    assert [s["name"] for s in thu] == ["open-tomorrow", "open-today", "open-now-1630"] and thu[0]["menu"] == SCENES["evening"]["menu"]
    shut = plan(D(2026, 11, 3), reopens=(D(2026, 11, 4), ["16:30–18:30"]))
    assert [s["menu"] for s in shut] == ["נתראה ברביעי, 16:30–18:30", "נתראה מחר, 16:30–18:30"] and not shut[0]["times"]
    assert hours("09:00-13:00") == "09:00–13:00"
    assert plan(D(2026, 11, 6), ["09:00–15:00"], note="x")[1]["note"] == "x" and "note" not in sat[0]
    fri = plan(D(2026, 11, 20), ["09:00–15:00"], note="אם יירד גשם ניאלץ לסגור · עדכונים ברשתות")
    assert all("ללוש" in s["menu"] and "אריקה" in s["note"] and "גשם" in s["note"] for s in fri) and len(fri) == 2
    wet = plan(D(2026, 11, 7), rain=True)
    assert [(s["name"], s["at"], s["scene"]) for s in wet] == [("rain-tomorrow", "2026-11-06T18:30", "rain"),
                                                               ("rain-today", "2026-11-07T09:00", "rain")]
    assert wet[1]["note"] == "סליחה מכל הלב · נתראה כשיתבהר" and wet[1]["menu"] == "הגשם חזק מדי, אז היום נשארנו בבית"
    assert plan(D(2026, 11, 7), reopens=(D(2026, 11, 8), ["09:00–13:00"]), rain=True)[1]["note"].endswith("נתראה מחר, 09:00–13:00")
    assert evening(["09:00–13:00", "16:00–20:00"]) == "20:01" and evening() == "18:30" and evening(["09:00–13:00"]) == "13:01"
    assert plan(D(2026, 11, 7), ["09:00–13:00"], today=["16:30–18:30"])[0]["at"] == "2026-11-06T18:31"
    assert plan(D(2026, 11, 3), reopens=(D(2026, 11, 4), ["16:30–18:30"]), today=["15:00–20:00"])[0]["at"] == "2026-11-02T20:01"
    main()
