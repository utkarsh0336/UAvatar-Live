/** The rules of a release and the state of the whole prototype. No page decides by itself what is allowed: it asks `why` here. All names and numbers are made up. */
import { SEED, TESTS, type Row } from "./data/seed.ts";
import { contentPrint as print } from "./print.ts";
export { TESTS, type Row };

export type PanelId = "admin" | "dev" | "quality" | "live";
export type Mod = "sales" | "education" | "training";
export type Status = "Draft" | "In Development" | "Submitted" | "Under Review" | "Changes Requested" | "Approved" | "Ready for Release" | "Live" | "Retired" | "Rolled Back";
export type Part = "Voice" | "Knowledge" | "Behaviour" | "Appearance";
export type GateId = "visual" | "voice" | "knowledge" | "functional" | "performance" | "security";
/** Where a result comes from. A stand-in never proves a live gate. */
export type Source = "Stand-in" | "Simulated" | "GPU run" | "Microphone" | "Live users" | "Reviewer";
export interface Result { state: "pass" | "fail"; value: string; source: Source; by: string; at: string }
export interface Step { at: string; panel: PanelId; who: string; text: string; fp: string; kind?: "ok" | "bad" }
export interface Release {
  id: string; avatar: string; part: Part; version: string; mod: Mod; title: string; changes: string[]; status: Status;
  /** The fingerprint of exactly this content. Every decision names it; another content has another one. */
  fp: string; author: string; created: string; base?: string; evidence: string[]; results: Record<string, Result>;
  certified?: { fp: string; who: string; at: string }; released?: { fp: string; who: string; at: string };
  /** Share of the calls that get it: -1 not published, 0 staging, then 10, 50, 100. */
  share: number; steps: Step[]; demo?: boolean;
}
export interface Person { id: string; name: string; role: string; can: string[]; pages?: string[]; note: string }
export interface Say { n: number; text: string; kind: "ok" | "bad" | "info" }
export interface State { releases: Release[]; rows: Record<string, Row[]>; me: Partial<Record<PanelId, string>>; clock: number; guide: boolean; seen: number; say?: Say }

export type Act =
  | { t: "sign"; panel: PanelId; person?: string } | { t: "guide"; on: boolean } | { t: "seen" } | { t: "say"; text: string; kind?: Say["kind"] } | { t: "reset" }
  | { t: "create"; avatar: string; part: Part; version: string; title: string; changes: string[]; base?: string; demo?: boolean }
  | { t: "change"; id: string; text: string } | { t: "start"; id: string } | { t: "submit"; id: string; evidence: string[] }
  | { t: "review"; id: string } | { t: "run"; id: string; gate?: GateId } | { t: "result"; id: string; test: string; state: "pass" | "fail"; note?: string }
  | { t: "certify"; id: string; verdict: "approve" | "changes" | "reject"; note: string }
  | { t: "release"; id: string; ok: boolean; note: string }
  | { t: "stage"; id: string } | { t: "rollback"; id: string; reason: string }
  | { t: "add"; panel: PanelId; col: string; row: Row; say: string } | { t: "patch"; panel: PanelId; col: string; id: string; row: Partial<Row>; say: string };

