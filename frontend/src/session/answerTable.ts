/** A table that the server sends beside a short spoken answer, e.g. the sizes and codes of a product. */
export interface AnswerTable {
  title: string;
  head: string[];
  rows: string[][];
  turnId: number;
}

export const TABLE_MAX_ROWS = 60;
export const TABLE_MAX_COLUMNS = 3;

const texts = (v: unknown): v is string[] => Array.isArray(v) && v.every((x) => typeof x === "string");

/** The table of a server message, or null when it is not one. Nothing is cut: a table with missing rows would mislead the caller. */
export function readTable(msg: Record<string, unknown>): AnswerTable | null {
  const { title, head, rows, turn_id: turnId } = msg;
  if (typeof title !== "string" || typeof turnId !== "number" || !texts(head) || !Array.isArray(rows)) return null;
  if (!head.length || head.length > TABLE_MAX_COLUMNS || !rows.length || rows.length > TABLE_MAX_ROWS) return null;
  if (!rows.every((r) => texts(r) && r.length === head.length)) return null;
  return { title, head, rows: rows as string[][], turnId };
}
