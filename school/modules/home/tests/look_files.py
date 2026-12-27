"""Practice files for the private page "His look": colours and shapes, no person. It is also the example of look.json, with every field.

    python -m school.modules.home.tests.look_files <folder> <ffmpeg>     real little films, to look at the page (scripts/school/look.mjs)

Without ffmpeg the films are a few bytes, enough for the tests of the service.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

words = lambda en, he, ar: {"en": en, "he": he, "ar": ar}

LOOK = {
    "made": "2026-12-27",
    "film": {"file": "film.mp4", "poster": "film.png", "seconds": 8, "verdict": "sent_back",
             "about": words("Practice: two of them saw the edge of the hand.", "תרגול: שניים מהם ראו את קצה היד.", "تدريب: لاحظ اثنان منهم حافة اليد."),
             "lines": [{"at": 0.5, "who": "teacher", "say": words("Good morning, class.", "בוקר טוב, כיתה.", "صباح الخير يا صف.")},
                       {"at": 4, "who": "teacher", "say": words("Today we solve 3x + 5 = 20.", "היום נפתור 3x + 5 = 20.", "اليوم نحلّ 3x + 5 = 20.")}]},
    "recording": {"file": "talk.wav", "seconds": 12, "verdict": "not_judged",
                  "text": words("A practice talk with two questions and one interruption.", "שיחת תרגול עם שתי שאלות והפרעה אחת.", "محادثة تدريب فيها سؤالان ومقاطعة واحدة."),
                  "about": words("Practice: only tones, no voice.", "תרגול: רק צלילים, בלי קול.", "تدريب: نغمات فقط، دون صوت."),
                  "lines": [{"at": 0, "who": "teacher", "say": "Hello! What is your name?"}, {"at": 3, "who": "student", "say": "Hello, what does 3x mean?"},
                            {"at": 6, "who": "teacher", "say": "Three x means three times x."}, {"at": 9, "who": "student", "say": "Thank you!"}]},
    "clips": [
        {"movement": "wait", "name": words("Waiting for the class", "מחכה לכיתה", "ينتظر الصف"),
         "old": {"file": "wait-old.mp4", "cut": True, "seconds": 3, "verdict": "sent_back", "about": words("Practice: he stood too still.", "תרגול: הוא עמד בלי לזוז כמעט.", "تدريب: وقف ساكنًا أكثر من اللازم.")},
         "new": {"file": "wait-new.mp4", "cut": True, "seconds": 4, "verdict": "passed", "about": words("Practice: he breathes, and his weight moves.", "תרגול: הוא נושם ומעביר משקל.", "تدريب: يتنفّس وينقل وزنه.")}},
        {"movement": "talk", "name": words("Talking to the class", "מדבר אל הכיתה", "يتحدّث إلى الصف"),
         "old": {"file": "talk-old.mp4", "cut": True, "seconds": 3, "verdict": "sent_back", "about": "Practice: this sentence is there in English only."},
         "new": {"file": "talk-new.mp4", "poster": "film.png", "seconds": 3, "verdict": "not_judged", "about": words("Practice: a finished film, not cut out.", "תרגול: סרטון מוכן, לא גזור.", "تدريب: فيلم جاهز، غير مقصوص.")}},
    ],
    "notes": [words("Practice files: colours and shapes, no person.", "קובצי תרגול: צבעים וצורות, בלי אדם.", "ملفات تدريب: ألوان وأشكال، دون شخص.")],
}

# A head and shoulders of three boxes that move; above in colour, below as the outline.
BODY = "color=c={back}:s=640x640:r=25:d={s}[b];color=c={skin}:s=150x180:r=25:d={s}[h];color=c={shirt}:s=380x330:r=25:d={s}[k];[b][k]overlay=x='130+8*sin(2*PI*t/{s})':y=310[c];[c][h]overlay=x='245+14*sin(2*PI*t/{s})':y=110"


def make(folder: Path, ffmpeg: str = "") -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    films = [LOOK["film"], LOOK["recording"], *(pair[side] for pair in LOOK["clips"] for side in ("old", "new"))]
    for shown in films:
        if not ffmpeg:
            for name in (shown["file"], shown.get("poster")):
                if name:
                    (folder / name).write_bytes(name.encode() * 20)
            continue
        out, s = folder / shown["file"], shown["seconds"]
        if shown["file"].endswith(".wav"):
            asked = ["-f", "lavfi", "-i", f"sine=f=330:d={s}", "-af", "volume=0.15"]
        elif shown.get("cut"):
            body = [BODY.format(s=s, back=back, skin=skin, shirt=shirt) for back, skin, shirt in (("0x00b140", "0xf0c8a0", "0x7aa7e0"), ("black", "white", "white"))]
            asked = ["-filter_complex", f"{body[0]}[up];{body[1].replace('[b]', '[b2]').replace('[h]', '[h2]').replace('[k]', '[k2]').replace('[c]', '[c2]')}[down];[up][down]vstack"]
        else:
            asked = ["-f", "lavfi", "-i", f"gradients=s=1280x720:r=25:d={s}:c0=0x4c1d95:c1=0xc4b5fd:speed=0.03", "-f", "lavfi", "-i", f"sine=f=220:d={s}", "-af", "volume=0.15", "-shortest"]
        subprocess.run([ffmpeg, "-v", "error", "-y", *asked, *([] if out.suffix == ".wav" else ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]), str(out)], check=True)
        if shown.get("poster"):
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(out), "-frames:v", "1", str(folder / shown["poster"])], check=True)
    (folder / "look.json").write_text(json.dumps(LOOK, ensure_ascii=False, indent=1), "utf-8")
    return LOOK


if __name__ == "__main__":
    make(Path(sys.argv[1]), sys.argv[2])
