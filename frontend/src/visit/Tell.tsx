import type { Tongue } from "../session/types";
import { looks, pieces, say } from "./words";

/** A sentence of the page in the language of the talk. In English it is only the text, as before. */
export function Tell({ tongue, name = "", children }: { tongue: Tongue; name?: string; children: string }) {
  if (tongue === "en") return <>{children}</>;
  const text = say(tongue, children, name);
  return <span {...looks(tongue, text)}>{text}</span>;
}

/** In a line from right to left a name, a price or a telephone number keeps its own order. */
export function Said({ text, lang }: { text: string; lang?: Tongue }) {
  return looks(lang, text).dir !== "rtl" ? <>{text}</> : <>{pieces(text).map((piece, i) => (i % 2 ? <bdi key={i} dir="ltr">{piece}</bdi> : piece))}</>;
}
