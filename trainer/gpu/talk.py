"""The page "Talk with Eitan" for our admin, step e of prompt 14: the price, what is left of the wall, one button. Only on this PC (127.0.0.1).

    python -m trainer gpu talk [port]

A click starts the live lesson on the card of Modal and the tunnel; the pages of the module open against the service on the card. It ends by itself after
20 minutes, at the wall, or when the page is closed (it is asked every 10 seconds whether it is still open). Afterwards: everything stopped and the proof.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from ..settings import REPO, no_window
from . import cloud, prompt14

TEXTS = {
    "en": {"title": "Talk with Eitan", "name": "Eitan", "ai": "AI teacher", "photo": "Eitan, an AI teacher. He is made by AI, not a real person",
           "price": "Price an hour for the graphics card (GPU) on Modal", "credit": "Paid from Modal's free monthly credit, not from your money.",
           "spent": "Used of the free credit this month", "left": "Left of this month's limit", "most": "This talk costs at most",
           "start": "Start", "stop": "End now", "open": "Open the lesson", "ends": "Ends by itself after 20 minutes, or when this page is closed.",
           "off": "Off", "starting": "Starting the graphics card. A cold start can take a few minutes.", "ready": "Eitan is ready", "live": "Live",
           "minutes": "Minutes left", "ending": "Ending: everything is stopped, then Modal's own list is read.",
           "ended": "Ended. Modal's own list shows that nothing runs any more.",
           "unproved": "Not proved that nothing runs. Do this now in a window on this PC, then look at this page again:",
           "page": "This page has lost its line to the program on this PC. Is the window with the talk program still open?",
           "no": "Not now", "why": "Why", "said": "The program said", "lang": "Language",
           "why_judges": "the judges have not said yet that step c was good.", "why_wall": "this month's limit is reached.",
           "why_numbers": "Modal's numbers cannot be read now.", "why_refused": "the start was refused.", "why_lost": "the line to the graphics card is lost.",
           "why_broken": "the start broke off.", "why_time": "the 20 minutes are over.",
           "why_walls": "the file with the dollar limits (walls.json) is missing or broken.", "why_order": "step c has not run yet.",
           "title_p": "Talk with Eitan: practice", "pill_p": "Practice", "ready_p": "The practice is ready: a drawn stand-in, not Eitan",
           "starting_p": "Starting the practice on Modal's processors (no graphics card). This can take a minute.",
           "banner": "Practice: no graphics card is rented. A drawn stand-in takes Eitan's place; it runs on Modal's processors and costs a few cents of the practice budget, "
                     "so no price is shown here."},
    "he": {"title": "לדבר עם איתן", "name": "איתן", "ai": "מורה AI", "photo": "איתן, מורה AI. הוא נוצר בבינה מלאכותית, לא אדם אמיתי",
           "price": "מחיר לשעה של כרטיס המסך (GPU) ב-Modal", "credit": "משולם מהקרדיט החודשי החינמי של Modal, לא מהכסף שלך.",
           "spent": "נוצל מהקרדיט החינמי החודש", "left": "נשאר מהגבול של החודש", "most": "השיחה הזאת עולה לכל היותר",
           "start": "להתחיל", "stop": "לסיים עכשיו", "open": "לפתוח את השיעור", "ends": "מסתיים מעצמו אחרי 20 דקות, או כשהדף הזה נסגר.",
           "off": "כבוי", "starting": "כרטיס המסך מתחיל. התחלה קרה יכולה לקחת כמה דקות.", "ready": "איתן מוכן", "live": "בשידור",
           "minutes": "דקות שנותרו", "ending": "מסיים: הכול נעצר, ואז נקראת הרשימה של Modal עצמה.",
           "ended": "הסתיים. הרשימה של Modal עצמה מראה ששום דבר כבר לא רץ.",
           "unproved": "לא הוכח ששום דבר לא רץ. עשה את זה עכשיו בחלון במחשב הזה, ואז הסתכל שוב בדף הזה:",
           "page": "הדף הזה איבד את הקשר לתוכנה במחשב הזה. האם החלון של תוכנת השיחה עדיין פתוח?",
           "no": "לא עכשיו", "why": "למה", "said": "התוכנה אמרה", "lang": "שפה",
           "why_judges": "השופטים עוד לא אמרו ששלב c היה טוב.", "why_wall": "הגענו לגבול של החודש.",
           "why_numbers": "אי אפשר לקרוא עכשיו את המספרים של Modal.", "why_refused": "ההתחלה נדחתה.", "why_lost": "הקשר לכרטיס המסך אבד.",
           "why_broken": "ההתחלה נקטעה.", "why_time": "20 הדקות נגמרו.",
           "why_walls": "הקובץ עם גבולות הדולרים (walls.json) חסר או פגום.", "why_order": "שלב c עוד לא רץ.",
           "title_p": "לדבר עם איתן: תרגול", "pill_p": "תרגול", "ready_p": "התרגול מוכן: דמות מצוירת, לא איתן",
           "starting_p": "התרגול מתחיל על המעבדים של Modal (בלי כרטיס מסך). זה יכול לקחת דקה.",
           "banner": "תרגול: לא נשכר כרטיס מסך. דמות מצוירת במקום איתן; זה רץ על המעבדים של Modal ועולה כמה סנטים מתקציב התרגול, ולכן לא מוצג כאן מחיר."},
    "ar": {"title": "تحدّث مع إيتان", "name": "إيتان", "ai": "معلّم بالذكاء الاصطناعي", "photo": "إيتان، معلّم بالذكاء الاصطناعي. صُنع بالذكاء الاصطناعي، وليس شخصًا حقيقيًا",
           "price": "سعر الساعة لبطاقة الرسوميات (GPU) على Modal", "credit": "يُدفع من الرصيد الشهري المجاني لدى Modal، وليس من مالك.",
           "spent": "المستخدم من الرصيد المجاني هذا الشهر", "left": "المتبقي من حدّ هذا الشهر", "most": "تكلّف هذه المحادثة على الأكثر",
           "start": "ابدأ", "stop": "أنهِ الآن", "open": "افتح الدرس", "ends": "ينتهي تلقائيًا بعد 20 دقيقة، أو عند إغلاق هذه الصفحة.",
           "off": "متوقف", "starting": "بطاقة الرسوميات تبدأ. قد يستغرق البدء البارد بضع دقائق.", "ready": "إيتان جاهز", "live": "مباشر",
           "minutes": "الدقائق المتبقية", "ending": "جارٍ الإنهاء: يتوقف كل شيء، ثم تُقرأ قائمة Modal نفسها.",
           "ended": "انتهى. قائمة Modal نفسها تُظهر أنه لم يعد شيء يعمل.",
           "unproved": "لم يثبت أنه لا شيء يعمل. نفّذ هذا الآن في نافذة على هذا الحاسوب، ثم انظر إلى هذه الصفحة مرة أخرى:",
           "page": "فقدت هذه الصفحة الاتصال بالبرنامج على هذا الحاسوب. هل ما زالت نافذة برنامج المحادثة مفتوحة؟",
           "no": "ليس الآن", "why": "السبب", "said": "قال البرنامج", "lang": "اللغة",
           "why_judges": "لم يقل الحكّام بعد إن الخطوة c كانت جيدة.", "why_wall": "تم بلوغ حدّ هذا الشهر.",
           "why_numbers": "لا يمكن قراءة أرقام Modal الآن.", "why_refused": "رُفض البدء.", "why_lost": "انقطع الاتصال ببطاقة الرسوميات.",
           "why_broken": "توقف البدء قبل اكتماله.", "why_time": "انتهت الدقائق العشرون.",
           "why_walls": "ملف حدود الدولارات (walls.json) مفقود أو تالف.", "why_order": "لم تُنفَّذ الخطوة c بعد.",
           "title_p": "تحدّث مع إيتان: تدريب", "pill_p": "تدريب", "ready_p": "التدريب جاهز: شخصية مرسومة، وليس إيتان",
           "starting_p": "يبدأ التدريب على معالجات Modal (بلا بطاقة رسوميات). قد يستغرق ذلك دقيقة.",
           "banner": "تدريب: لا تُستأجر بطاقة رسوميات. شخصية مرسومة بدل إيتان؛ يعمل على معالجات Modal ويكلّف بضعة سنتات من ميزانية التدريب، لذلك لا يظهر هنا أي سعر."},
}


def texts() -> dict:
    """The same page for every avatar of this PC: its own name instead of the one of the first teacher."""
    try:
        name = prompt14.avatar()[0].name
    except Exception:  # noqa: BLE001 - no such avatar: the start says so
        name = cloud.who()
    if cloud.who() == prompt14.FIRST:
        return TEXTS
    said = {lang: {k: v.replace("Eitan", name).replace("איתן", name).replace("إيتان", name) for k, v in t.items()} for lang, t in TEXTS.items()}
    said["en"]["photo"] = f"{name}, an AI teacher, made by AI, not a real person"
    said["he"]["photo"] = f"{name}, מורה AI. נוצר בבינה מלאכותית, לא אדם אמיתי"
    return said


FIX = "python -m trainer gpu stop-all"  # stops every app and container of ours, then reads Modal's own list

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Talk with Eitan</title>
<style>@font-face{font-family:"Cal Sans UI";src:url("/font.woff2?t=__TOKEN__") format("woff2");font-display:swap}
:root{--v9:#4c1d95;--v7:#6d28d9;--v6:#7c3aed;--v1:#ede9fe;--v05:#f5f3ff;--ink:#111827;--ink2:#374151;--muted:#4b5563;--line:#e5e7eb;--ok:#15803d;--okbg:#f0fdf4;
--bad:#991b1b;--badbg:#fef2f2;--warn:#92400e;--warnbg:#fffbeb;--ring:0 0 0 3px #fff,0 0 0 6px var(--v6)}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;min-height:100vh;font:17px/1.55 "Cal Sans UI","Segoe UI",system-ui,sans-serif;color:var(--ink);
background:radial-gradient(60rem 30rem at 85% 0%,#ede9fe 0,#f8fafc00 70%),#f8fafc}
main{max-width:72rem;margin:0 auto;padding:clamp(1rem,4vw,3.5rem);display:grid;gap:clamp(1.5rem,4vw,3.5rem);grid-template-columns:minmax(0,1.15fr) minmax(16rem,.85fr);align-items:start}
@media (max-width:52rem){main{grid-template-columns:1fr}.photo{order:-1;max-width:15rem;justify-self:center;width:100%}}
nav{display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:1.25rem}
button,a.go{font:inherit;font-weight:600;border-radius:999px;cursor:pointer;display:inline-flex;align-items:center;gap:.5rem;text-decoration:none;min-height:44px}
nav button{background:#fff;border:1px solid var(--line);color:var(--ink2);padding:.3rem 1rem;font-size:.95rem}
nav button[aria-pressed=true]{background:var(--v1);border-color:var(--v1);color:var(--v9)}
h1{font-size:clamp(2rem,4.5vw,3.25rem);line-height:1.05;letter-spacing:-.02em;margin:0 0 .5rem}h1 span{color:var(--v7)}
.tag{display:inline-block;background:#fff;border:1px solid var(--line);border-radius:999px;padding:.15rem .8rem;font-size:.9rem;color:var(--ink2);margin-bottom:1rem}
dl{display:grid;grid-template-columns:1fr auto;gap:.55rem 1.5rem;margin:1.25rem 0;padding:1.1rem 1.25rem;background:#fff;border:1px solid var(--line);border-radius:20px;
box-shadow:0 1px 2px #1118270f,0 8px 24px #11182714}dt{color:var(--ink2)}dd{margin:0;font-weight:700;text-align:end;font-variant-numeric:tabular-nums}
.credit{color:var(--muted);margin:-.5rem 0 1rem;font-size:.95rem}
.row{display:flex;flex-wrap:wrap;gap:.75rem;margin:1.25rem 0 .75rem}
#startBtn{background:var(--v7);color:#fff;border:0;padding:.75rem 1.6rem;box-shadow:0 8px 20px #6d28d933}#startBtn:hover:not(:disabled){background:var(--v9)}
#endBtn{background:#fff;color:var(--bad);border:2px solid #fca5a5;padding:.65rem 1.4rem}#endBtn:hover:not(:disabled){background:var(--badbg)}
a.go{background:#fff;color:var(--v7);border:2px solid #c4b5fd;padding:.65rem 1.4rem}a.go:hover{background:var(--v05)}
button:disabled{opacity:.4;cursor:default;box-shadow:none}:focus-visible{outline:0;box-shadow:var(--ring)}
.state{margin:1rem 0 .5rem;padding:.85rem 1.1rem;border-radius:16px;background:#fff;border:1px solid var(--line);font-weight:600}
.state[data-s=ready]{background:var(--okbg);border-color:#bbf7d0;color:var(--ok)}.state[data-s=ended]{background:var(--okbg);border-color:#bbf7d0;color:var(--ok)}
.state[data-s=starting],.state[data-s=ending]{background:var(--warnbg);border-color:#fde68a;color:var(--warn)}
.state[data-s=unproved],.state[data-s=lost]{background:var(--badbg);border-color:#fecaca;color:var(--bad)}
.why{margin:.25rem 0 0;color:var(--ink2)}.why bdi,code{font-family:ui-monospace,Consolas,monospace;font-size:.88rem;background:#f3f4f6;border-radius:6px;padding:.05rem .35rem}
code{display:inline-block;margin-top:.4rem;color:var(--ink)}.note{color:var(--muted);font-size:.95rem}
.photo{position:relative;border-radius:28px;overflow:hidden;background:#1f1633;aspect-ratio:3/4;box-shadow:0 24px 60px #4c1d9533}
.photo img{width:100%;height:100%;object-fit:cover;display:block}
.photo figcaption{position:absolute;inset:auto 0 0 0;padding:4.5rem 1.4rem 1.3rem;background:linear-gradient(#0000,#000b);color:#fff}
.photo b{display:block;font-size:1.6rem;line-height:1.1}.photo small{opacity:.9}
.pill{position:absolute;top:1rem;inset-inline-start:1rem;background:#111827cc;color:#fff;border-radius:999px;padding:.15rem .7rem;font-size:.85rem;font-weight:600}
.banner{grid-column:1/-1;margin:0;padding:.9rem 1.2rem;border-radius:16px;background:var(--warnbg);border:2px solid #f59e0b;color:var(--warn);font-weight:700}
.practice .pill{background:#92400e}.practice .pill::before{background:#fbbf24}
.pill::before{content:"";display:inline-block;width:.5rem;height:.5rem;border-radius:50%;background:#ef4444;margin-inline-end:.4rem;vertical-align:middle}
</style></head><body><main><p class="banner" id="banner" role="note" hidden></p><section>
<nav aria-label="Language" id="langs"><button data-l="en" lang="en">English</button><button data-l="he" lang="he" dir="rtl">עברית</button><button data-l="ar" lang="ar" dir="rtl">العربية</button></nav>
<span class="tag" data-t="ai"></span><h1 id="title" data-t="title"></h1>
<dl id="money"><dt data-t="price" class="cost"></dt><dd id="price" class="cost"></dd><dt data-t="spent" class="cost"></dt><dd id="spent" class="cost"></dd>
<dt data-t="left" class="cost"></dt><dd id="left" class="cost"></dd><dt data-t="most" class="cost"></dt><dd id="most" class="cost"></dd>
<dt data-t="minutes" id="minsT" hidden></dt><dd id="mins" hidden></dd></dl>
<p class="credit cost" data-t="credit"></p>
<div class="state" id="state" role="status" aria-live="polite"><span id="say"></span><p class="why" id="why" hidden></p><code id="fix" dir="ltr" hidden></code></div>
<div class="row"><button id="startBtn" type="button" data-t="start"></button><button id="endBtn" type="button" data-t="stop"></button>
<a id="goLink" class="go" data-t="open" target="_blank" rel="noopener" hidden></a></div><p class="note" data-t="ends"></p></section>
<figure class="photo" id="photo"><img id="eitanImg" alt=""><span class="pill" id="livePill" data-t="live" hidden></span>
<figcaption><b data-t="name"></b><small data-t="ai"></small></figcaption></figure></main><script>
const T=__TEXTS__,K="__TOKEN__",FIX="__FIX__",$=i=>document.getElementById(i);let l=localStorage.talkLang||"en",s={},lost=false,timer=0;
if(!T[l])l="en";$("eitanImg").src="/eitan?t="+K;$("eitanImg").onerror=()=>{$("eitanImg").hidden=true};
const money=v=>v==null?"\\u2026":"$"+Number(v).toFixed(2);
function put(){const t=T[l],st=s.state||"off",on=st==="starting"||st==="ready";document.documentElement.lang=l;document.documentElement.dir=l==="en"?"ltr":"rtl";
 document.querySelectorAll("[data-t]").forEach(e=>e.textContent=t[e.dataset.t]);$("eitanImg").alt=t.photo;const p=!!s.practice;
 document.body.classList.toggle("practice",p);$("banner").hidden=!p;$("banner").textContent=t.banner;document.title=p?T.en.title_p:T.en.title;
 if(p){$("title").textContent=t.title_p;$("livePill").textContent=t.pill_p;}
 document.querySelectorAll(".cost").forEach(e=>e.hidden=p);$("money").hidden=p&&!(on&&!lost&&s.minutes_left!=null);$("langs").setAttribute("aria-label",t.lang);
 document.querySelectorAll("#langs button").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.l===l)));
 $("price").textContent=money(s.hourly);$("spent").textContent=money(s.spent);$("left").textContent=money(s.left);$("most").textContent=money(s.most);
 const mins=on&&!lost&&s.minutes_left!=null;$("minsT").hidden=$("mins").hidden=!mins;if(mins)$("mins").textContent=Math.ceil(s.minutes_left);
 $("state").dataset.s=lost?"lost":st;$("say").textContent=lost?t.page:(st==="off"&&!s.allowed&&s.why?t.no:(p&&t[st+"_p"])||t[st]||st);
 const why=!lost&&s.why;$("why").hidden=!why;$("why").textContent="";
 if(why){$("why").append(t.why+": "+(t["why_"+s.why]||""));if(s.detail){const b=document.createElement("bdi");b.dir="ltr";b.lang="en";b.textContent=s.detail;
  $("why").append(document.createElement("br"),t.said+": ",b);}}
 $("fix").hidden=lost||st!=="unproved";$("fix").textContent=FIX;
 $("startBtn").disabled=lost||on||st==="ending"||st==="unproved"||!s.allowed;$("endBtn").disabled=lost||!on;$("livePill").hidden=lost||st!=="ready";
 const go=$("goLink"),open=!lost&&st==="ready"&&!!s.page;go.hidden=!open;if(open)go.href=s.page;else go.removeAttribute("href");}
async function ask(m="GET",p="/state"){try{const r=await fetch(p+"?t="+K,{method:m,cache:"no-store"});if(!r.ok)throw new Error(String(r.status));s=await r.json();lost=false}
 catch(e){lost=true}put();clearTimeout(timer);const st=s.state;timer=setTimeout(()=>ask("POST","/here"),lost||st==="starting"||st==="ending"?2000:10000);}
document.querySelectorAll("#langs button").forEach(b=>b.onclick=()=>{l=localStorage.talkLang=b.dataset.l;put();});
$("startBtn").onclick=()=>ask("POST","/start");$("endBtn").onclick=()=>ask("POST","/stop");addEventListener("pagehide",()=>navigator.sendBeacon("/stop?t="+K));
put();ask();</script></body></html>"""


