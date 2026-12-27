import { Refused, standIn } from "../../kit/api";

/** Module 11: what the pages of the links share. The calls stand in school/modules/links/api.py. */
export const SCOPES = ["classes.read", "students.read", "teachers.read", "oneroster.read"] as const;
export type Scope = (typeof SCOPES)[number];
export const MOST_BYTES = 5 * 1024 * 1024; // takes_files(megabytes=5) of the import

export interface Key {
  id: string;
  name: string;
  prefix: string;
  scopes: Scope[];
  per_minute: number;
  expires_at: string;
  made_by_name: string;
  made_at: string;
  revoked_at: string | null;
  revoked_by_name: string;
  revoked_why: "" | "office" | "in_address";
  last_used_at: string | null;
  uses: number;
  practice: boolean;
  state: "active" | "ended" | "revoked";
}
export interface MadeKey extends Key {
  key: string;
}
export interface Overview {
  keys_active: number;
  keys_all: number;
  students: number;
  classes: number;
  accounts_needed: number;
  example_class: string;
  address: string;
}
export interface School {
  id: string;
  name: string;
}
export interface Lists {
  students: number;
  classes: number;
  years: number;
  current_year: string;
  linked: number;
  last_import: string | null;
}
export interface Fault {
  where: string;
  row: number;
  column: string;
  code: string;
  value: string;
  say: string;
}
export interface Counts {
  new: number;
  changed: number;
  back: number;
  moved: number;
  same: number;
  classes: number;
  years: number;
  not_in_file: number;
  others: number;
}
export interface Preview {
  kind: "oneroster" | "excel";
  where: string;
  source: string;
  plan: string;
  ready: boolean;
  counts: Counts;
  new: { given: string; family: string; classes: string[]; sid: string }[];
  changed: { given: string; family: string; before: { given: string; family: string; email: string } }[];
  back: { given: string; family: string }[];
  classes: { name: string; grade: number; year_name: string }[];
  years: { name: string; starts: string; ends: string }[];
  faults: Fault[];
  more_faults: number;
}
export interface Account {
  provider: "google" | "microsoft";
  state: "account_needed";
  domain: string;
  tenant: string;
  client_id: string;
  sign_in: boolean;
  rosters: boolean;
  classes: boolean;
  saved_by_name: string;
  saved_at: string | null;
  redirect: string;
}

/** UAvatar's admin makes keys for the school that he chose; it stays chosen while the tab is open. */
const CHOSEN = "uav-links-school";
export const chosenSchool = {
  get: () => sessionStorage.getItem(CHOSEN) ?? "",
  set: (id: string) => sessionStorage.setItem(CHOSEN, id),
};

/** A file from the service (Excel, the OneRoster zip): it is fetched with the same sign-in as every call, then saved by the browser. */
export async function download(path: string, name: string): Promise<void> {
  let answer: Response;
  try {
    answer = await fetch(`/school-api${path}`, { credentials: "same-origin", headers: standIn.get() ? { "X-Stand-In": standIn.get() } : {} });
  } catch {
    throw new Refused(0, { say: "There is no connection.", do: "", code: "no_line" });
  }
  if (!answer.ok) throw new Refused(answer.status, await answer.json().catch(() => ({ say: `The service answers ${answer.status}.`, do: "", code: "mistake" })));
  const address = URL.createObjectURL(await answer.blob());
  const a = Object.assign(document.createElement("a"), { href: address, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(address), 2000);
}

/** One call of the interface, as another program makes it: only with the key, without the sign-in of this page. The key is kept nowhere. */
export async function tryCall(path: string, key: string): Promise<{ status: number; body: string }> {
  try {
    const answer = await fetch(`/school-api/links/v1/${path.startsWith("/") ? path.slice(1) : path}`, { credentials: "omit", headers: { Authorization: `Bearer ${key.trim()}` } });
    const type = answer.headers.get("content-type") ?? "";
    const body = type.includes("json") ? JSON.stringify(await answer.json(), null, 2) : `${type} · ${(await answer.blob()).size} bytes`;
    return { status: answer.status, body };
  } catch {
    return { status: 0, body: "" };
  }
}
