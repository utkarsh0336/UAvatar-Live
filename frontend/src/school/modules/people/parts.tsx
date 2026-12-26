import { useMemo, useState } from "react";
import { Refused } from "../../kit/api";
import { useTexts } from "../../kit/texts";
import { Button, TextInput } from "../../kit/ui";
import { qrPath } from "./qr";
import "./people.css";

/** What the service answers to each step of a sign-in: school/modules/people/api.py, Step. */
export interface Step {
  next: "done" | "factor" | "enrol";
  key: string;
  uri: string;
  spare: string[];
}

/** A QR code as one SVG path: black on white, so every phone camera reads it, also in dark mode. */
export function Qr({ text, label, size = 200 }: { text: string; label: string; size?: number }) {
  const { size: box, d } = useMemo(() => qrPath(text), [text]);
  return (
    <svg className="pp-qr" role="img" aria-label={label} width={size} height={size} viewBox={`0 0 ${box} ${box}`} shapeRendering="crispEdges">
      <rect width={box} height={box} fill="#fff" />
      <path d={d} fill="#000" />
    </svg>
  );
}

/** A password field with a button to show what was typed: long sentences are easier to type when one can see them. */
export function Password({ label, name, hint, autoComplete, error }: { label: string; name: string; hint?: string; autoComplete: string; error?: string }) {
  const { t } = useTexts();
  const [shown, setShown] = useState(false);
  return (
    <div className="pp-password">
      <TextInput label={label} name={name} type={shown ? "text" : "password"} autoComplete={autoComplete} hint={hint} error={error} maxLength={200} spellCheck={false} dir="auto" />
      <Button kind="ghost" small className="pp-password__show" aria-pressed={shown} onClick={() => setShown((s) => !s)}>{shown ? t("people.hide") : t("people.show")}</Button>
    </div>
  );
}

/** Ten spare codes, shown once: print them or write them down. */
export function SpareCodes({ codes, done }: { codes: string[]; done: () => void }) {
  const { t } = useTexts();
  return (
    <div className="pp-step pp-print">
      <h2>{t("people.spare_title")}</h2>
      <p className="uav-muted">{t("people.spare_text")}</p>
      <ol className="pp-spare" dir="ltr">
        {codes.map((c) => <li key={c}><code>{c}</code></li>)}
      </ol>
      <div className="ks-row pp-no-print">
        <Button icon="check" kind="primary" onClick={done} data-first>{t("people.spare_kept")}</Button>
        <Button onClick={() => window.print()}>{t("people.print")}</Button>
      </div>
    </div>
  );
}

/** The six digits of the phone app, or a spare code. */
export function CodeField({ label, hint }: { label: string; hint?: string }) {
  return <TextInput label={label} name="code" inputMode="text" autoComplete="one-time-code" hint={hint} maxLength={20} spellCheck={false} dir="ltr" className="pp-code" data-first />;
}

/** A start code is shown again only as typed: in groups of four, without I, L, O or U. */
export const tidyCode = (typed: string) => typed.replace(/[\s-]/g, "").toUpperCase().replace(/O/g, "0").replace(/[IL]/g, "1").replace(/(.{4})(?=.)/g, "$1-");

/** The address of a card: school.html#/people/start?login=…&code=…. Whoever scans it comes to "First time here" with both filled in. */
export const cardLink = (login: string, code: string) => `${window.location.origin}${window.location.pathname}#/people/start?login=${encodeURIComponent(login)}&code=${encodeURIComponent(code)}`;

export const fields = (form: HTMLFormElement) => Object.fromEntries(new FormData(form)) as Record<string, string>;
export const isRefused = (e: unknown): e is Refused => e instanceof Refused;
