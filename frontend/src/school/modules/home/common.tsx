import { useEffect, useState } from "react";
import { standIn, useCall } from "../../kit/api";
import { PAGES, type Me, type Page } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";

/** The AI teacher of the school, as module 1 has made him (GET /home/teacher). */
export interface MediaFile {
  id: string;
  name: string;
  file: string;
  preview: string;
  seconds: number;
}
export interface TeacherInfo {
  trainer_id: string;
  name: string;
  about: string;
  source: "service" | "folder" | "none";
  face: string;
  pictures: MediaFile[];
  clips: MediaFile[];
  voice: MediaFile | null;
  says: string;
}
export const useTeacher = () => useCall<TeacherInfo>("/home/teacher");

const kept = new Map<string, Promise<string>>();
/**
 * A file of the school's service as an address for <img>, <video> or <audio>. The service asks who it is, and a tag of its own cannot send who stands in,
 * so the file is fetched once and kept for this page. undefined: still coming; "": it is not there.
 */
export function useFetched(address?: string) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    if (!address) return;
    let here = true;
    const who = standIn.get(), key = `${who}|${address}`;
    let found = kept.get(key);
    if (!found) {
      found = fetch(`/school-api${address}`, { credentials: "same-origin", headers: who ? { "X-Stand-In": who } : {} })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
        .then((b) => URL.createObjectURL(b));
      kept.set(key, found);
      found.catch(() => kept.delete(key));
    }
    found.then(
      (u) => here && setUrl(u),
      () => here && setUrl(""),
    );
    return () => void (here = false);
  }, [address]);
  return url;
}
/** A picture, clip or voice of the teacher. */
export const useMedia = (path?: string) => useFetched(path && `/home/teacher/file?path=${encodeURIComponent(path)}`);

/** The website's lesson with the teacher of module 1 runs only when this PC starts the pages with the service of module 1 (VITE_TRAINER=1). */
export const LESSON = import.meta.env.VITE_TRAINER === "1" ? "index.html#teacher/eitan" : "";

/** Is there anything to see on the private page "His look"? Asked once by each page that links there; only then there is a link. */
export const useLookThere = () => useCall<{ there: boolean }>("/home/look/there").data?.there;

/** The first page under this beginning that this person may open, or null: then its module is not on main yet, and nothing links to an empty page. */
export function pageFor(way: string, me: Me): Page | null {
  const path = way.split("?")[0]; // what stands behind the ? opens a part of the page
  const fits = (p: Page) => (p.path === path || p.path.startsWith(`${path}/`)) && !p.path.includes(":") && p.roles.some((r) => me.roles.includes(r));
  return PAGES.find((p) => fits(p) && p.path === path) ?? PAGES.find((p) => fits(p) && p.menu) ?? PAGES.find(fits) ?? null;
}
export const hrefFor = (page: Page) => link(page.path);

/** A text that may be missing: a topic or a subject that this module does not know yet is shown in plain words, never as its key. */
export function useSoft() {
  const { t } = useTexts();
  return (key: string, otherwise: string) => {
    const said = t(key);
    return said === key ? otherwise.replace(/[._]+/g, " ") : said;
  };
}

/** A percentage in the way of the language. */
export function usePercent() {
  const { language } = useTexts();
  return (n: number | null | undefined) => (n === null || n === undefined ? "–" : new Intl.NumberFormat(language, { style: "percent" }).format(n / 100));
}

export const STATES = { works: "good", practice: "warning", building: "info" } as const;
export type State = keyof typeof STATES;

/** The teacher's name in the letters of the page: Eitan, איתן, إيتان. A name that the texts do not know stays as module 1 wrote it. */
export function useTeacherName() {
  const soft = useSoft();
  return (teacher?: { trainer_id: string; name: string } | null) => (teacher ? soft(`home.name.${teacher.trainer_id}`, teacher.name || teacher.trainer_id) : "");
}
