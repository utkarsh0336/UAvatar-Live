import { Refused, standIn } from "../../kit/api";

/** As the service: school/modules/knowledge/read.py MOST_BYTES. A bigger file is refused here, before a single byte is sent. */
export const MOST_BYTES = 60 * 1024 * 1024;

/** Sends one file as the body of a call, and says how far it is (0 to 1). The service looks at the bytes, never at the name. */
export function send<T>(path: string, query: Record<string, string | number | undefined>, file: File, progress: (share: number) => void): Promise<T> {
  const search = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== "").map(([k, v]) => [k, String(v)]));
  return new Promise<T>((done, failed) => {
    if (file.size > MOST_BYTES) return failed(new Refused(413, { say: "The file is larger than 60 MB.", do: "Split it into parts.", code: "too_large" }));
    const x = new XMLHttpRequest();
    x.open("POST", `/school-api${path}?${search}`);
    x.setRequestHeader("Content-Type", "application/octet-stream");
    if (standIn.get()) x.setRequestHeader("X-Stand-In", standIn.get());
    x.upload.onprogress = (e) => e.lengthComputable && progress(e.loaded / e.total);
    x.onerror = () => failed(new Refused(0, { say: "There is no connection.", do: "", code: "no_line" }));
    x.onload = () => {
      let body: unknown;
      try {
        body = JSON.parse(x.responseText);
      } catch {
        body = { say: `The service answers ${x.status}.`, do: "", code: "mistake" };
      }
      if (x.status >= 200 && x.status < 300) done(body as T);
      else failed(new Refused(x.status, body as Refused["problem"]));
    };
    x.send(file);
  });
}