class Talk:
    """One live lesson at a time. The page says "ended" only with Modal's own proof; otherwise the truth and what to do."""

    def __init__(self, practice: bool = False) -> None:
        self.state, self.page, self.why, self.detail, self.asked = "off", "", "", "", ""
        self.seen, self.began, self.lock = time.monotonic(), 0.0, threading.Lock()
        self.practice, self.proof = practice, {}
        self.vite: subprocess.Popen | None = None

    def numbers(self) -> dict:
        try:
            book, r = cloud.ledger(), cloud.rates()
            parts = cloud.bill_parts()
            stored = cloud.stored_dollars(book, r, parts)
            so_far = cloud.spent(book, parts["all"], parts["volumes"])
            allowed = cloud.wall("e", so_far, book, stored)
            hourly = cloud.per_hour(r, gpu=True)
            why = "order" if cloud.in_order(book, "e") else "" if allowed > 0.1 else ("judges" if book.get("judged", {}).get("c") != "good" else "wall")
            allowed = 0.0 if why == "order" else allowed
            return {"hourly": hourly, "spent": so_far + stored, "left": max(0.0, cloud.MONTH - so_far - stored), "allowed": allowed > 0.1, "why": why,
                    "most": min(allowed, (cloud.LIVE_MINUTES * 60 + 240) / 3600 * hourly / cloud.SHARE) if allowed > 0.1 else 0.0}  # as prompt14.live books it
        except Exception as e:  # noqa: BLE001 - shown on the page, without any key
            return {"allowed": False, "why": "walls" if isinstance(e, cloud.NoWalls) else "numbers", "detail": f"{type(e).__name__}: {str(e)[:300]}"}

    def show(self) -> dict:
        n = self.numbers()
        on = self.state in ("starting", "ready")
        why, detail = (n.get("why", ""), n.get("detail", "")) if self.state == "off" and not self.practice else (self.why, self.detail)
        return {k: n.get(k) for k in ("hourly", "spent", "left", "most")} | {
            "allowed": bool(n.get("allowed")) or (self.practice and self.state not in ("starting", "ready", "ending")), "state": self.state,
            "page": self.page if self.state == "ready" else "", "why": why, "detail": detail, "proof": self.proof,
            "minutes_left": max(0.0, cloud.LIVE_MINUTES - (time.monotonic() - self.began) / 60) if on else None, "practice": self.practice} \
            | ({"hourly": None, "spent": None, "left": None, "most": None} if self.practice else {})  # practice: no price of a card that is not rented

    def start(self) -> None:
        with self.lock:
            if self.state in ("starting", "ready", "ending") or not (self.practice or self.numbers()["allowed"]):
                return
            now = time.monotonic()
            self.state, self.seen, self.began, self.why, self.detail, self.asked, self.proof = "starting", now, now, "", "", "", {}
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        def looked(line: str) -> None:
            if line.startswith("Open: the service on the card answers at ") and self.state == "starting":
                port = int(line.split("127.0.0.1:")[1].split(",")[0])
                self.page = self._pages(port)
                self.state = "ready"

        entry: dict = {}
        try:
            entry = self._live(looked) or {}
            if not self.asked:  # it ended without the button, the closed page or the 20 minutes: the card or the line to it went away
                self.why, self.detail = ("lost" if self.state == "ready" else "broken"), str(entry.get("problem") or entry.get("state") or "")[:300]
        except cloud.Refused as e:
            self.why, self.detail = "refused", str(e)[:300]
        except Exception as e:  # noqa: BLE001 - said on the page
            self.why, self.detail = ("lost" if self.state == "ready" else "broken"), f"{type(e).__name__}: {str(e)[:300]}"
        finally:
            self._end_pages()
            self.state = "ending"
            if self.asked == "time" and not self.why:
                self.why = "time"
            self.proof = entry.get("proof") or {}
            if cloud.ours_run(self.proof):  # the step did not prove it (refused, broken off): stop and read Modal's own list here
                try:
                    self.proof = {"stopped": cloud.stop_all()} | cloud.proof()
                except Exception as e:  # noqa: BLE001
                    self.proof = {"nothing_runs": False, "problem": f"{type(e).__name__}: {str(e)[:300]}"}
            self.state = "unproved" if cloud.ours_run(self.proof) else "ended"

    def _live(self, looked) -> dict:
        return prompt14.live("e", None, looked, minutes=cloud.LIVE_MINUTES, wait=self._wait, practice=self.practice)

    def _wait(self) -> None:
        """While the page is open and the 20 minutes are not over."""
        end = self.began + cloud.LIVE_MINUTES * 60
        while self.state in ("starting", "ready"):
            if time.monotonic() >= end:
                self.asked = self.asked or "time"
                break
            if time.monotonic() - self.seen >= 30:
                self.asked = self.asked or "closed"
                break
            time.sleep(1)

    def stop(self) -> None:
        if self.state in ("starting", "ready"):
            self.asked = self.asked or "stop"
            self.state = "ending"
        if (program := cloud.RUNNING.get("live")) and program.stdin:
            program.stdin.close()

    def photo(self) -> bytes:
        """His real picture from the avatar, only for this page on this PC."""
        a, folder = prompt14.avatar()
        file = folder / (a.face or "photos/head_front.png")
        return file.read_bytes() if file.is_file() else b""

    def _pages(self, service: int) -> str:
        """The pages of the module on this PC, against the service on the card."""
        node, front = shutil.which("node"), REPO / "frontend"
        if not node:
            return ""
        port = prompt14.free_port()
        env = os.environ | {"VITE_TRAINER": "1", "TRAINER_PORT": str(service), "TRAINER_PAGE": str(port)}
        self.vite = subprocess.Popen([node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(port), "--strictPort", "--logLevel", "silent"],
                                     cwd=front, env=env, stdin=subprocess.PIPE, creationflags=no_window())
        return f"http://127.0.0.1:{port}/#teacher/{cloud.who()}"

    def _end_pages(self) -> None:
        if self.vite and self.vite.poll() is None:
            self.vite.kill()  # by its own PID: we started it
        self.vite, self.page = None, ""