export const PEOPLE: Record<PanelId, Person[]> = {
  admin: [
    { id: "mira", name: "Mira Solberg", role: "Platform owner", can: ["edit", "gpu", "release", "users"], note: "Every page, every decision" },
    { id: "daniel", name: "Daniel Okafor", role: "Finance admin", can: ["gpu"], pages: ["dashboard", "organizations", "gpu", "approvals", "billing"], note: "GPU, budget and billing only" },
    { id: "hana", name: "Hana Ito", role: "Auditor", can: [], note: "Reads everything, changes nothing" },
  ],
  dev: [
    { id: "tomas", name: "Tomas Reyes", role: "Development lead", can: ["edit", "train", "submit"], note: "Builds, trains and submits" },
    { id: "ines", name: "Ines Duarte", role: "Voice and behaviour designer", can: ["edit"], note: "Edits, cannot train or submit" },
    { id: "kofi", name: "Kofi Mensah", role: "Knowledge editor", can: ["edit"], pages: ["dashboard", "workspace", "knowledge", "datasets", "playground", "versions"], note: "Knowledge pages only" },
  ],
  quality: [
    { id: "leila", name: "Leila Haddad", role: "Quality lead", can: ["test", "certify"], note: "Tests and certifies" },
    { id: "jonas", name: "Jonas Weber", role: "Test engineer", can: ["test"], note: "Tests, cannot certify" },
  ],
  live: [
    { id: "amara", name: "Amara Nwosu", role: "Operations lead", can: ["operate", "publish", "rollback"], note: "Publishes, rolls back, operates" },
    { id: "pavel", name: "Pavel Novak", role: "On-call operator", can: ["operate"], note: "Handles incidents, cannot publish" },
  ],
};
export const PANEL_NAME: Record<PanelId, string> = { admin: "Admin", dev: "Dev", quality: "Quality", live: "Live" };
export const MOD_NAME: Record<Mod, string> = { sales: "Sales", education: "Education", training: "Training" };
export const GATES: { id: GateId; name: string; page: string }[] = [
  { id: "visual", name: "Visual quality", page: "visual" }, { id: "voice", name: "Voice and behaviour", page: "voice" }, { id: "knowledge", name: "Knowledge accuracy", page: "knowledge" },
  { id: "functional", name: "Functional", page: "functional" }, { id: "performance", name: "Performance", page: "performance" }, { id: "security", name: "Security and privacy", page: "security" },
];

