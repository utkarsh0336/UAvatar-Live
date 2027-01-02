/** FNV-1a and a final mix: eight hex digits that change with every letter of the content. For a prototype only; a real release needs a real hash. */
export function fingerprint(text: string): string {
  let h = 0x811c9dc5;
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 0x01000193);
  h = Math.imul(h ^ (h >>> 15), 0x2c1b3c6d); h ^= h >>> 13;
  return (h >>> 0).toString(16).padStart(8, "0");
}
export const contentPrint = (r: { avatar: string; part: string; version: string; title: string; changes: string[] }) => fingerprint([r.avatar, r.part, r.version, r.title, ...r.changes].join("|"));
