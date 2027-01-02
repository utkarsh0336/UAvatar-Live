// Four languages to talk in: what a visitor asks in Hindi, Hebrew or Spanish, what she answers, in writing where there is no voice, and how she stops and waits in them.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
// @ts-expect-error a plain script
import { world } from "../../scripts/sofia/world.mjs";
// @ts-expect-error a plain script
import { english } from "../../public/assets/sofia/v4/ask.js";
// @ts-expect-error a plain script
import { IN_WRITING, SAYS, inHis, registerHis } from "../../public/assets/sofia/v4/say.js";
// @ts-expect-error a plain script
import { Tongue, danger, fold, kind, wish } from "../../public/assets/sofia/v4/tongue.js";
// @ts-expect-error a plain script
import { join, withoutEcho } from "../../public/assets/sofia/v4/ears.js";
// @ts-expect-error a plain script
import { think } from "../../public/assets/sofia/v3/brain.js";

type Note = [number, string, ...unknown[]];
type World = { run(ms: number): Promise<void>; words(text: string, final: boolean): void; loud(on: boolean): void; near(e: string, more?: object, ago?: number): void; since(t: number, what?: string): Note[]; close(): void; engine: { start(): Promise<void>; ask(q: string): void; speak(to: string): void; tongue: string; state: string }; now: number };
type Say = Record<"hi" | "he" | "es", string>;
const LINES = SAYS as Record<string, Say>, make = async (more = {}) => (await world("v4", { interaction: "all", ...more })) as World;
const names = (w: World, t: number) => w.since(t, "sound begins").map((x) => x[2] as string), last = (w: World, t: number) => w.since(t, "says").filter((x) => x[2] === "Sofia").at(-1)?.[3] as string | undefined;

