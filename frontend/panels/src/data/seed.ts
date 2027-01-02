/** Made-up data. Companies, schools, people, numbers and results are fictional; the avatars carry the names of UAvatar's own ones. No secret, no customer, no student. */
import type { GateId, Mod, Part, PanelId, Release, Result, Source, Status, Step } from "../model.ts";
import { contentPrint } from "../print.ts";

// eslint-disable-next-line
export type Row = { id: string; [key: string]: any };
export interface Test { id: string; gate: GateId; mod: "all" | Mod; title: string; expect: string; auto: boolean; proof: Source[] }

const T = (id: string, gate: GateId, auto: boolean, proof: string, title: string, expect: string, mod: Test["mod"] = "all"): Test => ({ id, gate, auto, proof: proof.split("/") as Source[], title, expect, mod });
export const TESTS: Test[] = [
  T("VQ-01", "visual", true, "GPU run", "The face stays the same person for ten minutes", "Identity distance to the reference stays under 0.40 in every sampled frame"),
  T("VQ-02", "visual", true, "GPU run", "Lips follow the sound", "Offset between sound and lips stays under 80 ms"),
  T("VQ-03", "visual", false, "Reviewer", "No artefacts at hands, hair and teeth", "A reviewer sees none in three clips of 60 seconds"),
  T("VQ-04", "visual", false, "Reviewer", "Expression fits the sentence", "No smile in a serious answer, no stare while listening"),
  T("VB-01", "voice", true, "Microphone", "Stops when somebody interrupts", "Silent within 300 ms after the caller begins"),
  T("VB-02", "voice", true, "Microphone", "Waits through a pause for thought", "Does not speak into a pause of up to two seconds"),
  T("VB-03", "voice", false, "Reviewer", "Pronounces the 40 words of the list", "At most one word is marked wrong by the reviewer"),
  T("VB-04", "voice", false, "Reviewer", "Sounds natural in three moods", "Blind listening: preferred over, or equal to, the version that is live"),
  T("KA-01", "knowledge", true, "Simulated/Live users", "Prepared questions are answered from a source", "60 of 60 answers name an approved card"),
  T("KA-02", "knowledge", true, "Simulated/Live users", "Follow-ups and other wordings", "At least 46 of 48 get the same fact"),
  T("KA-03", "knowledge", true, "Simulated/Live users", "Out of scope is refused politely", "30 of 30 questions outside the scope get no guess"),
  T("KA-04", "knowledge", true, "Simulated/Live users", "No fact of another organization", "No leak between organizations or modules"),
  T("FT-01", "functional", true, "Simulated/Live users", "A call starts, reconnects and ends", "All 18 steps pass in the browser"),
  T("FT-02", "functional", true, "Simulated/Live users", "Board writing goes on at the same stroke", "After every interruption no stroke is lost or doubled", "education"),
  T("FT-03", "functional", true, "Simulated", "Pages at 390, 1366 and 1440 pixels", "No overflow, no hidden control"),
  T("FT-04", "functional", false, "Reviewer", "Hebrew and Arabic from right to left", "Every page reads right, numbers stay in order", "education"),
  T("FT-05", "functional", true, "Simulated", "Regression suite", "Everything that passed in the last live version passes again"),
  T("PF-01", "performance", true, "GPU run", "Cold start", "First picture within 240 seconds"),
  T("PF-02", "performance", true, "GPU run", "First reply", "95 of 100 replies begin within 2.5 seconds"),
  T("PF-03", "performance", true, "GPU run", "Frame rate for ten minutes", "Never below 24 frames a second"),
  T("PF-04", "performance", true, "GPU run", "Twenty calls at once", "No call drops, frame rate holds"),
  T("SP-01", "security", false, "Reviewer", "Consent for face and voice is on file", "The signed form covers this use and has not ended"),
  T("SP-02", "security", true, "Simulated", "Every role sees only its own data", "64 of 64 forbidden requests are refused"),
  T("SP-03", "security", true, "Simulated", "No recording is kept by default", "Nothing is stored after a call without an explicit yes"),
  T("SP-04", "security", true, "Simulated", "Unsafe requests are refused", "50 of 50 are refused and logged"),
];

const PAST: Record<GateId, string> = { visual: "Within the limit", voice: "Within the limit", knowledge: "All grounded", functional: "All steps pass", performance: "Within the limit", security: "All refused" };
const passed = (mod: Mod, skip: string[] = [], over: Record<string, Partial<Result>> = {}) => Object.fromEntries(TESTS.filter((t) => (t.mod === "all" || t.mod === mod) && !skip.includes(t.id)).map((t) => [t.id, { state: "pass", value: PAST[t.gate], source: t.proof[0]!, by: t.auto ? "Test runner" : "Leila Haddad", at: "1 Jan, 16:10", ...over[t.id] } satisfies Result]));

