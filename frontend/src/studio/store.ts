import { useSyncExternalStore } from "react";
import { media, PLACES, RECOMMENDED, type Part, type PlaceId } from "./data";

export interface Photo {
  url: string;
  /** What is wrong with it, or "" when it is good. */
  problem: string;
  /** One of the sample photos of the preview. */
  sample?: boolean;
}
export type Stage = "draft" | "training" | "check" | "ready";
export const STAGE: Record<Stage, string> = { draft: "Draft", training: "In training", check: "Waiting for your yes", ready: "Ready" };

export interface Own {
  id: string;
  name: string;
  stage: Stage;
  /** Noa: the finished example that is there from the start. */
  noa?: boolean;
  photos: Partial<Record<PlaceId, Photo>>;
  /** Who is in the photos. A real person has to agree in writing: `consent` is the name of that file. */
  person: "ai" | "real";
  consent: string;
  voiceWords: string;
  cards: number;
  /** Which of the four voices. */
  voice: number;
  /** 0, 1 or 2: the moment of the example training that is shown. */
  moment: number;
  /** The visitor's decision on each part, and the parts that are being made again or came back in a new version. */
  verdict: Partial<Record<Part, "good" | "again">>;
  redoing: Part[];
  redone: Part[];
  tries: number;
}

const NOA: Own = { id: "noa", name: "Noa", stage: "ready", noa: true, photos: {}, person: "ai", consent: "", voiceWords: "", cards: RECOMMENDED, voice: 0, moment: 2, verdict: {}, redoing: [], redone: [], tries: 0 };

/** The sample lesson with still pictures, under the name of an avatar of the service. Prompt 6 of the module replaces it. */
export const example = (id: string, name: string): Own => ({ ...NOA, id, name, noa: false });

/** The avatars of this visit. They live only in the open page: a reload forgets them, and nothing is sent anywhere. */
let avatars: Own[] = [NOA];
let made = 0;
const readers = new Set<() => void>();
function save(next: Own[]) {
  avatars = next;
  readers.forEach((tell) => tell());
}
function listen(tell: () => void) {
  readers.add(tell);
  return () => void readers.delete(tell);
}

export const useAvatars = () => useSyncExternalStore(listen, () => avatars);
export const find = (id: string) => avatars.find((a) => a.id === id);
export const change = (id: string, part: Partial<Own>) => save(avatars.map((a) => (a.id === id ? { ...a, ...part } : a)));
export function remove(id: string) {
  Object.values(find(id)?.photos ?? {}).forEach(release);
  save(avatars.filter((a) => a.id !== id));
}
/** A new, empty avatar. An empty draft that is there already is used again. */
export function create(): string {
  const empty = avatars.find((a) => a.stage === "draft" && !a.name && !Object.keys(a.photos).length);
  if (empty) return empty.id;
  const id = `own-${++made}`;
  save([...avatars, { ...NOA, id, name: "", stage: "draft", noa: false, moment: 1 }]);
  return id;
}

/** Did the visitor choose own photos? Then the results in this preview still show the example Eitan, and the pages say so. */
export const isTheirs = (a: Own) => Object.values(a.photos).some((p) => !p.sample);
/** The name in a sentence, also while there is none yet. */
export const called = (a: Own) => a.name || "your avatar";

/** The browser keeps the memory of a chosen photo until it is told to let go. */
export function release(photo?: Photo) {
  if (photo && !photo.sample) URL.revokeObjectURL(photo.url);
}
export const samplePhotos = (): Own["photos"] =>
  Object.fromEntries(PLACES.map((p) => [p.id, { url: media(p.sample), sample: true, problem: "better" in p ? "Too dark" : "" }]));

/** Size and light of a photo, checked right here in the browser. Whose face it is and from which side: that is work for the real module. */
export async function checkPhoto(file: File): Promise<Photo | null> {
  let picture: ImageBitmap;
  try {
    picture = await createImageBitmap(file);
  } catch {
    return null; // no picture, or a format that this browser cannot read
  }
  const side = Math.max(picture.width, picture.height);
  const pen = Object.assign(document.createElement("canvas"), { width: 48, height: 48 }).getContext("2d", { willReadFrequently: true })!;
  pen.drawImage(picture, 0, 0, 48, 48);
  picture.close();
  const { data } = pen.getImageData(0, 0, 48, 48);
  let light = 0;
  for (let i = 0; i < data.length; i += 4) light += (0.2126 * data[i] + 0.7152 * data[i + 1] + 0.0722 * data[i + 2]) / (data.length / 4);
  return { url: URL.createObjectURL(file), problem: side < 1024 ? `Too small: ${side} pixels` : light < 50 ? "Too dark" : light > 238 ? "Too bright" : "" };
}
