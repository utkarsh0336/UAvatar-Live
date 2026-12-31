import { useEffect, useRef, useState } from "react";

/**
 * Reading a question aloud and speaking an answer, only where this device does both by itself: a voice of the device (localService), and listening without the
 * internet (processLocally). The voice of a child never leaves the device; where that is not possible there is no button for it. The same rule as in module 5.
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
  const [hears, setHears] = useState(false), [reads, setReads] = useState(false), ear = useRef<Ear | null>(null);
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
    setHears(false);
    void earClass()?.available?.({ langs: [LANG[language] ?? "en-US"], processLocally: true }).then((state) => here && setHears(state === "available"), () => undefined);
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
  const listen = () =>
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