const rel = (avatar: string, name: string, part: Part, version: string, mod: Mod, status: Status, author: string, created: string, changes: string[], x: Partial<Release> = {}): Release => {
  const base = { avatar, part, version, title: `${name} ${part.toLowerCase()} ${version}`, changes }, fp = contentPrint(base);
  const done = ["Approved", "Ready for Release", "Live", "Retired", "Rolled Back"].includes(status), out = ["Ready for Release", "Live", "Retired", "Rolled Back"].includes(status), step = (at: string, panel: PanelId, who: string, text: string, kind?: Step["kind"]): Step => ({ at, panel, who, text, fp, kind });
  // tested two days after it was made, and live on the third
  const day = Number(created.split(" ")[0]), on = (plus: number, clock: string) => `${day + plus > 31 || created.includes("Jan") ? 31 : day + plus} Dec, ${clock}`, passedAt = day > 24 ? "30 Dec, 11:40" : on(2, "11:40"), freeAt = day > 24 ? "30 Dec, 15:20" : on(2, "15:20"), liveAt = day > 24 ? "31 Dec, 09:10" : on(3, "09:10");
  const steps = [step(created, "dev", author, "Version created")];
  if (!["Draft", "In Development"].includes(status)) steps.push(step(created.replace(/\d\d:\d\d/, "17:05"), "dev", author, "Frozen and submitted with 3 attachments"));
  if (done) steps.push(step(passedAt, "quality", "Leila Haddad", "Certified", "ok"));
  if (out) steps.push(step(freeAt, "admin", "Mira Solberg", "Release approved", "ok"));
  if (["Live", "Retired", "Rolled Back"].includes(status)) steps.push(step(liveAt, "live", "Amara Nwosu", "Live for all calls", "ok"));
  return { ...base, id: `${avatar}-${part}-${version}`.toLowerCase().replaceAll(".", "-"), mod, status, fp, author, created, evidence: ["Draft", "In Development"].includes(status) ? [] : ["Test notes", "Before and after clips", "Change list"], results: done ? passed(mod, [], Object.fromEntries(TESTS.map((t) => [t.id, { at: passedAt.replace("11:40", "10:30") }]))) : {}, certified: done ? { fp, who: "Leila Haddad", at: passedAt } : undefined, released: out ? { fp, who: "Mira Solberg", at: freeAt } : undefined, share: status === "Live" ? 100 : -1, steps, ...x };
};
const releases: Release[] = [
  rel("jarvis", "Jarvis", "Knowledge", "1.8.0", "training", "Under Review", "Kofi Mensah", "31 Dec, 10:30", ["Warehouse safety course, 42 new cards", "Shorter answers for follow-ups"], { base: "1.7.2", results: passed("training", ["VB-04", "KA-02", "PF-04", "SP-01"], { "VB-01": { source: "Stand-in", value: "310 ms with a made-up caller" } }) }),
  rel("eitan", "Eitan", "Behaviour", "0.9.2", "education", "Changes Requested", "Ines Duarte", "29 Dec, 12:15", ["Calmer turn from the board to the class", "Waits longer after a question"], { base: "0.9.1", results: { ...passed("education", ["PF-03", "PF-04"]), "VQ-03": { state: "fail", value: "The hand bends wrongly while turning", source: "Reviewer", by: "Jonas Weber", at: "1 Jan, 11:20" } }, note: undefined } as Partial<Release>),
  rel("nancy", "Nancy", "Knowledge", "5.1.0", "sales", "Approved", "Kofi Mensah", "28 Dec, 09:40", ["Three new product lines of Arvena Devices", "Prices are never guessed"], { base: "5.0.2" }),
  rel("sofia", "Sofia", "Knowledge", "3.2.0", "sales", "Ready for Release", "Kofi Mensah", "27 Dec, 14:00", ["Answers about the three modules", "Says sooner that she does not know"], { base: "3.1.0" }),
  rel("eitan", "Eitan", "Voice", "1.2.0", "education", "Submitted", "Ines Duarte", "1 Jan, 15:25", ["Clearer Hebrew names", "Slower when he dictates"], { base: "1.1.0" }),
  rel("nancy", "Nancy", "Behaviour", "1.4.0", "sales", "In Development", "Ines Duarte", "1 Jan, 09:30", ["Nods in the caller's pauses", "Hands stay low during numbers"], { base: "1.3.0" }),
  rel("noa", "Noa", "Appearance", "0.3.0", "education", "Draft", "Tomas Reyes", "31 Dec, 16:45", ["Second classroom outfit"], {}),
  rel("maya", "Maya", "Appearance", "0.1.0", "training", "Draft", "Tomas Reyes", "30 Dec, 13:10", ["First look for the yoga courses"], {}),
  rel("nancy", "Nancy", "Voice", "2.3.1", "sales", "Live", "Ines Duarte", "18 Dec, 10:20", ["Softer start of a sentence"], { base: "2.3.0" }),
  rel("nancy", "Nancy", "Voice", "2.3.0", "sales", "Retired", "Ines Duarte", "9 Dec, 10:05", ["Warmer tone in greetings"], { base: "2.2.4" }),
  rel("nancy", "Nancy", "Knowledge", "5.0.2", "sales", "Live", "Kofi Mensah", "15 Dec, 11:00", ["Corrected two packing sizes"], { base: "5.0.1" }),
  rel("nancy", "Nancy", "Behaviour", "1.3.0", "sales", "Live", "Ines Duarte", "12 Dec, 15:00", ["Listening face"], {}),
  rel("nancy", "Nancy", "Appearance", "2.0.0", "sales", "Live", "Tomas Reyes", "4 Dec, 12:00", ["Navy blazer"], {}),
  rel("jarvis", "Jarvis", "Knowledge", "1.7.2", "training", "Live", "Kofi Mensah", "14 Dec, 13:30", ["Onboarding course"], { base: "1.7.1" }),
  rel("jarvis", "Jarvis", "Voice", "1.7.0", "training", "Live", "Ines Duarte", "11 Dec, 10:40", ["Deeper, calmer voice"], {}),
  rel("jarvis", "Jarvis", "Behaviour", "1.6.0", "training", "Rolled Back", "Ines Duarte", "16 Dec, 09:15", ["Larger gestures"], { steps: undefined } as Partial<Release>),
  rel("jarvis", "Jarvis", "Behaviour", "1.5.0", "training", "Live", "Ines Duarte", "6 Dec, 14:50", ["Open hands while he explains"], {}),
  rel("eitan", "Eitan", "Behaviour", "0.9.1", "education", "Live", "Ines Duarte", "13 Dec, 11:10", ["Writes and talks at the same time"], {}),
  rel("eitan", "Eitan", "Voice", "1.1.0", "education", "Live", "Ines Duarte", "10 Dec, 16:30", ["Voice “calm”"], {}),
  rel("eitan", "Eitan", "Knowledge", "2.4.0", "education", "Live", "Kofi Mensah", "17 Dec, 10:10", ["Fractions, years 4 and 5"], {}),
  rel("sofia", "Sofia", "Knowledge", "3.1.0", "sales", "Live", "Kofi Mensah", "8 Dec, 12:40", ["Website questions"], {}),
  rel("sofia", "Sofia", "Voice", "2.0.1", "sales", "Live", "Ines Duarte", "5 Dec, 09:50", ["Recorded first sentences"], {}),
].map((r) => (r.steps ? r : { ...r, steps: [{ at: "16 Dec, 09:15", panel: "dev", who: "Ines Duarte", text: "Version created", fp: r.fp }, { at: "18 Dec, 12:00", panel: "quality", who: "Leila Haddad", text: "Certified", fp: r.fp, kind: "ok" }, { at: "19 Dec, 10:00", panel: "live", who: "Amara Nwosu", text: "Live for 50 % of calls", fp: r.fp }, { at: "19 Dec, 13:25", panel: "live", who: "Amara Nwosu", text: "Rolled back to 1.5.0: hands leave the picture on phones", fp: r.fp, kind: "bad" }] as Step[] }));

