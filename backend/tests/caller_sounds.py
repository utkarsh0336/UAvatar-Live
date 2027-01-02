"""Makes the sounds of the made-up caller (and of a made-up voice of the avatar) for frontend/scripts/verify-interaction.mjs, on the processor of this computer:

    python -m tests.caller_sounds <folder outside the repository> [en] [es] [hi] [he]

-> <name>.wav, index.json (seconds, text) and words.json ([word, second of its end]; here shared out by letters, not measured).
The voices are those of Kokoro. Nobody here can say Hebrew: the Hebrew sentences are only carriers, the syllables said by a Spanish voice. The made-up ear of listen_server.py knows which sentence it is;
so they show what the page and the server do with a Hebrew line, and nothing of how Hebrew is heard. The Hebrew and Spanish sentences were written by the AI and read by nobody.
"""
import json
import sys
from pathlib import Path

import numpy as np

AVATAR = ["Yes, both of them are ready. The small ones are for children, and the large ones are for an operation. Which one do you need?",
          "I see. Then let us look at the two things one after the other, first the order and then the delivery, because one of them cannot wait."]
# name: what is meant, what the voice says (None: the same)
CALLER = {
    "en": {"actually": ("Actually, I have another question.", None), "wait": ("Wait.", None), "stop": ("Stop, please.", None), "but": ("But what about the delivery?", None), "no": ("No, that is not what I meant.", None),
           "how": ("How much is the large one?", None), "mmhmm": ("Mm-hmm.", None), "story": ("We got the order, but delivery is a problem.", None),
           "tale": ("We finally won the big order from the hospital. But the delivery is very late, and the customer is angry with us.", None)},
    "es": {"es-order": ("Recibimos el pedido, pero la entrega es un problema.", None), "es-wait": ("Espere, por favor.", None), "es-more": ("¿Qué podemos hacer ahora con la entrega?", None)},
    "hi": {"hi-order": ("Order toh mil gaya, lekin delivery mein problem hai.", "ऑर्डर तो मिल गया, लेकिन डिलीवरी में प्रॉब्लम है।"), "hi-wait": ("Ek minute rukiye.", "एक मिनट रुकिए।")},
    "he": {"he-order": ("קיבלנו את ההזמנה, אבל המשלוח הוא בעיה.", "Quibalnu et a-hasmaná, aval a-mishlóaj hu beaiá."), "he-more": ("מה אפשר לעשות עכשיו עם המשלוח?", "Ma efshar laasot ajshav im a-mishlóaj?")},
}
VOICES = {"en": ("bf_emma", "am_michael"), "es": ("ef_dora",), "hi": ("hf_alpha",), "he": ("ef_dora",)}


def make(folder: Path, languages: tuple[str, ...] = tuple(CALLER)) -> None:
    from uav_backend.config import load_settings
    from uav_backend.speech import KokoroTTS

    s = load_settings(Path("none"))
    k = KokoroTTS(s.kokoro_model, s.kokoro_voices)
    folder.mkdir(parents=True, exist_ok=True)
    index, words = ({} if not (f := folder / n).exists() else json.loads(f.read_text("utf-8")) for n in ("index.json", "words.json"))

    def write(name: str, text: str, said: str, voice: str, level: float) -> float:
        import wave
        a = np.asarray(k.synthesize_styled(said, voice=voice)[0], np.float32)
        loud = np.flatnonzero(np.abs(a) > 0.01)
        a = a[max(0, loud[0] - 24):loud[-1] + 1200]
        a = np.clip(a / np.sqrt(np.mean(a ** 2)) * level, -1, 1)
        with wave.open(str(folder / f"{name}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000), w.writeframes((a * 32767).astype("<i2").tobytes())
        index[name] = {"s": round(len(a) / 24000, 3), "text": text}
        return len(a) / 24000 - 0.05

    for i, text in enumerate(AVATAR if "en" in languages else ()):
        write(f"av{i}", text, text, "am_fenrir", 0.1)
    for language in languages:
        for name, (text, said) in CALLER[language].items():
            for voice in VOICES[language]:
                full = f"{name}-{voice}"
                end, letters, at = write(full, text, said or text, voice, 0.06), len(text), 0
                words[full] = []
                for word in text.split(" "):
                    at += len(word) + 1
                    words[full].append([word, round(0.94 * end * min(1, at / letters), 2)])
    for n, v in (("index.json", index), ("words.json", words)):
        (folder / n).write_text(json.dumps(v, indent=1, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    make(Path(sys.argv[1]), tuple(sys.argv[2:]) or tuple(CALLER))