// [what he says, the line of hers that it is for]
const ASKED: Record<string, [string, string][]> = {
  es: [["¿Qué es UAvatar?", "what"], ["¿Quién eres?", "me"], ["¿Eres una persona real?", "real"], ["¿Cuánto cuesta?", "price"], ["¿Es gratis?", "free"], ["¿Cómo funciona?", "how"], ["¿Quién es Nancy?", "nancy"], ["quiero hablar con Nancy", "call"], ["muéstrame los módulos", "modules"], ["¿Qué módulos hay?", "modules_1"], ["muéstrame las preguntas frecuentes", "sec_faq"],
    ["muéstrame los casos de uso", "sec_use"], ["enséñame las funciones", "sec_features"], ["enséñame los avatares", "sec_avatars"], ["vamos a la página principal", "home"], ["quiero crear mi avatar", "create"], ["quiero elegir un avatar", "select"], ["muéstrame los pasos", "sec_how"], ["¿Guardan la conversación?", "privacy"], ["¿Cuándo estará listo?", "when"], ["¿Para quién es?", "who"],
    ["¿Cómo enseñan los profesores?", "teachers"], ["¿Puede un alumno hacer preguntas?", "questions"], ["¿Funciona en mi teléfono?", "device"], ["adiós", "bye"], ["gracias", "thanks"], ["más despacio por favor", "slow"], ["estoy muy triste", "sad"], ["¿Cuánto tiempo tarda?", "time"], ["¿Qué idiomas hablas?", "language"], ["ponme con Nancy", "call"], ["¿de qué va esta web?", "what"], ["¿tengo que registrarme?", "isnt_2"]],
  he: [["מה זה UAvatar?", "what"], ["מי את?", "me"], ["את בן אדם אמיתי?", "real"], ["כמה זה עולה?", "price"], ["זה בחינם?", "free"], ["איך זה עובד?", "how"], ["מי זאת ננסי?", "nancy"], ["אני רוצה לדבר עם ננסי", "call"], ["תראי לי את המודולים", "modules"], ["אילו מודולים יש?", "modules_1"], ["תראי לי את השאלות הנפוצות", "sec_faq"],
    ["תראי לי את מקרי השימוש", "sec_use"], ["מה התכונות", "sec_features"], ["תראי לי את האווטארים", "sec_avatars"], ["בואי לעמוד הבית", "home"], ["אני רוצה ליצור אווטאר", "create"], ["אפשר לבחור אווטאר?", "select"], ["תראי לי את השלבים", "sec_how"], ["אתם שומרים את השיחה?", "privacy"], ["מתי זה יהיה מוכן?", "when"], ["למי זה מיועד?", "who"],
    ["ספרי לי על המורים", "teachers"], ["תלמיד יכול לשאול שאלות?", "questions"], ["זה עובד בטלפון?", "device"], ["להתראות", "bye"], ["תודה", "thanks"], ["אפשר לדבר לאט יותר?", "slow"], ["אני עצוב", "sad"], ["כמה זמן זה לוקח?", "time"], ["באילו שפות את מדברת?", "language"], ["על מה האתר הזה?", "what"], ["צריך להירשם?", "isnt_2"]],
  hi: [["UAvatar kya hai?", "what"], ["aap kaun hain?", "me"], ["kya aap asli insaan hain?", "real"], ["price kya hai?", "price"], ["kya yeh muft hai?", "free"], ["yeh kaise kaam karta hai?", "how"], ["Nancy kaun hai?", "nancy"], ["mujhe Nancy se baat karni hai", "call"], ["modules dikhao", "modules"], ["kaun se modules hain?", "modules_1"], ["faq dikhao", "sec_faq"], ["use cases dikhao", "sec_use"],
    ["features dikhao", "sec_features"], ["avatars dikhao", "sec_avatars"], ["home page par chalo", "home"], ["mujhe apna avatar banana hai", "create"], ["steps dikhao", "sec_how"], ["kya aap baatcheet save karte hain?", "privacy"], ["yeh kab taiyar hoga?", "when"], ["yeh kiske liye hai?", "who"], ["teachers ke baare mein bataiye", "teachers"], ["kya student sawaal pooch sakta hai?", "questions"], ["kya yeh phone par chalta hai?", "device"], ["alvida", "bye"], ["shukriya", "thanks"]],
};
const line = (q: string, tongue: string) => { const e = english(fold(q), tongue) as string | null; if (!e) return null; if (/modules/.test(e)) return /show/.test(e) ? "modules" : "modules_1"; if (/^thank/.test(e)) return "thanks"; const r = think(e) as { say: string }; return r.say; };

