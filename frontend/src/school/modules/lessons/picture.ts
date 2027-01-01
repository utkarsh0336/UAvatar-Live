import { standIn } from "../../kit/api";

const kept = new Map<string, HTMLImageElement>();
/** An approved picture of module 4, fetched once. `ready` is called when it can be drawn. */
export function pictureOf(id: string, ready?: () => void): HTMLImageElement {
  let image = kept.get(id);
  if (!image) {
    const into = (image = new Image());
    kept.set(id, into);
    fetch(`/school-api/knowledge/pictures/${encodeURIComponent(id)}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} })
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(String(r.status)))))
      .then((b) => void (into.src = URL.createObjectURL(b)), () => void kept.delete(id));
  }
  if (ready && !image.naturalWidth) image.addEventListener("load", ready, { once: true });
  return image;
}
