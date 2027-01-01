import { useEffect, useState, type ReactNode } from "react";
import { Refused, standIn } from "../../kit/api";
import { PATHS } from "../../kit/icons";
import { Face, colourOf, scene, type IcName, type Kind } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { LANGUAGES as ALL } from "../../kit/texts-core";

/** What the service says (school/modules/library/api.py). */
export interface Given {
  avatar: string;
  name: string;
  state: "on" | "reading" | "office" | "uavatar" | "no" | "off";
  reason: string;
  answer: string;
}
export interface Thing {
  id: string;
  kind: "folder" | "file" | "link";
  name: string;
  whose: "school" | "own" | "uavatar";
  subject: string;
  grade: number | null;
  language: string;
  format: string;
  size: number;
  pages: number;
  files: number;
  reading: "" | "reading" | "read" | "unreadable";
  url: string;
  by_name: string;
  made_at: string | null;
  binned_at: string | null;
  shared: boolean;
  mine: boolean;
  given: Given[];
}
export interface Folder {
  at: string;
  path: { id: string; name: string }[];
  subject: string;
  grade: number | null;
  language: string;
  may_add: boolean;
  things: Thing[];
  waiting: number;
  bin: number;
}
export interface Detail extends Thing {
  file_name: string;
  about: string;
  begins: string;
  outline: { page: number; text: string }[];
  empty_pages: number[];
  path: Folder["path"];
  licence: string;
  allowed_by: string;
}
export interface Choices {
  subjects: { code: string; name: string }[];
  grades: number[];
  avatars: { avatar: string; name: string }[];
  yes_by: ("office" | "uavatar")[];
  most_mb: number;
  bin_days: number;
}
export type Mod = "um" | "sm" | "te";
export const LANGUAGES = ALL.map((l) => l.code);
export type Lang = "" | (typeof LANGUAGES)[number];

