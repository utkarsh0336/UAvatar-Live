import type { IconName } from "./kit/icons";
import type { PanelId, State } from "./model";

export interface PageDef { id: string; name: string; icon: IconName; subs?: [string, string][]; count?: (s: State) => number }
export interface PanelDef { id: PanelId; name: string; icon: IconName; does: string; not: string; groups: [string, PageDef[]][] }
const p = (id: string, name: string, icon: IconName, x: Partial<PageDef> = {}): PageDef => ({ id, name, icon, ...x });

export const PANELS: PanelDef[] = [
  { id: "admin", name: "Admin", icon: "shield", does: "Decides who and what may run: modules, organizations, access, models, money, releases.", not: "Does not build or publish", groups: [
    ["", [p("dashboard", "Dashboard", "home")]],
    ["Platform", [p("modules", "Modules", "grid", { subs: [["sales", "Sales"], ["education", "Education"], ["training", "Training"]] }), p("organizations", "Organizations", "org"), p("users", "Users & Access", "people"), p("avatars", "Avatar Catalogue", "avatar")]],
    ["Control", [p("models", "Models & Policies", "chip"), p("gpu", "GPU & Budget", "gauge"), p("approvals", "Approvals", "stamp", { count: (s) => s.releases.filter((r) => r.status === "Approved").length + s.rows.asks!.filter((x) => x.status === "Waiting").length + s.rows.datasets!.filter((x) => x.status === "Blocked").length })]],
    ["Business", [p("billing", "Plans & Billing", "card"), p("audit", "Audit & Settings", "list")]] ] },
  { id: "dev", name: "Dev", icon: "tool", does: "Creates avatars, trains them, and prepares one exact version for the review.", not: "Cannot publish to live calls", groups: [
    ["", [p("dashboard", "Dashboard", "home"), p("workspace", "Module Workspace", "grid")]],
    ["Create", [p("studio", "Avatar Studio", "avatar"), p("knowledge", "Knowledge Base", "book"), p("datasets", "Dataset & Consent", "folder"), p("behaviour", "Behaviour Studio", "hand"), p("voice", "Voice Studio", "wave")]],
    ["Run", [p("engine", "AI Engine", "chip"), p("jobs", "Training Jobs", "bolt", { count: (s) => s.rows.jobs!.filter((j) => j.status === "Running").length }), p("playground", "Playground", "chat")]],
    ["Release", [p("versions", "Versions & Builds", "branch"), p("submit", "Submit for QA", "send", { count: (s) => s.releases.filter((r) => r.status === "Changes Requested").length })]] ] },
  { id: "quality", name: "Quality", icon: "medal", does: "Tests the submitted version on its own and signs for exactly that one.", not: "Changes nothing in the version", groups: [
    ["", [p("dashboard", "Dashboard", "home"), p("queue", "Review Queue", "inbox", { count: (s) => s.releases.filter((r) => ["Submitted", "Under Review"].includes(r.status)).length }), p("tests", "Test Library", "list")]],
    ["Gates", [p("visual", "Visual Quality", "eye"), p("voice", "Voice & Behaviour", "wave"), p("knowledge", "Knowledge Accuracy", "book"), p("functional", "Functional Testing", "checks"), p("performance", "Performance", "gauge"), p("security", "Security & Privacy", "shield")]],
    ["Decision", [p("defects", "Defects & Retests", "bug", { count: (s) => s.rows.defects!.filter((d) => d.status !== "Resolved").length }), p("certification", "Release Certification", "medal"), p("reports", "Reports", "doc")]] ] },
  { id: "live", name: "Live", icon: "live", does: "Publishes approved versions, watches the calls, and goes back when something is wrong.", not: "Cannot change models or training", groups: [
    ["", [p("dashboard", "Dashboard", "home"), p("avatars", "Live Avatars", "avatar"), p("sessions", "Active Sessions", "phone", { count: (s) => s.rows.sessions!.length })]],
    ["Run", [p("deployments", "Deployments", "rocket", { count: (s) => s.releases.filter((r) => r.status === "Ready for Release").length }), p("infrastructure", "Infrastructure", "server"), p("performance", "Performance", "gauge"), p("usage", "Usage & Capacity", "users")]],
    ["Respond", [p("incidents", "Incidents & Alerts", "bell", { count: (s) => s.rows.incidents!.filter((i) => i.status !== "Resolved").length }), p("feedback", "Feedback & Support", "chat"), p("rollback", "Rollback & Recovery", "undo"), p("logs", "Logs & Reports", "doc")]] ] },
];
export const pagesOf = (id: PanelId) => PANELS.find((x) => x.id === id)!.groups.flatMap(([, list]) => list);