def allowed(headers, path: str, port: int, token: str) -> bool:
    """Only this page may start the card: the address that was asked for is this PC with this port (no other name: DNS rebinding), a page that sends
    its origin is this one, and the request carries the token that only this page got."""
    import hmac
    from urllib.parse import parse_qs, urlsplit

    here = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if headers.get("Host", "") not in here:
        return False
    origin = headers.get("Origin")
    if origin is not None and origin not in {f"http://{h}" for h in here}:
        return False
    given = parse_qs(urlsplit(path).query).get("t", [""])[0]
    return hmac.compare_digest(given.encode(), token.encode())


def serve(port: int = 8797, practice: bool = False) -> None:
    import secrets
    from urllib.parse import urlsplit

    talk = Talk(practice)
    token = secrets.token_urlsafe(24)  # new at every start of this page, never written anywhere

    class Answer(BaseHTTPRequestHandler):
        def _send(self, body: bytes, kind: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self'; font-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _refuse(self) -> None:
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return self._refuse()
            if urlsplit(self.path).path == "/state":
                if not allowed(self.headers, self.path, port, token):
                    return self._refuse()
                return self._send(json.dumps(talk.show()).encode(), "application/json")
            if urlsplit(self.path).path in ("/eitan", "/font.woff2"):
                if not allowed(self.headers, self.path, port, token):
                    return self._refuse()
                if urlsplit(self.path).path == "/font.woff2":
                    font = REPO / "frontend/public/assets/fonts/cal-sans-ui-v1.woff2"
                    return self._send(font.read_bytes(), "font/woff2") if font.is_file() else self._refuse()
                try:
                    picture = talk.photo()
                except Exception:  # noqa: BLE001 - no picture: the page shows the card without it
                    picture = b""
                return self._send(picture, "image/png") if picture else self._refuse()
            self._send(PAGE.replace("__TEXTS__", json.dumps(texts(), ensure_ascii=False).replace("</", "<\\/")).replace("__TOKEN__", token).replace("__FIX__", FIX).encode(),
                       "text/html; charset=utf-8")

        def do_POST(self) -> None:
            if not allowed(self.headers, self.path, port, token):
                return self._refuse()
            where = urlsplit(self.path).path
            if where == "/start":
                talk.start()
            elif where == "/stop":
                talk.stop()
            elif where == "/here":
                talk.seen = time.monotonic()
            self._send(json.dumps(talk.show()).encode(), "application/json")

        def log_message(self, *args) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Answer)
    print(f"{texts()['en']['title']}: http://127.0.0.1:{port}  (Ctrl+C ends it, and with it everything on the card)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        talk.stop()
        server.server_close()