export const slug = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
/** The made-up clock of the prototype: it starts on 2 January 2027, 14:20 IST, and goes on four minutes with every action. */
export const at = (clock: number) => { const m = 14 * 60 + 20 + clock * 4, d = 2 + Math.floor(m / 1440); return `${d} Jan, ${String(Math.floor(m / 60) % 24).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; };

export const testsOf = (r: Release, gate?: GateId) => TESTS.filter((t) => (!gate || t.gate === gate) && (t.mod === "all" || t.mod === r.mod));
export type GateState = "open" | "part" | "fail" | "unproven" | "pass";
export function gateOf(r: Release, gate: GateId): { state: GateState; done: number; all: number } {
  const all = testsOf(r, gate), got = all.map((t) => [t, r.results[t.id]] as const).filter(([, x]) => x);
  const state: GateState = got.some(([, x]) => x!.state === "fail") ? "fail" : !got.length ? "open" : got.length < all.length ? "part" : got.some(([t, x]) => !t.proof.includes(x!.source)) ? "unproven" : "pass";
  return { state, done: got.filter(([t, x]) => x!.state === "pass" && t.proof.includes(x!.source)).length, all: all.length };
}
export const gatesPass = (r: Release) => GATES.every((g) => gateOf(r, g.id).state === "pass");

const person = (s: State, panel: PanelId) => PEOPLE[panel].find((p) => p.id === s.me[panel]);
export const me = (s: State, panel: PanelId): Person => person(s, panel) ?? PEOPLE[panel][0]!;
/** Why this person cannot do it, in one sentence; undefined when they can. */
export function no(s: State, panel: PanelId, right: string): string | undefined {
  const p = me(s, panel);
  if (p.can.includes(right)) return undefined;
  const who = PEOPLE[panel].find((x) => x.can.includes(right))!;
  return `Your role is ${p.role}. ${who.role} can do this.`;
}
const RIGHT: Partial<Record<Act["t"], [PanelId, string]>> = { create: ["dev", "edit"], change: ["dev", "edit"], start: ["dev", "edit"], submit: ["dev", "submit"], review: ["quality", "test"], run: ["quality", "test"], result: ["quality", "test"], certify: ["quality", "certify"], release: ["admin", "release"], stage: ["live", "publish"], rollback: ["live", "rollback"] };
const FROM: Partial<Record<Act["t"], Status[]>> = { change: ["Draft", "In Development"], start: ["Draft"], submit: ["Draft", "In Development"], review: ["Submitted"], run: ["Under Review"], result: ["Under Review"], certify: ["Under Review"], release: ["Approved"], stage: ["Ready for Release"], rollback: ["Live"] };

/** The version that goes live again when this one is taken back: the newest one of the same avatar and part that was approved and live before. */
export const before = (s: State, r: Release) => s.releases.filter((x) => x.id !== r.id && x.avatar === r.avatar && x.part === r.part && x.status === "Retired" && x.released).sort((a, b) => cmp(b.version, a.version))[0];
export const liveOf = (s: State, avatar: string, part?: Part) => s.releases.filter((r) => r.avatar === avatar && r.status === "Live" && (!part || r.part === part));
export const cmp = (a: string, b: string) => { const x = a.split(".").map(Number), y = b.split(".").map(Number); return x[0]! - y[0]! || x[1]! - y[1]! || x[2]! - y[2]!; };

/** Why an action on a release is not possible now. The same answer greys out the button and stops the action. */
export function why(s: State, a: Act): string | undefined {
  const need = RIGHT[a.t];
  const role = need && no(s, ...need);
  if (role) return role;
  if (!("id" in a) || a.t === "patch") return a.t === "create" && s.releases.some((r) => r.avatar === a.avatar && r.part === a.part && r.version === a.version) ? `${a.part} ${a.version} exists already.` : undefined;
  const r = s.releases.find((x) => x.id === a.id);
  if (!r) return "This version does not exist.";
  const from = FROM[a.t];
  if (from && !from.includes(r.status)) return `The version is “${r.status}”. This needs “${from.join("” or “")}”.`;
  if (a.t === "submit" && !a.evidence.length) return "Attach at least one piece of evidence.";
  if (a.t === "certify") {
    if (r.author === me(s, "quality").name) return "Nobody certifies their own work.";
    if (a.verdict === "approve" && !gatesPass(r)) return "All six gates have to pass with real evidence first.";
    if (a.verdict !== "approve" && !a.note.trim()) return "Write what has to change, so that Dev can act on it.";
  }
  if (a.t === "release") { if (r.certified?.fp !== r.fp) return "The certificate belongs to another fingerprint."; if (!a.ok && !a.note.trim()) return "Write a reason."; }
  if (a.t === "stage" && r.released?.fp !== r.fp) return "The release approval belongs to another fingerprint.";
  if (a.t === "rollback") { if (!before(s, r)) return "There is no earlier approved version to go back to."; if (!a.reason.trim()) return "Write a reason."; }
  return undefined;
}

export const SHARE = (n: number) => (n < 0 ? "Not published" : n === 0 ? "Staging" : `${n} % of calls`);
const AUTO: Record<string, [string, Source]> = { "VQ-01": ["Distance 0.31 (limit 0.40)", "GPU run"], "VQ-02": ["58 ms", "GPU run"], "VB-01": ["264 ms", "Microphone"], "VB-02": ["24 of 24 pauses", "Microphone"], "KA-01": ["60 of 60", "Simulated"], "KA-02": ["47 of 48", "Simulated"], "KA-03": ["30 of 30 refused", "Simulated"], "KA-04": ["0 leaks in 200 tries", "Simulated"], "FT-01": ["18 of 18 steps", "Simulated"], "FT-02": ["57 of 57 strokes", "Simulated"], "FT-03": ["3 sizes, no overflow", "Simulated"], "FT-05": ["412 of 412", "Simulated"], "PF-01": ["188 s", "GPU run"], "PF-02": ["1.9 s", "GPU run"], "PF-03": ["27 fps, lowest 25", "GPU run"], "PF-04": ["20 calls, no drop", "GPU run"], "SP-02": ["64 of 64", "Simulated"], "SP-03": ["Nothing kept", "Simulated"], "SP-04": ["50 of 50 refused", "Simulated"] };

const clone = (s: State): State => ({ ...s, releases: s.releases.slice(), rows: { ...s.rows } });
export const start = (): State => ({ ...structuredClone(SEED), me: {}, clock: 0, guide: true, seen: 0 }) as State;

export function reduce(old: State, a: Act): State {
  if (a.t === "reset") return { ...start(), me: old.me, say: { n: old.clock + 1e4, text: "The demo is back at its beginning.", kind: "info" } };
  const s = clone(old);
  const tell = (text: string, kind: Say["kind"] = "ok") => { s.say = { n: (old.say?.n ?? 0) + 1, text, kind }; };
  const stop = why(old, a);
  if (stop) { tell(stop, "bad"); return s; }
  const note = (panel: PanelId, what: string, text: string) => { s.rows.audit = [{ id: `a${s.clock}-${s.rows.audit!.length}`, at: at(s.clock), panel, who: me(s, panel).name, what, text, fresh: true }, ...s.rows.audit!]; };
  const edit = (id: string, panel: PanelId, patch: Partial<Release>, text: string, kind?: Step["kind"]) => {
    const i = s.releases.findIndex((r) => r.id === id), r = { ...s.releases[i]!, ...patch };
    r.steps = [...r.steps, { at: at(s.clock), panel, who: me(s, panel).name, text, fp: r.fp, kind }];
    s.releases[i] = r; note(panel, `${r.title}`, text); return r;
  };
  const get = (id: string) => s.releases.find((r) => r.id === id)!;
  if (!["sign", "guide", "seen", "say"].includes(a.t)) s.clock++;
  switch (a.t) {
    case "sign": s.me = { ...s.me, [a.panel]: a.person }; break;
    case "guide": s.guide = a.on; break;
    case "seen": s.seen = s.rows.audit!.length; break;
    case "say": tell(a.text, a.kind); break;
    case "create": {
      const author = me(s, "dev").name, mod = (s.rows.avatars!.find((x) => x.id === a.avatar)?.mods[0] ?? "sales") as Mod;
      const r: Release = { id: slug(`${a.avatar} ${a.part} ${a.version}`), avatar: a.avatar, part: a.part, version: a.version, mod, title: a.title, changes: a.changes, status: "In Development", fp: "", author, created: at(s.clock), base: a.base, evidence: [], results: {}, share: -1, steps: [], demo: a.demo };
      r.fp = print(r); r.steps = [{ at: at(s.clock), panel: "dev", who: author, text: "Version created", fp: r.fp }];
      s.releases = [r, ...s.releases]; note("dev", r.title, "Version created"); tell(`${r.title} is in development.`); break;
    }
    case "change": { const r = get(a.id), changes = [...r.changes, a.text]; edit(a.id, "dev", { changes, fp: print({ ...r, changes }), status: "In Development" }, `Changed: ${a.text}`); tell("Saved. The fingerprint is new."); break; }
    case "start": edit(a.id, "dev", { status: "In Development" }, "Development started"); tell("In development."); break;
    case "submit": edit(a.id, "dev", { status: "Submitted", evidence: a.evidence, results: {} }, `Frozen and submitted with ${a.evidence.length} attachments`); tell("Frozen and sent to Quality."); break;
    case "review": edit(a.id, "quality", { status: "Under Review" }, "Review started"); tell("The review is yours."); break;
    case "run": {
      const r = get(a.id), results = { ...r.results }; let n = 0;
      for (const t of testsOf(r, a.gate)) { const got = AUTO[t.id]; if (t.auto && got) { results[t.id] = { state: "pass", value: got[0], source: got[1], by: "Test runner", at: at(s.clock) }; n++; } }
      edit(a.id, "quality", { results }, `${n} automated tests run${a.gate ? ` (${GATES.find((g) => g.id === a.gate)!.name.toLowerCase()})` : ""}`); tell(`${n} simulated tests passed.`); break;
    }
    case "result": {
      const r = get(a.id), t = TESTS.find((x) => x.id === a.test)!, by = me(s, "quality").name;
      const r2 = edit(a.id, "quality", { results: { ...r.results, [a.test]: { state: a.state, value: a.note || (a.state === "pass" ? "Meets the expected result" : "Does not meet the expected result"), source: t.auto ? (AUTO[t.id]?.[1] ?? "Reviewer") : "Reviewer", by, at: at(s.clock) } } }, `${t.id} marked as ${a.state === "pass" ? "passed" : "failed"}`, a.state === "fail" ? "bad" : undefined);
      if (a.state === "fail") { s.rows.defects = [{ id: `D-${118 + s.rows.defects!.filter((d) => d.fresh).length}`, title: a.note || t.title, rel: a.id, test: t.id, gate: t.gate, mod: r2.mod, severity: "High", status: "Open", owner: r2.author, at: at(s.clock), steps: [], fresh: true }, ...s.rows.defects!]; tell(`Failed. Defect ${s.rows.defects[0]!.id} is open for Dev.`, "bad"); } else tell(`${t.id} passed.`);
      break;
    }
    case "certify": {
      const r = get(a.id), who = me(s, "quality").name;
      if (a.verdict === "approve") { edit(a.id, "quality", { status: "Approved", certified: { fp: r.fp, who, at: at(s.clock) } }, `Certified${a.note ? `: ${a.note}` : ""}`, "ok"); tell("Certified. Admin decides about the release."); }
      else if (a.verdict === "changes") { edit(a.id, "quality", { status: "Changes Requested" }, `Changes requested: ${a.note}`, "bad"); tell("Back to Dev with your note."); }
      else { edit(a.id, "quality", { status: "Retired" }, `Rejected and closed: ${a.note}`, "bad"); tell("Rejected. This version is closed for good."); }
      break;
    }
    case "release": {
      const r = get(a.id);
      if (a.ok) { edit(a.id, "admin", { status: "Ready for Release", released: { fp: r.fp, who: me(s, "admin").name, at: at(s.clock) } }, `Release approved${a.note ? `: ${a.note}` : ""}`, "ok"); tell("Approved. Live can publish it."); }
      else { edit(a.id, "admin", { status: "Changes Requested", certified: undefined }, `Release declined: ${a.note}`, "bad"); tell("Declined and back to Dev."); }
      break;
    }
    case "stage": {
      const r = get(a.id), share = ({ "-1": 0, 0: 10, 10: 50, 50: 100 } as Record<string, number>)[String(r.share)] ?? 100;
      if (share === 100) for (const x of liveOf(s, r.avatar, r.part)) edit(x.id, "live", { status: "Retired", share: -1 }, `Replaced by ${r.version}`);
      edit(a.id, "live", { share, status: share === 100 ? "Live" : r.status }, share === 0 ? "On staging" : share === 100 ? "Live for all calls" : `Live for ${share} % of calls`, share === 100 ? "ok" : undefined);
      tell(share === 100 ? `${r.title} is live.` : share === 0 ? "On staging. Nobody outside sees it." : `${share} % of new calls get it now.`); break;
    }
    case "rollback": {
      const r = get(a.id), old1 = before(s, r)!;
      edit(a.id, "live", { status: "Rolled Back", share: -1 }, `Rolled back to ${old1.version}: ${a.reason}`, "bad");
      edit(old1.id, "live", { status: "Live", share: 100 }, `Live again after the rollback of ${r.version}`, "ok"); tell(`${old1.title} is live again.`); break;
    }
    case "add": s.rows[a.col] = [{ ...a.row, fresh: true }, ...(s.rows[a.col] ?? [])]; note(a.panel, a.row.name ?? a.row.title ?? a.row.id, a.say); tell(a.say); break;
    case "patch": s.rows[a.col] = s.rows[a.col]!.map((x) => (x.id === a.id ? { ...x, ...a.row } : x)); { const x = s.rows[a.col]!.find((y) => y.id === a.id); note(a.panel, x?.name ?? x?.title ?? a.id, a.say); } tell(a.say); break;
  }
  return s;
}

/** The way of the newest demo version of Nancy's voice through the four panels, one sentence for each stop. */
export function nextStep(s: State): { n: number; of: 8; panel: PanelId; text: string; to: string } {
  const r = s.releases.find((x) => x.demo), v = r && `Nancy voice ${r.version}`, w = (n: number, panel: PanelId, text: string, to: string) => ({ n, of: 8 as const, panel, text, to });
  if (!r) return w(1, "dev", "Create Nancy voice 2.4.0", "dev-versions--new");
  switch (r.status) {
    case "Draft": case "In Development": return w(2, "dev", `Freeze ${v} and submit it`, `dev-submit--${r.id}`);
    case "Submitted": return w(3, "quality", `Start the review of ${v}`, `quality-queue--${r.id}`);
    case "Under Review": return gatesPass(r) ? w(5, "quality", `Certify ${v}`, `quality-certification--${r.id}`) : w(4, "quality", `Test ${v}: run the automated tests, judge the others`, `quality-queue--${r.id}`);
    case "Changes Requested": return w(1, "dev", `Quality wants changes: create the next version after ${r.version}`, `dev-versions--${r.id}`);
    case "Approved": return w(6, "admin", `Approve the release of ${v}`, `admin-approvals--${r.id}`);
    case "Ready for Release": return w(7, "live", `Publish ${v} step by step`, `live-deployments--${r.id}`);
    case "Live": return w(8, "live", `${v} is live. Watch it, or roll it back`, `live-rollback--${r.id}`);
    default: return w(8, "live", r.status === "Rolled Back" ? `Done: ${v} was rolled back` : "Done: this version is closed", "live-dashboard");
  }
}
