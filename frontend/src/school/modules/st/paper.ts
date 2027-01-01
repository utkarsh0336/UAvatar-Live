import { useCallback, useEffect, useRef, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { MINE } from "../../kit/leave";
import type { Me } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { keep, mine, onKept } from "../box/offers";
import type { Quiz } from "./parts";

/** A quiz with why this student got it, in numbers out of his own answers, and when his teacher reminded him. */
export interface OwnQuiz extends Quiz {
  why: { topic: string; names: Record<string, string>; right: number; of: number; n: number }[];
  reminded_at: string | null;
}
/** One question as module 5 gives it to a student: never with its key. */
export interface Item {
  id: string;
  n: number;
  kind: "one" | "many" | "number" | "text" | "match" | "picture";
  topic: Record<string, string>;
  text: string;
  body: { options?: string[]; left?: string[]; right?: string[] };
  marks: number;
  source: string;
}
export type Given = { choice?: number; choices?: number[]; value?: string; text?: string; pairs?: number[] };
export type Way = "voice" | "text" | "picture";
export interface Draft {
  given: Given;
  way: Way;
}
export interface Paper {
  quiz: Quiz & { class_name: string };
  items: Item[];
  answers: Record<string, Draft & { late?: boolean }>;
  until: string | null;
  started_at: string | null;
  now: string;
}
export interface Mark {
  points: number;
  out_of: number;
  correct: boolean | null;
  note: string;
}
export interface Result {
  quiz: Quiz;
  items: Item[];
  answers: Record<string, Draft>;
  marks: Record<string, Mark>;
  points: number;
  out_of: number;
}

/** Is there an answer that can be sent? */
export function ready(item: Item, g: Given): boolean {
  if (item.kind === "one" || item.kind === "picture") return typeof g.choice === "number";
  if (item.kind === "many") return !!g.choices?.length;
  if (item.kind === "number") return !!g.value?.trim();
  if (item.kind === "text") return !!g.text?.trim();
  return g.pairs?.length === item.body.left?.length && !!g.pairs?.every((p) => p >= 0);
}

/** The same places on the device as the old page of module 5: whoever changes between both goes on where they stood, and signing out clears both. */
const DRAFTS = (uid: string, quiz: string) => `uav-learning-${uid}-${quiz}`, SEEN = (quiz: string) => `${MINE}quiz-${quiz}`;
function read<T>(shelf: Storage, key: string): T | null {
  try {
    return JSON.parse(shelf.getItem(key) ?? "null") as T | null;
  } catch {
    return null;
  }
}
function write(shelf: () => Storage, key: string, value: unknown) {
  try {
    if (value) shelf().setItem(key, JSON.stringify(value));
    else shelf().removeItem(key);
  } catch {
    // a browser that keeps nothing: after a reload without a line it is asked for again
  }
}

/**
 * A quiz that is being answered. Every answer is first kept on this device (module 9) and then sent, also without a line, and later from another page.
 * The service takes one answer to a question, so `sent` closes it.
 */
export function usePaper(id: string, me: Me) {
  const { language } = useTexts();
  const { data: said, error, again } = useCall<Paper>(`/learning/quizzes/${id}/play`);
  const [had] = useState(() => {
    const h = read<{ uid: string; said: Paper; offset: number }>(sessionStorage, SEEN(id));
    return h?.uid === me.uid ? h : null;
  });
  const cut = !!error && (error.status === 0 || error.status >= 500), paper = said ?? (cut ? had?.said : undefined);
  const [drafts, setDrafts] = useState(() => read<Record<string, Draft>>(localStorage, DRAFTS(me.uid, id)) ?? {});
  const [waiting, setWaiting] = useState<string[]>([]), [refused, setRefused] = useState<{ question: string; code: string }[]>([]), [given, setGiven] = useState<string[]>([]), [wrong, setWrong] = useState<Refused>();
  const offset = useRef(had?.offset ?? 0), path = `/learning/quizzes/${id}/answers`; // offset: how far the clock of this device is from the clock of the service
  const inClass = paper?.quiz.place === "class" && paper.quiz.state === "open";
  useEffect(() => {
    if (!said) return;
    offset.current = new Date(said.now).getTime() - Date.now();
    write(() => sessionStorage, SEEN(id), { uid: me.uid, said, offset: offset.current });
  }, [said, id, me.uid]);
  // without a line it is asked again after a while; in class the teacher shows the next question, so the page looks every three seconds
  useEffect(() => {
    if (!cut && !inClass) return;
    const i = setInterval(again, cut ? 5000 : 3000);
    return () => clearInterval(i);
  }, [cut, inClass, again]);
  useEffect(() => {
    window.addEventListener("uav-access-saved", again); // more time was chosen: the service says until when
    return () => window.removeEventListener("uav-access-saved", again);
  }, [again]);
  // what the school has is no draft any more, and nothing stays when the quiz is over: other students use this device
  useEffect(() => {
    const open = Object.entries(drafts).filter(([q]) => !said?.answers[q]), over = said && (said.quiz.sent || said.quiz.state === "closed");
    write(() => localStorage, DRAFTS(me.uid, id), !over && open.length ? Object.fromEntries(open) : null);
  }, [drafts, said, me.uid, id]);
  const look = useCallback(async () => {
    const here = (await mine(me.uid, "learning")).filter((k) => k.call === path);
    setWaiting(here.filter((k) => !k.refused).map((k) => k.question));
    setRefused(here.filter((k) => k.refused).map((k) => ({ question: k.question, code: k.refused! })));
  }, [me.uid, path]);
  useEffect(() => {
    void look();
    return onKept(() => void look());
  }, [look]);
  const before = useRef(0);
  useEffect(() => {
    if (waiting.length < before.current) again(); // something has arrived
    before.current = waiting.length;
  }, [waiting.length, again]);

  const sent = (q: string) => !!paper?.answers[q] || waiting.includes(q) || (given.includes(q) && !refused.some((r) => r.question === q));
  const send = async (item: Item) => {
    const d = drafts[item.id];
    if (!d) return;
    const since = paper?.started_at ? (Date.now() + offset.current - new Date(paper.started_at).getTime()) / 1000 : undefined;
    await keep(me, { to: "learning", call: path, question: item.id, answer: { question_id: item.id, way: d.way, given: d.given, language, ...(since !== undefined && { made_after: Math.max(0, Math.round(since * 10) / 10) }) } });
    setGiven((g) => [...g, item.id]);
    await look();
  };
  const post = (what: "start" | "send") => call<Paper>("POST", `/learning/quizzes/${id}/${what}`).then(() => (setWrong(undefined), again()), setWrong);
  return {
    paper, error, again, wrong, waiting: waiting.length, refused, sent, send,
    draft: (q: string): Draft => paper?.answers[q] ?? drafts[q] ?? { given: {}, way: "text" },
    put: (q: string, d: Draft) => setDrafts((all) => ({ ...all, [q]: d })),
    start: () => post("start"),
    handIn: () => post("send"),
  };
}