/** A call with its refusal: `run` gives true when it went through. */
export function useDo() {
  const [wrong, setWrong] = useState<Refused>(), [busy, setBusy] = useState(false);
  const run = async (what: () => Promise<unknown>) => {
    setBusy(true);
    setWrong(undefined);
    try {
      await what();
      return true;
    } catch (e) {
      setWrong(e as Refused);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { wrong, setWrong, busy, run };
}

/** The places have no name in the service; every other folder has the name that somebody gave it. */
export const usePlace = () => {
  const { t } = useTexts();
  return (x: { id: string; name: string }) => x.name || t(`library.place.${x.id}`);
};
const NAMES: Record<string, string> = { maths: "Mathematics", science: "Science", english: "English", history: "History" };
export const useSubject = (choices?: Choices) => {
  const { t } = useTexts();
  return (code: string) => subjectName(t, NAMES[code] ?? choices?.subjects.find((s) => s.code === code)?.name ?? code);
};
export const useLanguageName = () => {
  const { language } = useTexts();
  return (code: string) => new Intl.DisplayNames([language], { type: "language" }).of(code) ?? code;
};
/** "Mathematics, class 8", or what is missing of it. */
export function useFor(choices?: Choices) {
  const { t } = useTexts(), subject = useSubject(choices);
  return (x: { subject: string; grade: number | null }) => [x.subject && subject(x.subject), x.grade !== null && t("library.grade", { grade: x.grade })].filter(Boolean).join(", ") || t("library.for_nobody");
}

const ends = (name: string) => /\.(\w{2,4})$/.exec(name)?.[1].toUpperCase();
const SHORT: Record<string, string> = { pdf: "PDF", word: "DOC", powerpoint: "PPT", text: "TXT", picture: "PNG" };
/** The sign of a folder in the colour of its subject, or of a file with its kind. The words beside it say the same. */
export function Sign({ of, size = 60 }: { of: Pick<Thing, "kind" | "subject" | "format" | "name">; size?: number }) {
  if (of.kind === "folder") {
    const colour = of.subject ? colourOf(NAMES[of.subject] ?? of.subject) : "#4a5a78";
    return <svg width={size + 8} height={size + 8} viewBox="0 0 24 24" aria-hidden="true" focusable="false" style={{ flex: "none" }}><path d={PATHS.folder} fill={`color-mix(in srgb, ${colour} 12%, #fff)`} stroke={colour} strokeWidth={1.5} strokeLinejoin="round" /></svg>;
  }
  const word = of.kind === "link" ? "WEB" : of.format === "picture" ? (ends(of.name) ?? SHORT.picture) : (SHORT[of.format] ?? "TXT");
  return <span className="lib-sign" data-format={of.kind === "link" ? "link" : of.format} style={{ width: size, height: size, borderRadius: Math.round(size * 0.24), fontSize: Math.max(12, Math.round(size * 0.27)) }} aria-hidden="true">{word}</span>;
}
/** The picture of Eitan is the only one that lies on this PC; every other AI teacher has initials. */
export const AvatarFace = ({ of, size = 44 }: { of: { avatar: string; name: string }; size?: number }) => <Face name={of.name} size={size} picture={of.avatar === "eitan" ? scene("face") : undefined} />;

/** How a file stands, in at most four words. */
export function useStands(mod: Mod) {
  const { t } = useTexts();
  return (x: Thing): { kind: Kind; icon?: IcName; text: string } | null => {
    if (x.kind === "folder") return null;
    if (x.kind === "link") return { kind: "off", icon: "globe", text: t("library.is.link") };
    if (x.reading === "reading") return { kind: "wait", text: t("library.is.being_read") };
    const g = (["on", "reading", "office", "uavatar", "no"] as const).map((s) => x.given.filter((y) => y.state === s)).find((some) => some.length);
    if (!g) return x.reading === "unreadable" ? { kind: "warn", text: t("library.is.no_text") } : null;
    const { state, name } = g[0];
    if (state === "on") return { kind: "acc", text: g.length > 1 ? t("library.is.many", { n: g.length }) : t("library.is.on", { name }) };
    if (state === "reading") return { kind: "wait", text: t("library.is.reading", { name }) };
    if (state === "no") return { kind: "bad", text: t("library.is.no") };
    return { kind: "warn", text: t(state === "uavatar" ? "library.is.uavatar" : mod === "sm" ? "library.is.for_me" : "library.is.office") };
  };
}

// ------------------------------------------------------------------ the file itself
async function fetched(path: string): Promise<Blob> {
  const no = (code: string) => new Refused(0, { say: "The file cannot be opened now.", do: "", code });
  const answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} }).catch(() => Promise.reject(no("no_line")));
  if (!answer.ok) throw no("no_file");
  return answer.blob();
}
/** Opens it in a new tab, or saves what a browser cannot show (Word, PowerPoint). */
export async function openFile(path: string, x: { name: string; format: string }) {
  const url = URL.createObjectURL(await fetched(path)), a = document.createElement("a");
  a.href = url;
  if (x.format === "word" || x.format === "powerpoint") a.download = x.name;
  else (a.target = "_blank"), (a.rel = "noopener");
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
function Picture({ path, alt }: { path: string; alt: string }) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    let mine = "";
    void fetched(path).then((b) => setUrl((mine = URL.createObjectURL(b))), () => undefined);
    return () => URL.revokeObjectURL(mine);
  }, [path]);
  return url ? <img className="lib-picture" src={url} alt={alt} /> : null;
}
/** The first page as an AI teacher reads it: its words on a sheet of paper; a picture as it is. */
export function FirstPage({ of, path, children }: { of: Pick<Detail, "format" | "begins" | "name" | "about">; path: string; children?: ReactNode }) {
  const { t } = useTexts(), blocks = of.begins.split(/\n+/).filter(Boolean), titled = (blocks[0]?.length ?? 99) < 80;
  return (
    <figure className="lib-first" aria-label={t("library.first_page")}>
      {of.format === "picture" ? <Picture path={path} alt={of.about || of.name} /> : (
        <div className="lib-paper" dir="auto">{blocks.length ? blocks.slice(0, 9).map((b, i) => (i === 0 && titled ? <b key={i}>{b}</b> : <p key={i}>{b}</p>)) : <p>{t("library.no_words")}</p>}</div>
      )}
      {children}
    </figure>
  );
}
