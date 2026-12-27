/** The little Markdown of the guides, without the page. Nothing in it becomes HTML. */
export type Block = { kind: "h2" | "h3" | "p"; text: string } | { kind: "ol" | "ul"; items: string[] };
export type Part = string | { name: string; path: string } | { code: string };

/** "#" and "##" headings, numbered steps, points and paragraphs. */
export function blocks(text: string): Block[] {
  const out: Block[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const s = raw.trim(), last = out[out.length - 1];
    const step = /^\d+\.\s+(.*)$/.exec(s), point = /^[-*]\s+(.*)$/.exec(s), head = /^(#{1,3})\s+(.*)$/.exec(s);
    if (step || point) {
      const kind = step ? "ol" : "ul", item = (step ?? point)![1];
      if (last && "items" in last && last.kind === kind) last.items.push(item);
      else out.push({ kind, items: [item] });
    } else if (head) out.push({ kind: head[1].length === 1 ? "h2" : "h3", text: head[2] });
    else if (s) out.push({ kind: "p", text: s });
  }
  return out;
}

/** [Name of a page](#/address) and `code` inside a line. */
export const parts = (text: string): Part[] =>
  text.split(/(\[[^\]]+\]\(#\/[^)]*\)|`[^`]+`)/).filter(Boolean).map((part) => {
    const page = /^\[([^\]]+)\]\(#(\/[^)]*)\)$/.exec(part);
    if (page) return { name: page[1], path: page[2] };
    return /^`[^`]+`$/.test(part) ? { code: part.slice(1, -1) } : part;
  });
