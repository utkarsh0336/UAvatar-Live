import { Refused, standIn } from "../../kit/api";

/** Module 11: what the pages of the links share. The calls stand in school/modules/links/api.py. */
export const SCOPES = ["classes.read", "students.read", "teachers.read", "oneroster.read", "students.write", "seats.write"] as const;
/** With these another program changes something here: the key then has a limit for each day. */
export const WRITES: readonly string[] = ["students.write", "seats.write"];
export type Scope = (typeof SCOPES)[number];
export const MOST_BYTES = 5 * 1024 * 1024; // takes_files(megabytes=5) of the import

export interface Key {
  id: string;
  name: string;
  prefix: string;
  scopes: Scope[];
  per_minute: number;
  writes_a_day: number;
  wrote_today: number;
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
  zone: string;
}
export interface MadeKey extends Key {
  key: string;
}
/** May other programs read this school: on; or why not: its licence has ended, its plan does not have it, or it is switched off. */
export type Interface = "on" | "ended" | "plan" | "off";
export interface Overview {
  interface: Interface;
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
  interface: Interface;
  keys_active: number;
  last_used_at: string | null;
  linked: boolean;
  zone: string;
}
export interface Lists {
  students: number;
  classes: number;
  years: number;
  current_year: string;
  linked: number;
  last_import: string | null;
  zone: string;
}
export interface Fault {
  where: string;
  row: number;
  column: string;
  code: string;
  value: string;
  say: string;
}
export type Counts = Record<"new" | "changed" | "back" | "moved" | "same" | "linked" | "classes" | "class_changes" | "years" | "not_in_file" | "others", number>;
export interface Named {
  uid: string;
  given: string;
  family: string;
}
/** Somebody or something in the school, or another row of the list, that a row may mean. */
export interface Choice {
  id: string; // the answer: a U Avatar ID, "=row:7" for another row, or one of the words of CHOICE_WORDS
  uid?: string;
  row?: number;
  given?: string;
  family?: string;
  name?: string; // of a class
  email?: string;
  classes?: string[];
  left?: boolean;
  sid?: string;
  aside?: ("id" | "email")[]; // what of the row is then not taken over
}
/** Answers to a question about the whole list or its school. */
export const CHOICE_WORDS = ["rows", "yes", "stay", "leave"];
export interface Question {
  key: string;
  of: "student" | "class" | "list" | "school";
  why:
    | "name" | "email" | "new_id" | "twice" | "order" | "id_name" | "id_email" | "id_stranger" // who is this student?
    | "class_id" | "other_school" | "slipped_ids" | "slipped_emails" | "slipped_names" | "names_exchanged" | "no_classes";
  row: number; // 0: the whole list
  choices: Choice[];
  other: boolean; // "new" is an answer too: somebody or something else
  n?: number; // how many rows or students a question about the whole list is about
  holder?: string; // who has the e-mail of the row
  answer: string; // "" while it is open, "new", or the id of a choice
  given?: string;
  family?: string;
  name?: string;
  email?: string;
  classes?: string[];
  sid?: string;
}
export type Answers = Record<string, string>;
export interface Preview {
  kind: "oneroster" | "excel";
  where: string;
  source: string;
  plan: string;
  ready: boolean;
  nothing: boolean;
  counts: Counts;
  new: (Named & { email: string; classes: string[]; sid: string })[];
  changed: (Named & { fields: { field: "given" | "family" | "email"; before: string; after: string }[] })[];
  back: Named[];
  moved: (Named & { leaves: string[]; joins: string[] })[];
  linked: (Named & { sid: string; was: string })[];
  classes: { name: string; grade: number; year_name: string }[];
  class_changes: { name: string; grade: number; before: { name: string; grade: number } }[];
  class_links: { name: string; sid: string }[];
  years: { name: string; starts: string; ends: string }[];
  year_links: { name: string; sid: string }[];
  school_link: string;
  absent: Named[];
  notes: { code: string; n: number; values: string[] }[];
  questions: Question[];
  open: number;
  faults: Fault[];
  more_faults: number;
  gone?: (Named & { kind: string })[];
  adults?: { kind: string; given: string; family: string; email: string }[];
  adults_changed?: (Named & { kind: string; fields: { field: string; before: string; after: string }[] })[];
  children?: { parent: string; child: string; on: boolean }[];
  teaching?: { teacher: string; class_name: string; subject_name: string; on: boolean }[];
  unclear?: { kind: string; name: string; why: "row" | "both" | "email" | "name" }[];
}
/** What another program answers to a look (crew.py): only in lists that come by themselves. */
export interface Run {
  at: string;
  how: "look" | "hand" | "night";
  state: "running" | "good" | "nothing" | "stopped" | "failed";
  code: string;
  counts: Record<string, number>;
}
export interface Source {
  connected: boolean;
  address: string;
  token_address: string;
  client_id: string;
  has_secret: boolean;
  org: string;
  staff: boolean;
  parents: boolean;
  marks_back: boolean;
  nightly: boolean;
  most_gone: number;
  practice: boolean;
  accepted_at: string | null;
  runs: Run[];
  can_practise: boolean;
  zone: string;
}
export interface Marks {
  waits: number;
  sent: number;
  failed: number;
  code: string;
}
export interface Lti {
  id: string;
  name: string;
  issuer: string;
  client_id: string;
  deployments: string[];
  auth_url: string;
  token_url: string;
  keys_url: string;
  trust_email: boolean;
  is_on: boolean;
  practice: boolean;
  ready: boolean;
  asked: string;
  places: number;
  ours: Record<"tool" | "login" | "launch" | "keys", string>;
}
export interface Account {
  provider: "google" | "microsoft";
  state: "account_needed" | "practice" | "ready";
  has_secret: boolean;
  uavatar: boolean;
  domain: string;
  tenant: string;
  client_id: string;
  sign_in: boolean;
  rosters: boolean;
  classes: boolean;
  saved_by_name: string;
  saved_at: string | null;
  zone: string;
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

export interface Tried {
  status: number; // 0: there is no connection
  body: string;
  code: string; // of a refusal, such as key_wrong
}
/** One call of the interface, as another program makes it: only with the key, without the sign-in of this page. The key is kept nowhere. */
export async function tryCall(path: string, key: string): Promise<Tried> {
  try {
    const answer = await fetch(`/school-api/links/v1/${path.startsWith("/") ? path.slice(1) : path}`, { credentials: "omit", headers: { Authorization: `Bearer ${key.trim()}` } });
    const type = answer.headers.get("content-type") ?? "";
    if (!type.includes("json")) return { status: answer.status, body: `${type} · ${(await answer.blob()).size} bytes`, code: "" };
    const said = await answer.json();
    return { status: answer.status, body: JSON.stringify(said, null, 2), code: answer.ok ? "" : String(said?.code ?? "") };
  } catch {
    return { status: 0, body: "", code: "no_line" };
  }
}

/** The calls of the interface. `:id` is the U Avatar ID of a class. */
export interface Described {
  id: string;
  path: string;
  scope: Scope;
  shape: string;
}
export const CALLS: Described[] = [
  { id: "school", path: "/school", scope: "classes.read", shape: '{\n  "id": "H-…",\n  "name": "Haifa Practice School",\n  "country": "IL",\n  "language": "he"\n}' },
  { id: "classes", path: "/classes", scope: "classes.read", shape: '[\n  { "id": "C-…", "name": "8A", "grade": 8, "year": "2026-2027", "students": 8 }\n]' },
  { id: "class", path: "/classes/:id", scope: "classes.read", shape: '{ "id": "C-…", "name": "8A", "grade": 8, "year": "2026-2027", "students": 8 }' },
  { id: "students", path: "/classes/:id/students", scope: "students.read", shape: '[\n  { "id": "S-…", "outside_id": "S-…", "given_name": "Noam", "family_name": "Peretz", "seat": "A1" }\n]' },
  { id: "teachers", path: "/classes/:id/teachers", scope: "teachers.read", shape: '[\n  { "id": "T-…", "name": "Dana Levi", "subject": "Mathematics" }\n]' },
  { id: "oneroster", path: "/oneroster", scope: "oneroster.read", shape: "manifest, academicSessions, orgs, courses, classes, users, roles, enrollments (CSV)" },
];

/** The one call that changes something (writes.py). */
export const PUT = { path: "/students/:id", ask: '{\n  "given_name": "Noam",\n  "family_name": "Peretz",\n  "email": "noam@school.example",\n  "classes": ["C-…"],\n  "active": true\n}', shape: '{ "id": "S-…", "outside_id": "4711", "changed": true, "state": "new" }' };
/** Why another program did not do it: its own words of a run, or the same words as on a page. */
export const whyKey = (code: string) => (["faults", "questions", "too_many_gone", "changed", "look_first", "mistake"].includes(code) ? `links.run.code.${code}` : `problem.far_${code}`);

/** Stands in an example while the page does not know a key: the service answers it with key_wrong, and it says itself what to do. */
export const NO_KEY = "PASTE-YOUR-KEY-HERE";
export const SHELLS = [
  { id: "powershell", label: "PowerShell" },
  { id: "cmd", label: "Windows cmd" },
  { id: "bash", label: "bash" },
  { id: "python", label: "Python" },
] as const;
export type Shell = (typeof SHELLS)[number]["id"];

/** One call in the words of a shell, ready to be copied as it stands. The zip becomes a file; everything else is shown. scripts/school/links.mjs runs each of them. */
export function example(shell: Shell, address: string, key: string, zip: boolean): string {
  const bearer = `Bearer ${key.trim() || NO_KEY}`, file = "OneRoster.zip";
  if (shell === "powershell") {
    const what = `-Uri "${address}" -Headers @{ Authorization = "${bearer}" }`;
    return zip ? `Invoke-WebRequest -UseBasicParsing ${what} -OutFile ${file}` : `Invoke-RestMethod ${what}`;
  }
  if (shell === "cmd") return `curl -sS -H "Authorization: ${bearer}" "${address}"${zip ? ` -o ${file}` : ""}`;
  if (shell === "bash") return `curl -sS -H 'Authorization: ${bearer}' '${address}'${zip ? ` -o ${file}` : ""}`;
  const ask = `call = urllib.request.Request("${address}", headers={"Authorization": "${bearer}"})`;
  return zip
    ? `import urllib.request\n${ask}\nopen("${file}", "wb").write(urllib.request.urlopen(call).read())`
    : `import json, sys, urllib.request\n${ask}\nanswer = json.load(urllib.request.urlopen(call))\nprint(json.dumps(answer, indent=2, ensure_ascii=sys.stdout.encoding.lower() != "utf-8"))`;
}