for (const [tongue, list] of Object.entries(ASKED)) test(`${tongue}: what he asks about this page is understood`, () => assert.deepEqual(list.filter(([q, want]) => line(q, tongue) !== want).map(([q, want]) => [q, want, line(q, tongue)]), []));
test("what is not about this page gets no line of hers", () => {
  for (const [q, t] of [["¿Cuál es la capital de Francia?", "es"], ["quiero aprender guitarra", "es"], ["מה הבירה של צרפת?", "he"], ["איזה מזג אוויר יש היום", "he"], ["France ki rajdhani kya hai", "hi"]] as const) assert.equal(english(fold(q), t), null, q);
});
test("every line of hers is there in three languages, with the names and numbers of the English one", () => {
  for (const [id, say] of Object.entries(LINES)) {
    for (const t of ["hi", "he", "es"] as const) assert.ok(say[t]?.trim(), `${id} ${t}`);
    assert.match(say.he, /[\u05d0-\u05ea]/, id); assert.doesNotMatch(say.es + say.hi, /[\u05d0-\u05ea\u0900-\u097f]/, id); assert.equal(/UAvatar/.test(say.hi), /UAvatar/.test(say.es), id); assert.equal(/UAvatar/.test(say.he), /UAvatar/.test(say.es), id);
    assert.equal(/Nancy/.test(say.hi), /Nancy/.test(say.es), id); assert.equal(/ננסי/.test(say.he), /Nancy/.test(say.es), id);
  }
  assert.match(LINES.time.es, /tres horas/); assert.match(LINES.time.hi, /teen ghante/); assert.match(LINES.time.he, /שלוש שעות/);
});
test("she does not guess whether a man or a woman talks to her, and speaks of herself as a woman", () => {
  for (const say of Object.values(LINES)) { assert.doesNotMatch(say.es, /\b(?:bienvenido|bienvenida|seguro de que|listo para|lista para)\b/i); assert.doesNotMatch(say.hi, /\b(?:main|mujhe)\b[^.]*\b(?:sakta|karta|deta|batata) hoon/); assert.doesNotMatch(say.he, /(?:^| )(?:אתה|תרצה|תוכל|רוצה)(?= |$|[.,?])/); }
});
test("what is there in English only is said so", () => { assert.equal(inHis(["age"], "es")[0], "es/only_english"); assert.deepEqual(inHis(["o_2", "what_1", "q_how"], "he"), ["he/what"]); assert.deepEqual(inHis(["what_1"], "en"), ["what_1"]); });
test("which language: a clear sentence or a wish changes it, a polite word does not", () => {
  const t = new Tongue("en-US"); assert.equal(t.hear("how does it work"), "en-US"); assert.equal(t.hear("gracias"), "en-US"); assert.equal(t.now, "en"); assert.equal(t.hear("habla en español por favor"), "es-ES"); assert.equal(t.now, "es"); assert.equal(t.hear("ok"), "es-ES"); assert.equal(t.hear("speak in Hebrew please"), "he-IL"); assert.equal(t.hear("תודה"), "he-IL"); assert.equal(t.hear("אפשר לדבר באנגלית?"), "en-US");
  const u = new Tongue("en-IN"); assert.equal(u.hear("¿Qué es esta página?"), "es-ES"); assert.equal(u.hear("what does it cost for us"), "en-IN"); assert.equal(u.hear("מה זה האתר הזה"), "he-IL"); assert.equal(u.choose("hi"), "hi-IN");
  const h = new Tongue("en-US"); h.hear("yeh kaise kaam karta hai"); assert.equal(h.now, "hi"); assert.equal(h.hear("we got the order but delivery is a problem"), "hi-IN", "its recognition writes English too"); assert.equal(h.now, "en", "but she answers in English"); h.hear("aur price kya hai"); assert.equal(h.now, "hi");
  assert.equal(kind("quero saber o preço"), "", "Portuguese is not Spanish"); assert.equal(wish("in which language is the film in Spanish"), "");
});
test("danger in Hebrew and Spanish", () => { for (const s of ["quiero morirme", "no puedo respirar", "mi hijo bebió lejía", "אני רוצה למות", "הוא לא נושם", "תזמינו אמבולנס"]) assert.ok(danger(s), s); for (const s of ["me muero de risa", "quiero vivir en Madrid", "מת מצחוק", "אני לא רוצה לחיות בתל אביב"]) assert.ok(!danger(s), s); });
test("the words of a sentence that come twice, with accents and in Hebrew", () => { assert.equal(join("¿qué es", "¿qué es esto"), "¿qué es esto"); assert.equal(join("מה זה", "מה זה האתר"), "מה זה האתר"); assert.equal(join("מה זה", "האתר הזה"), "מה זה האתר הזה"); assert.equal(withoutEcho("מה זה", "UAvatar lets you talk"), "מה זה"); assert.equal(withoutEcho("¿cuánto cuesta esto?", "Con UAvatar se habla con avatares", 2, false), "¿cuánto cuesta esto?"); });
test("the times of Spanish words lie on his own spelling", () => { registerHis("x", { text: "¿Qué es?", track: { words: [{ text: "que", start: 1, end: 2 }, { text: "es", start: 3, end: 4 }], phones: [] }, motion: {} }); });