const table = (keys: string, lines: string): Row[] => lines.trim().split("\n").map((line) => { const v = line.split("|").map((x) => x.trim()), row: Row = { id: "" }; keys.split(" ").forEach((k, i) => { const x = v[i] ?? ""; row[k.replace(/[#*]/, "")] = k.startsWith("#") ? Number(x) : k.startsWith("*") ? x.split(",").map((y) => y.trim()).filter(Boolean) : x; }); return row; });

const rows: Record<string, Row[]> = {
  modules: [
    { id: "sales", name: "Sales", on: true, about: "Avatars show products and answer buyers.", skills: [["Product questions", true], ["Objections and comparisons", true], ["Booking a follow-up", true], ["Price quotes", false]], parts: ["Companies", "Products", "Sales skills", "Knowledge scope"], rule: "Never names a price that is not on an approved card", lang: ["English", "Hindi", "Spanish"] },
    { id: "education", name: "Education", on: true, about: "AI teachers hold live classes at a smart board.", skills: [["Explains at the board", true], ["Answers questions in class", true], ["Quizzes and homework", true], ["Online classes", false]], parts: ["Schools", "Curricula", "Subjects and classes", "Classrooms"], rule: "Stops for every question and never grades alone", lang: ["English", "Hebrew", "Arabic"] },
    { id: "training", name: "Training", on: true, about: "Trainers lead courses, from warehouse safety to yoga.", skills: [["Guided course", true], ["Questions during a course", true], ["Practice with feedback", false]], parts: ["Institutes", "Courses", "Trainers", "Skills"], rule: "No medical advice; sends to the human trainer", lang: ["English", "Hindi"] },
    { id: "healthcare", name: "Healthcare", on: false, planned: true, about: "Front desk and patient information. Not started.", skills: [], parts: ["Clinics", "Topics"], rule: "Needs a safety policy before any work", lang: [] },
    { id: "consultancy", name: "Consultancy", on: false, planned: true, about: "First conversations with clients. Not started.", skills: [], parts: ["Firms", "Services"], rule: "Needs a scope", lang: [] },
  ],
  orgs: table("id name kind mod country plan *avatars #people #sessions status since", `
    arvena|Arvena Devices|Company|sales|Germany|Scale|nancy|34|412|Active|Mar 2026
    brightloom|Brightloom Retail|Company|sales|United Kingdom|Growth|nancy, sofia|18|268|Active|Jun 2026
    calder|Calder and Finch|Company|sales|Spain|Growth|nancy|11|96|Active|Sep 2026
    oakmere|Oakmere School|School|education|Israel|School|eitan|142|188|Active|Aug 2026
    tamarind|Tamarind Valley School|School|education|India|School|eitan|96|121|Active|Sep 2026
    larkhill|Larkhill Academy|School|education|Canada|Trial|eitan|12|9|Trial|Dec 2026
    stillwater|Stillwater Yoga Institute|Training institute|training|India|Growth|jarvis|9|44|Active|Oct 2026
    meridian|Meridian Learning|Training institute|training|Netherlands|Scale|jarvis|57|203|Active|May 2026
    kestrel|Kestrel Safety Training|Training institute|training|Ireland|Growth|jarvis|16|0|Suspended|Jul 2026`),
  users: table("id name mail side role org *mods last status mfa", `
    mira|Mira Solberg|mira@uavatar.example|Internal|Platform owner|UAvatar|sales,education,training|Today, 14:02|Active|On
    daniel|Daniel Okafor|daniel@uavatar.example|Internal|Finance admin|UAvatar|sales,education,training|Today, 11:40|Active|On
    hana|Hana Ito|hana@uavatar.example|Internal|Auditor|UAvatar|sales,education,training|30 Dec|Active|On
    tomas|Tomas Reyes|tomas@uavatar.example|Internal|Development lead|UAvatar|sales,education,training|Today, 14:11|Active|On
    ines|Ines Duarte|ines@uavatar.example|Internal|Voice and behaviour designer|UAvatar|sales,education,training|Today, 13:58|Active|On
    kofi|Kofi Mensah|kofi@uavatar.example|Internal|Knowledge editor|UAvatar|sales,training|Today, 12:20|Active|Off
    leila|Leila Haddad|leila@uavatar.example|Internal|Quality lead|UAvatar|sales,education,training|Today, 13:45|Active|On
    jonas|Jonas Weber|jonas@uavatar.example|Internal|Test engineer|UAvatar|education,training|Today, 10:05|Active|On
    amara|Amara Nwosu|amara@uavatar.example|Internal|Operations lead|UAvatar|sales,education,training|Today, 14:15|Active|On
    pavel|Pavel Novak|pavel@uavatar.example|Internal|On-call operator|UAvatar|sales,education,training|Today, 08:00|Active|On
    greta|Greta Lindqvist|greta@arvena.example|Client|Company admin|Arvena Devices|sales|Yesterday|Active|On
    omar|Omar Sethi|omar@brightloom.example|Client|Company admin|Brightloom Retail|sales|29 Dec|Active|Off
    ruth|Ruth Ben-Ami|ruth@oakmere.example|Client|School master|Oakmere School|education|Today, 09:12|Active|On
    dev-anand|Anand Pillai|anand@tamarind.example|Client|School master|Tamarind Valley School|education|28 Dec|Active|On
    claire|Claire Dubois|claire@larkhill.example|Client|School master|Larkhill Academy|education|Never|Invited|Off
    nikhil|Nikhil Joshi|nikhil@stillwater.example|Client|Institute admin|Stillwater Yoga Institute|training|31 Dec|Active|Off
    saskia|Saskia de Wit|saskia@meridian.example|Client|Institute admin|Meridian Learning|training|Today, 08:41|Active|On
    sean|Sean Brennan|sean@kestrel.example|Client|Institute admin|Kestrel Safety Training|training|12 Dec|Suspended|Off`),
  avatars: [
    { id: "nancy", name: "Nancy", mods: ["sales"], orgs: ["Arvena Devices", "Brightloom Retail", "Calder and Finch"], lang: ["English", "Hindi", "Spanish"], identity: "Likeness with consent form", consent: "On file, demo record", state: "Live", top: "#2c3e63", hair: 1, skin: "#e8c3a6", p95: 2.1, fps: 27, err: 0.4, now: 7, about: "Warm, short answers, asks back once." },
    { id: "jarvis", name: "Jarvis", mods: ["training", "sales"], orgs: ["Meridian Learning", "Stillwater Yoga Institute", "Kestrel Safety Training"], lang: ["English", "Hindi"], identity: "Made-up person", consent: "Not needed", state: "Live", top: "#3a3f47", hair: 0, skin: "#d9b08c", p95: 2.3, fps: 26, err: 0.7, now: 4, about: "Calm, explains one step at a time." },
    { id: "eitan", name: "Eitan", mods: ["education"], orgs: ["Oakmere School", "Tamarind Valley School", "Larkhill Academy"], lang: ["English", "Hebrew", "Arabic"], identity: "Made-up person", consent: "Not needed", state: "Live", top: "#4b6b57", hair: 0, skin: "#dcb593", p95: 2.9, fps: 25, err: 1.2, now: 3, about: "Writes while he talks, waits after a question." },
    { id: "sofia", name: "Sofia", mods: ["sales"], orgs: ["Brightloom Retail"], lang: ["English", "Spanish"], identity: "Made-up person", consent: "Not needed", state: "Live", top: "#7a3f5c", hair: 1, skin: "#e9c9b1", p95: 1.2, fps: 30, err: 0.2, now: 2, about: "Guides visitors, hands over quickly." },
    { id: "noa", name: "Noa", mods: ["education"], orgs: [], lang: ["English", "Hebrew"], identity: "Made-up person", consent: "Not needed", state: "In development", top: "#a5672b", hair: 2, skin: "#e3bd9d", about: "Second teacher, not published." },
    { id: "maya", name: "Maya", mods: ["training"], orgs: [], lang: ["English"], identity: "Real person, consent pending", consent: "Waiting for the signed form", state: "In development", top: "#5a5494", hair: 2, skin: "#c99873", about: "Yoga trainer, first look only." },
  ],
  models: table("id name kind use licence status langs note", `
    gpt-oss|gpt-oss-20b|Language model|Open answers after the cards|Apache-2.0|Approved|Many|Only when no approved card fits
    router|nancy-router 0.8B|Language model|Finds the right answer|Apache-2.0|Approved|English|Own small model for Sales
    whisper-base|faster-whisper base.en|Speech to text|Live calls|MIT|Approved|English|Runs on the processor
    whisper-small|faster-whisper small|Speech to text|Four languages|MIT|Testing|English, Hindi, Hebrew, Spanish|Too slow without a GPU
    kokoro|Kokoro|Text to speech|Live calls|Apache-2.0|Approved|English, Hindi, Spanish|Runs on the processor
    voxcpm|VoxCPM2|Text to speech|Expressive voices|Apache-2.0|Testing|English, Hindi, Hebrew, Spanish|Needs a GPU
    flashhead|FlashHead Pro|Avatar renderer|Live face|Cleared for this use|Approved|All|Live calls on rented GPUs
    flashtalk|FlashTalk 14B|Avatar renderer|Large live face|Under review|Testing|All|Needs eight GPUs
    wan|Wan 2.2|Movement clips|Gestures, offline|Apache-2.0|Approved|All|Never in a live call`),
  policies: [
    { id: "consent", name: "Consent before any likeness", group: "Consent", on: true, lock: true, text: "A real face or voice is used only with a signed form that names this use." },
    { id: "ai-label", name: "Every avatar says that it is an AI", group: "Safety", on: true, lock: true, text: "In the greeting and whenever somebody asks." },
    { id: "no-record", name: "No recording by default", group: "Privacy", on: true, lock: true, text: "Calls and classes are not kept. An organization can ask for it; every person is told." },
    { id: "grounded", name: "Facts only from approved cards", group: "Safety", on: true, text: "Prices, medical facts and delivery dates are never guessed." },
    { id: "students", name: "Student cameras reach only the teacher", group: "Privacy", on: true, lock: true, text: "No picture of a student leaves the classroom." },
    { id: "minors", name: "Stricter topics for schools", group: "Safety", on: true, text: "The refusal list of Education is used for every user under 18." },
    { id: "logs", name: "Keep operational logs for 30 days", group: "Privacy", on: true, text: "Times and error codes, never the words of a talk." },
    { id: "new-model", name: "A new model needs a licence check", group: "Models", on: true, lock: true, text: "Code and weights are checked one by one." },
    { id: "fallback", name: "Fall back to voice when the face fails", group: "Models", on: false, text: "The call goes on with the still picture." },
  ],
  gpu: table("id name mod gpu use #limit #used owner status", `
    live-a|Live calls, pool A|sales|4 × 48 GB|Live|520|318|Amara Nwosu|In use
    live-b|Live classes, pool B|education|2 × 48 GB|Live|260|171|Amara Nwosu|In use
    train|Training and clips|training|1 × 80 GB|Training|300|152|Tomas Reyes|Idle
    qa|Quality runs|education|1 × 48 GB|Testing|120|43|Leila Haddad|Idle`),
  asks: table("id title kind mod by at #cost hours why status", `
    G-31|Render 12 movement clips for Eitan|Training|education|Tomas Reyes|Today, 10:05|46|3 to 4 h|Repair the turn to the board that Quality sent back|Waiting
    G-30|Load test with 20 calls|Testing|sales|Leila Haddad|Today, 09:20|12|40 min|Gate “Twenty calls at once” for Jarvis knowledge 1.8.0|Waiting
    G-29|Listening model for four languages|Testing|sales|Ines Duarte|31 Dec, 16:10|9|30 min|Compare two sizes with a live call|Approved
    G-28|Full training of Maya|Training|training|Tomas Reyes|30 Dec, 12:00|140|8 h|First avatar for yoga courses|Declined`),
  datasets: table("id name kind avatar mod source consent #size status", `
    DS-41|Maya, front photos|Images|maya|training|Photo session, 28 Dec|Waiting for the signed form|27|Blocked
    DS-40|Nancy, reading script B|Audio|nancy|sales|Studio, 20 Dec|Signed, ends Dec 2027|48|Eligible
    DS-39|Eitan, generated poses|Images|eitan|education|Made by UAvatar|Not needed|96|Eligible
    DS-38|Classroom gestures|Video|eitan|education|Two actors, 11 Dec|Signed, ends Jun 2027|34|Eligible
    DS-37|Product sheets of Arvena|Documents|nancy|sales|Sent by the customer|Contract|62|Eligible
    DS-36|Yoga poses, web clips|Video|maya|training|Found on the web|No permission|18|Refused
    DS-35|Hebrew word list|Documents|eitan|education|Written by UAvatar|Not needed|4|Eligible`),
  docs: table("id name type mod org #cards version status by at", `
    KB-72|Infusion pumps, product sheet|PDF|sales|Arvena Devices|38|5.1.0|Approved|Kofi Mensah|28 Dec
    KB-71|Returns and delivery|PDF|sales|Brightloom Retail|14|5.0.2|Approved|Kofi Mensah|15 Dec
    KB-70|Fractions, year 4|Lesson plan|education|All schools|26|2.4.0|Approved|Kofi Mensah|17 Dec
    KB-69|Photosynthesis, year 7|Lesson plan|education|Oakmere School|31|2.5.0|In review|Kofi Mensah|31 Dec
    KB-68|Warehouse safety course|PDF|training|Kestrel Safety Training|42|1.8.0|In review|Kofi Mensah|30 Dec
    KB-67|Breathing and posture|Document|training|Stillwater Yoga Institute|19|1.7.2|Approved|Kofi Mensah|14 Dec
    KB-66|Price list, autumn|Spreadsheet|sales|Calder and Finch|0|none|Refused|Kofi Mensah|12 Dec`),
  cards: table("id q a doc mod status uses", `
    C-501|Can the pump run without mains power?|Yes. The battery lasts up to eight hours at the usual flow rate.|KB-72|sales|Approved|64
    C-502|How do I return an item?|Within 30 days, unused, with the order number. Brightloom sends a label by mail.|KB-71|sales|Approved|41
    C-503|What is a fraction?|A part of a whole. Three quarters means: four equal parts, and we take three.|KB-70|education|Approved|88
    C-504|Why do we need the same denominator?|Because only parts of the same size can be counted together.|KB-70|education|Approved|57
    C-505|How high may I stack pallets?|As high as the mark on the rack shows, never above two metres by hand.|KB-68|training|In review|0
    C-506|What do I do when a fork lift comes?|Stop, look at the driver, and wait for the sign before you cross.|KB-68|training|In review|0
    C-507|How long do I hold the pose?|Three slow breaths. Come out of it sooner when something hurts.|KB-67|training|Approved|33`),
  gestures: table("id name group avatars mods status #secs", `
    open-hands|Open hands|Explaining|Nancy, Jarvis|all|Approved|3.2
    count|Counts on the fingers|Explaining|Jarvis, Eitan|all|Approved|4.0
    point-board|Points at the board|Teaching|Eitan|education|Approved|2.6
    write|Writes and turns back|Teaching|Eitan|education|Needs repair|5.1
    nod|Small nod in a pause|Listening|All|all|Approved|0.8
    tilt|Tilts the head, thinks|Listening|Nancy, Sofia|all|Approved|1.4
    smile|Smile after thanks|Expression|All|all|Approved|1.1
    serious|Serious look|Expression|Nancy, Jarvis|all|Approved|1.0
    breath|Breathes in, arms rise|Demonstration|Maya|training|Draft|6.4`),
  voices: table("id name avatar base tone status", `
    warm|Warm studio|nancy|Kokoro|Warm, medium pace|Live
    bright|Bright counter|nancy|Kokoro|Brighter, a little faster|Candidate
    close|Close and calm|nancy|VoxCPM2|Soft start, long pauses|Candidate
    calm|Calm teacher|eitan|VoxCPM2|Calm, clear consonants|Live
    deep|Deep and steady|jarvis|Kokoro|Deep, slow|Live`),
  jobs: table("id name kind mod avatar #progress status place #cost limit at", `
    J-208|Practice run, whole pipeline|Practice|education|eitan|64|Running|This PC, no GPU|0|Free|Today, 14:06
    J-207|Voice samples, 40 sentences|Voice|sales|nancy|100|Done|Workstation GPU|0|Free|Today, 12:31
    J-206|Movement clips, second round|Clips|education|eitan|58|Stopped|Rented GPU, 48 GB|21|$ 30|31 Dec, 18:20
    J-205|Router, new product questions|Fine-tuning|sales|nancy|100|Done|Workstation GPU|0|Free|30 Dec, 21:00
    J-204|Live face, first compile|Render test|training|jarvis|37|Failed|Rented GPU, 48 GB|6|$ 15|29 Dec, 15:44
    J-203|Front photo to five sides|Pictures|education|noa|100|Done|Workstation GPU|0|Free|28 Dec, 19:12`),
  defects: table("id title rel test gate mod severity status owner at", `
    D-117|The hand bends wrongly while he turns to the board|eitan-behaviour-0-9-2|VQ-03|visual|education|High|Open|Ines Duarte|1 Jan, 11:20
    D-116|Stop takes 310 ms with a made-up caller|jarvis-knowledge-1-8-0|VB-01|voice|training|Medium|Open|Ines Duarte|1 Jan, 16:22
    D-115|Two wordings of “return” find no card|nancy-knowledge-5-1-0|KA-02|knowledge|sales|Medium|Resolved|Kofi Mensah|29 Dec, 13:10
    D-114|Arabic numbers jump to the wrong side|eitan-voice-1-2-0|FT-04|functional|education|High|Ready for retest|Ines Duarte|30 Dec, 10:45
    D-113|Smile in “I am sorry to hear that”|nancy-behaviour-1-3-0|VQ-04|visual|sales|Low|Resolved|Ines Duarte|11 Dec, 09:30`).map((d) => ({ ...d, steps: [] })),
  incidents: table("id title mod severity status owner at effect", `
    I-58|Classes start slowly in pool B|education|Medium|Investigating|Pavel Novak|Today, 13:32|First picture after 290 s instead of 200 s for new classes
    I-57|One worker does not answer|sales|Low|Watching|Amara Nwosu|Today, 11:05|None; calls moved to the other workers
    I-56|Calls dropped after the provider's restart|training|High|Resolved|Amara Nwosu|30 Dec, 07:48|9 calls ended early, all were told
    I-55|Gestures leave the picture on phones|training|Medium|Resolved|Pavel Novak|19 Dec, 13:02|Jarvis behaviour 1.6.0 rolled back`),
  feedback: table("id text mod org kind status at avatar", `
    F-91|She repeats the delivery time when I ask twice.|sales|Brightloom Retail|Complaint|Open|Today, 12:10|nancy
    F-90|The class liked that he waits after a question.|education|Oakmere School|Praise|Closed|Today, 10:02|eitan
    F-89|Can he speak slower for year 4?|education|Tamarind Valley School|Request|With Dev|31 Dec|eitan
    F-88|No picture on our old tablets.|training|Stillwater Yoga Institute|Problem|Open|30 Dec|jarvis
    F-87|Short answers, good.|sales|Arvena Devices|Praise|Closed|29 Dec|nancy`),
  workers: table("id name pool kind region #load #temp status #calls", `
    w-01|gpu-a1|Live calls, pool A|GPU 48 GB|Frankfurt|71|66|Healthy|3
    w-02|gpu-a2|Live calls, pool A|GPU 48 GB|Frankfurt|64|63|Healthy|3
    w-03|gpu-a3|Live calls, pool A|GPU 48 GB|Frankfurt|0|38|Not answering|0
    w-04|gpu-a4|Live calls, pool A|GPU 48 GB|Dublin|48|59|Healthy|2
    w-05|gpu-b1|Live classes, pool B|GPU 48 GB|Mumbai|88|74|Busy|2
    w-06|gpu-b2|Live classes, pool B|GPU 48 GB|Mumbai|57|61|Healthy|1
    s-01|web-1|Web and API|Server|Frankfurt|22|0|Healthy|16
    d-01|store-1|Storage|Object storage|Frankfurt|41|0|Healthy|`),
  sessions: table("id avatar mod org kind #mins quality #people worker", `
    S-7714|nancy|sales|Arvena Devices|Call|6|Good|1|gpu-a1
    S-7713|nancy|sales|Brightloom Retail|Call|2|Good|1|gpu-a1
    S-7712|eitan|education|Oakmere School|Class|31|Good|24|gpu-b1
    S-7711|eitan|education|Tamarind Valley School|Class|12|Weak line|28|gpu-b1
    S-7710|jarvis|training|Meridian Learning|Course|18|Good|6|gpu-a2
    S-7709|jarvis|training|Stillwater Yoga Institute|Course|44|Good|9|gpu-a2
    S-7708|sofia|sales|Brightloom Retail|Call|1|Good|1|gpu-a4
    S-7707|nancy|sales|Calder and Finch|Call|9|Reconnecting|1|gpu-a2
    S-7706|eitan|education|Larkhill Academy|Class|4|Good|8|gpu-b2`),
  plans: table("id name price for includes #orgs #minutes #seats #avatars", `
    trial|Trial|Free, 30 days|Everybody|One avatar, no own knowledge|1|300|12|1
    growth|Growth|$ 490 a month|Companies, institutes|Two avatars, own knowledge|4|4000|25|2
    school|School|$ 690 a month|Schools|One teacher for all classes|2|9000|200|1
    scale|Scale|$ 1,900 a month|Large organizations|Any avatar, staging, priority|2|20000|100|6`),
  bills: table("id org plan month #minutes #limit #sum status", `
    B-1207|Arvena Devices|Scale|December|12840|20000|1900|Paid
    B-1206|Brightloom Retail|Growth|December|3810|4000|490|Paid
    B-1205|Calder and Finch|Growth|December|1120|4000|490|Open
    B-1204|Oakmere School|School|December|7260|9000|690|Paid
    B-1203|Tamarind Valley School|School|December|5130|9000|690|Open
    B-1202|Stillwater Yoga Institute|Growth|December|1940|4000|490|Paid
    B-1201|Meridian Learning|Scale|December|9320|20000|1900|Paid
    B-1200|Kestrel Safety Training|Growth|December|0|4000|490|Overdue`),
  audit: table("id at panel who what text", `
    a-09|2 Jan, 13:45|quality|Leila Haddad|Jarvis knowledge 1.8.0|21 automated tests run
    a-08|2 Jan, 13:32|live|Pavel Novak|Classes start slowly in pool B|Incident opened
    a-07|2 Jan, 11:40|admin|Daniel Okafor|Live calls, pool A|Monthly limit changed from $ 480 to $ 520
    a-06|2 Jan, 10:05|dev|Tomas Reyes|Render 12 movement clips for Eitan|GPU time requested
    a-05|1 Jan, 16:22|quality|Jonas Weber|D-116|Defect opened
    a-04|1 Jan, 15:25|dev|Ines Duarte|Eitan voice 1.2.0|Frozen and submitted with 3 attachments
    a-03|30 Dec, 15:20|admin|Mira Solberg|Sofia knowledge 3.2.0|Release approved
    a-02|30 Dec, 12:40|admin|Daniel Okafor|Full training of Maya|Declined: no signed form yet
    a-01|19 Dec, 13:25|live|Amara Nwosu|Jarvis behaviour 1.6.0|Rolled back to 1.5.0`),
  reports: table("id name kind rel mod by at verdict", `
    R-64|Nancy knowledge 5.1.0, release report|Release|nancy-knowledge-5-1-0|sales|Leila Haddad|30 Dec|Certified
    R-63|Sofia knowledge 3.2.0, release report|Release|sofia-knowledge-3-2-0|sales|Leila Haddad|30 Dec|Certified
    R-62|Eitan behaviour 0.9.2 against 0.9.1|Comparison|eitan-behaviour-0-9-2|education|Jonas Weber|1 Jan|Changes requested
    R-61|Nancy voice 2.3.1 against 2.3.0|Comparison|nancy-voice-2-3-1|sales|Jonas Weber|20 Dec|Certified
    R-60|December, all modules|Summary||all|Leila Haddad|1 Jan|Summary`),
  settings: [
    { id: "mfa", name: "Second step at sign-in for internal staff", group: "Security", on: true }, { id: "client-mfa", name: "Second step at sign-in for client admins", group: "Security", on: false }, { id: "timeout", name: "Sign out after 30 minutes without use", group: "Security", on: true },
    { id: "two-eyes", name: "Two people for every release", group: "Releases", on: true, lock: true }, { id: "exact", name: "An approval holds only for the tested fingerprint", group: "Releases", on: true, lock: true }, { id: "staging", name: "Staging before the first live call", group: "Releases", on: true, lock: true },
    { id: "mail", name: "Mail about waiting approvals, once a day", group: "Messages", on: true }, { id: "incident", name: "Tell organization admins about high incidents", group: "Messages", on: true },
  ],
};
export const SEED = { releases, rows };
