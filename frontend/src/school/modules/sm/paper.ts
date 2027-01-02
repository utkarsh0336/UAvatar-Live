import { LANGUAGES, type Values } from "../../kit/texts-core";

/** How many points each paper has: the texts sm.paper.<who>.1 and so on. */
const POINTS = { students: 7, teachers: 7, parents: 7 };
const FORM = ["history", "voice", "camera", "outside"];
const safe = (s: string) => s.replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

/** Prints one paper, and only that: it is written into an empty frame of its own, so the page around it is not on the sheet. The parents' paper ends with the form to sign, without a single tick. `attention`: also the yes of its own, where the school may ask for it. */
export function printPaper(t: (key: string, values?: Values) => string, who: keyof typeof POINTS, language: string, time: string, attention = false) {
  const p = (key: string, values?: Values) => safe(t(`sm.paper.${key}`, values)), line = (key: string) => `<p class="line">${p(key)}<span></span></p>`;
  const points = Array.from({ length: POINTS[who] }, (_, i) => `<li>${p(`${who}.${i + 1}`, { time })}</li>`).join("");
  const form = who === "parents" ? `<h2>${p("i_say_yes")}</h2>${FORM.map((f) => `<p class="box">${safe(t(`sm.privacy.fn.${f}`))}</p>`).join("")}${attention ? `<p class="box">${safe(t("sm.privacy.attention.says"))}</p>` : ""}${line("child")}${line("date")}${line("sign")}` : "";
  const frame = Object.assign(document.createElement("iframe"), {
    title: t(`sm.privacy.for.${who}`),
    srcdoc: `<!doctype html><html lang="${language}" dir="${LANGUAGES.find((l) => l.code === language)?.dir ?? "ltr"}"><meta charset="utf-8"><title>${p(`${who}.title`)}</title><style>
      body { font: 13pt/1.55 system-ui, sans-serif; margin: 0 6mm; } h1 { font-size: 20pt; line-height: 1.25; } h2 { font-size: 14pt; margin-block-start: 9mm; } li { margin-block: 3mm; }
      .box::before { content: "\\2610"; margin-inline-end: 3mm; font-size: 16pt; } .line { display: flex; gap: 4mm; margin-block-start: 9mm; } .line span { flex: 1; border-block-end: 1px solid; }
    </style><h1>${p(`${who}.title`)}</h1><ul>${points}</ul>${form}</html>`,
  });
  frame.className = "sm-care-paper";
  frame.onload = () => (frame.contentWindow?.print(), setTimeout(() => frame.remove(), 60_000));
  document.body.append(frame);
}