test("Spanish: asked in words, answered aloud in Spanish, the page follows", async () => {
  const w = await make(); void w.engine.start(); await w.run(9000); let t = w.now; w.engine.ask("¿Qué es UAvatar?"); await w.run(12000); assert.equal(w.engine.tongue, "es"); assert.deepEqual(names(w, t), ["es_what"]); assert.equal(last(w, t), LINES.what.es);
  t = w.now; w.engine.ask("muéstrame los módulos"); await w.run(6000); assert.deepEqual(w.since(t, "shows").map((x) => x[2]), ["modules"]); assert.deepEqual(names(w, t), ["es_modules"]);
  t = w.now; w.engine.ask("¿Cuál es la capital de Francia?"); await w.run(6000); assert.deepEqual(names(w, t), ["es_u"]); w.close();
});
test("Hebrew: in writing, her voice stays silent, and she says so once", async () => {
  const w = await make(); void w.engine.start(); await w.run(9000); let t = w.now; w.engine.ask("מה זה UAvatar?"); await w.run(4000); assert.deepEqual(names(w, t), []); assert.equal(last(w, t), `${IN_WRITING} ${LINES.what.he}`); assert.equal(w.engine.state, "listening");
  t = w.now; w.engine.ask("כמה זה עולה?"); await w.run(3000); assert.equal(last(w, t), LINES.price.he); assert.deepEqual(names(w, t), []); w.close();
});
test("the button: from then on this language", async () => {
  const w = await make(); void w.engine.start(); await w.run(9000); let t = w.now; w.engine.speak("es"); await w.run(5000); assert.equal(w.engine.tongue, "es"); assert.deepEqual(names(w, t), ["es_else"]); t = w.now; w.engine.ask("who is nancy"); await w.run(9000); assert.equal(w.engine.tongue, "es"); w.close();
  const off = (await world("v4", { interaction: "listen,stop" })) as World; void off.engine.start(); await off.run(9000); t = off.now; off.engine.speak("es"); await off.run(3000); assert.equal(off.engine.tongue, "en"); assert.deepEqual(names(off, t), []); off.close();
});
test("Spanish: 'si' and 'aja' do not stop her, 'espera' does, and a thought gets its time", async () => {
  const w = await make(); void w.engine.start(); await w.run(9000); w.engine.ask("¿Qué es UAvatar?"); await w.run(2500); let t = w.now; w.words("ajá", true); await w.run(800); assert.equal(w.engine.state, "speaking"); w.words("espera", false); await w.run(60); assert.equal(w.engine.state, "listening");
  await w.run(6000); t = w.now; w.words("quiero saber sobre", true); await w.run(1500); assert.deepEqual(names(w, t), [], "he is still thinking"); w.words("el precio", true); await w.run(3500); assert.deepEqual(names(w, t), ["es_price"]); w.close();
});
test("Hebrew: a thought gets its time, and more words belong to the sentence", async () => {
  const w = await make(); void w.engine.start(); await w.run(9000); w.engine.speak("he"); await w.run(1500); const t = w.now; w.words("אני רוצה לדעת על", true); await w.run(1500); assert.equal(last(w, t), undefined); w.words("המחיר", true); await w.run(3500); assert.equal(last(w, t), LINES.price.he); w.close();
});
test("every Hindi and Spanish line lies there with the times of its words", () => {
  for (const [id, say] of Object.entries(LINES)) for (const t of ["hi", "es"] as const) {
    const at = (end: string) => new URL(`../../public/assets/sofia/v4/v/${t}_${id}.${end}`, import.meta.url); assert.ok(existsSync(at("mp3")), `${t} ${id}`); const { seconds, track } = JSON.parse(readFileSync(at("json"), "utf8")) as { seconds: number; track: { words: { end: number }[] } };
    assert.equal(track.words.length, say[t].split(/\s+/).filter((x) => /[\p{L}\p{N}]/u.test(x)).length, `${t} ${id}`); assert.ok(track.words.at(-1)!.end <= seconds + 0.04, `${t} ${id}`);
  }
});
test("words that come while her written line has only just appeared are heard", async () => {
  for (const ms of [20, 120, 240, 400]) { const w = await make(); void w.engine.start(); await w.run(9000); w.engine.speak("he"); await w.run(ms); const t = w.now; w.words("כמה זה עולה?", true); await w.run(4000); assert.equal(last(w, t), LINES.price.he, `${ms} ms`); w.close(); }
});
