import { useEffect, useRef, useState } from "react";

import { call } from "../../kit/api";
import { Recorder, sendSound } from "../classroom/offers";

/**
 * Reading a question aloud: only with a voice of this device (localService). Speaking an answer: this device listens by itself without the internet (processLocally); where
 * it cannot, the ear of the school's own computer does it, if it knows the language and the parents have said yes to the voice. That sound becomes text and is gone. It
 * never goes to the maker of the browser; where neither is possible there is no button for it.
 */
const LANG: Record<string, string> = { en: "en-US", he: "he-IL", ar: "ar-SA" };
interface Ear {
  lang: string;
  processLocally?: boolean;
  start(): void;
  stop(): void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
}
type EarClass = { new (): Ear; available?: (o: { langs: string[]; processLocally: boolean }) => Promise<string> };
const earClass = () => (window as unknown as { SpeechRecognition?: EarClass }).SpeechRecognition;

export function useVoice(language: string) {
  const [hears, setHears] = useState<"" | "here" | "school">(""), [reads, setReads] = useState(false), ear = useRef<{ stop(): void } | null>(null);
  const own = () => speechSynthesis.getVoices().find((v) => v.localService && v.lang.toLowerCase().startsWith(language));
  useEffect(() => {
    if (!("speechSynthesis" in window)) return;
    const look = () => setReads(!!own());
    look();
    speechSynthesis.addEventListener("voiceschanged", look); // Chrome knows its voices a moment later
    return () => {
      speechSynthesis.removeEventListener("voiceschanged", look);
      speechSynthesis.cancel();
    };
  }, [language]);
  useEffect(() => {
    let here = true;
    setHears("");
    void (async () => {
      const own = await earClass()?.available?.({ langs: [LANG[language] ?? "en-US"], processLocally: true }).catch(() => "");
      const school = own !== "available" && !!navigator.mediaDevices && (await call<{ hears: boolean }>("GET", `/classroom/ear?language=${language}`).catch(() => null))?.hears;
      if (here) setHears(own === "available" ? "here" : school ? "school" : "");
    })();
    return () => {
      here = false;
      ear.current?.stop();
    };
  }, [language]);
  const say = (text: string) => {
    const voice = own();
    if (!voice) return;
    const u = new SpeechSynthesisUtterance(text);
    [u.voice, u.lang, u.rate] = [voice, voice.lang, Number(document.documentElement.dataset.speech) || 1]; // slower, if the student chose it (module 8)
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  };
  /** Listens until the student stops speaking or presses again; "" when nothing was heard. */
  const listen = () => (hears === "school" ? atSchool() : onDevice());
  const atSchool = async () => {
    let end = () => {};
    const over = new Promise<void>((done) => (end = done)), recorder = new Recorder((what) => what !== "speaks" && end());
    ear.current = { stop: end };
    try {
      await recorder.start();
      await over;
      const sound = await recorder.stop();
      return sound.length ? (await sendSound<{ text: string }>(`/classroom/ear?language=${language}`, sound)).text : "";
    } catch {
      await recorder.stop().catch(() => undefined);
      return ""; // no microphone, no line, no yes: typing is always there
    }
  };
  const onDevice = () =>
    new Promise<string>((done) => {
      const Kind = earClass();
      if (!Kind) return done("");
      const one = new Kind();
      let heard = "";
      one.lang = LANG[language] ?? "en-US";
      one.processLocally = true;
      one.onresult = (e) => (heard = Array.from(e.results).map((r) => r[0].transcript).join(" "));
      one.onend = () => done(heard.trim());
      ear.current = one;
      one.start();
    });
  return { hears, reads, say, listen, stop: () => ear.current?.stop() };
}
