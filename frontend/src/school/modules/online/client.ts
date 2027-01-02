import { Film, STRIP, fieldsOf, numberOf, type Needs, type Room } from "./film";

/**
 * The library of LiveKit for the browser. It is loaded only when the service gives a seat on this line, from a file beside the pages that is not there yet
 * (docs/school/papers/ONLINE.md: frontend/public/livekit/livekit-client.esm.mjs). Never from elsewhere: the rules of our pages allow only our own address.
 */
async function room(): Promise<Room> {
  const where = new URL("/livekit/livekit-client.esm.mjs", location.origin).href; // whole, so that the program that builds our pages leaves it alone
  const answer = await fetch(where, { method: "HEAD" });
  if (!answer.ok || !/javascript/.test(answer.headers.get("content-type") ?? "")) throw new Error("The library is not there.");
  const library = (await import(/* @vite-ignore */ where)) as { Room: new (how: object) => Room };
  return new library.Room({ adaptiveStream: true, dynacast: true });
}

/** Every picture of the film on a canvas: the strip is read there, and the picture above it goes on as JPEG, as it came over the own line. */
const watch: Needs["watch"] = (element, on) => {
  const film = element as HTMLVideoElement, canvas = document.createElement("canvas"), pen = canvas.getContext("2d", { willReadFrequently: true })!;
  let over = false;
  film.muted = true;
  film.playsInline = true;
  void film.play().catch(() => undefined);
  const next = () => {
    if (over) return;
    const w = film.videoWidth, h = film.videoHeight;
    if (w && h) {
      // the height of the strip in this size: the film may come smaller than it was sent. The picture itself is square or higher, never lower than the strip
      const whole = Math.round((w / 512) * STRIP), rows = Math.max(2, Math.min(whole, h >> 1));
      canvas.width = w;
      canvas.height = h;
      pen.drawImage(film, 0, 0);
      const n = numberOf(fieldsOf(pen.getImageData(0, h - rows, w, rows).data, w, rows));
      on(n, async () => {
        const only = document.createElement("canvas");
        only.width = w;
        only.height = h - rows;
        only.getContext("2d")!.drawImage(canvas, 0, 0);
        const made = await new Promise<Blob | null>((done) => only.toBlob(done, "image/jpeg", 0.88));
        return made ? made.arrayBuffer() : null;
      });
    }
    film.requestVideoFrameCallback(next);
  };
  film.requestVideoFrameCallback(next);
  return () => ((over = true), film.pause(), film.remove());
};

export const newFilm = (take: Needs["take"]) => new Film({ room, watch, take, clock: () => performance.now() / 1000 });
