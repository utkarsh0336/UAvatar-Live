import { Fragment, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Refused } from "../../kit/api";
import { Btn } from "../../kit/simple";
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
      <Btn kind="ghost" icon={shown ? "eyeoff" : "eye"} className="pp-password__show" label={shown ? t("people.hide") : t("people.show")} onClick={() => setShown((s) => !s)} />
    </div>
  );
}

/**
 * What the button "Print" prints: a copy directly under <body>, hidden on the screen. On paper only this copy shows (people.css),
 * so neither a dialog that scrolls nor the menu of the page can cut it. One at a time is open.
 */
export function Printout({ children }: { children: ReactNode }) {
  return createPortal(<div className="pp-printout">{children}</div>, document.body);
}

/** Ten spare codes, shown once: print them or write them down. The numbers are part of the line, so no edge of a page or a phone cuts them. */
export function SpareCodes({ codes, done }: { codes: string[]; done: () => void }) {
  const { t, date } = useTexts();
  const list = (
    <ol className="pp-spare" dir="ltr">
      {codes.map((c, i) => <li key={c}><span className="pp-spare__n" aria-hidden="true">{i + 1}.</span><code>{c}</code></li>)}
    </ol>
  );
  return (
    <div className="pp-step">
      <h2>{t("people.spare_title")}</h2>
      <p className="uav-muted">{t("people.spare_text")}</p>
      {list}
      <div className="ks-row">
        <Button icon="check" kind="primary" onClick={done} data-first>{t("people.spare_kept")}</Button>
        <Button onClick={() => window.print()}>{t("people.print")}</Button>
      </div>
      <Printout>
        <div className="pp-paper">
          <p className="uav-eyebrow"><bdi>UAvatar</bdi> · <bdi>{date(new Date())}</bdi></p>
          <h2>{t("people.spare_title")}</h2>
          <p>{t("people.spare_text")}</p>
          {list}
        </div>
      </Printout>
    </div>
  );
}

/** An e-mail breaks after its @ and before its dots, never inside a word. */
export function Login({ text }: { text: string }) {
  return <span dir="ltr" className="pp-mono">{text.split(/(?<=@)|(?=\.)/).map((part, i) => <Fragment key={i}>{i > 0 && <wbr />}{part}</Fragment>)}</span>;
}

/** The six digits of the phone app, or a spare code. */
export function CodeField({ label, hint }: { label: string; hint?: string }) {
  return <TextInput label={label} name="code" inputMode="text" autoComplete="one-time-code" hint={hint} maxLength={20} spellCheck={false} dir="ltr" className="pp-code" data-first />;
}

/** A start code is shown again only as typed: in groups of four, without I, L, O or U. */
export const tidyCode = (typed: string) => typed.replace(/[\s-]/g, "").toUpperCase().replace(/O/g, "0").replace(/[IL]/g, "1").replace(/(.{4})(?=.)/g, "$1-");

/** The address of a card: school.html#/people/start?login=…&code=…. Whoever scans it comes to "Card from school" with both filled in. */
export const cardLink = (login: string, code: string) => `${window.location.origin}${window.location.pathname}#/people/start?login=${encodeURIComponent(login)}&code=${encodeURIComponent(code)}`;

export const fields = (form: HTMLFormElement) => Object.fromEntries(new FormData(form)) as Record<string, string>;
export const isRefused = (e: unknown): e is Refused => e instanceof Refused;
