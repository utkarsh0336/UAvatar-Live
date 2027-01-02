import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ComponentProps, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes } from "react";
import { Icon, type IconName } from "../../components/Icon";
import type { Refused } from "./api";
import { cards, giveBack } from "./focus";
import { useTexts } from "./texts";

import { Dialog as Box } from "../../components/Dialog";
export { Icon };

/** The dialog of the website; the name of its ✕ is in the language of the page. */
export function Dialog(props: ComponentProps<typeof Box>) {
  const { t } = useTexts(), from = useRef<Element | null>(null), was = useRef(false);
  if (props.open && !was.current) from.current = document.activeElement; // before the window takes the focus
  was.current = props.open;
  useEffect(() => () => giveBack(from.current), []);
  return <Box closeLabel={t("kit.close")} {...props} />;
}
// The newer parts: tabs, choosing files, progress, pages of a long list, the message after saving, charts, mathematics from left to right.
export { BarChart, Extra, FileDrop, Formula, Messages, Pager, Progress, Tabs, tell, type Bar, type Tab } from "./ui-more";
export { bytes, keepMath, ltr, pageCount, pageOf } from "./parts";

/** The buttons of the website: primary once on a page, secondary for the rest, ghost inside tables, danger for what cannot be undone.
 * Busy while its work runs, so that a second click does nothing: when onClick gives back a promise, until it is settled; `busy` for the button of a form. */
export function Button({ kind = "secondary", icon, small, busy, children, className = "", onClick, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { kind?: "primary" | "secondary" | "ghost" | "danger"; icon?: IconName; small?: boolean; busy?: boolean }) {
  const [working, setWorking] = useState(false), running = useRef(false), now = busy || working;
  const click: typeof onClick = (e) => {
    if (running.current || busy) return e.preventDefault();
    const work = (onClick as ((e: unknown) => unknown) | undefined)?.(e) as PromiseLike<unknown> | undefined;
    if (typeof work?.then !== "function") return;
    const stop = () => ((running.current = false), setWorking(false));
    running.current = true;
    setWorking(true);
    work.then(stop, stop);
  };
  return (
    <button type="button" {...rest} onClick={click} disabled={disabled} aria-busy={now || rest["aria-busy"] || undefined} aria-disabled={now || rest["aria-disabled"] || undefined} className={`uav-btn uav-btn--${kind} ${small ? "ks-btn--small" : ""} ${now ? "ks-btn--busy" : ""} ${className}`}>
      {now ? <span className="ks-spin" aria-hidden="true" /> : icon && <Icon name={icon} size={18} />}
      {children}
    </button>
  );
}

interface Around {
  label: string;
  hint?: string;
  error?: string;
  optional?: boolean;
}
function Field({ label, hint, error, optional, id, children }: Around & { id: string; children: ReactNode }) {
  const { t } = useTexts();
  return (
    <div className="uav-field">
      <label className="uav-field__label" htmlFor={id}>
        {label} {optional && <span className="uav-field__optional">({t("kit.optional")})</span>}
      </label>
      {children}
      {hint && <p id={`${id}-hint`} className="uav-field__hint">{hint}</p>}
      {error && <p id={`${id}-error`} className="uav-field__error" role="alert">{error}</p>}
    </div>
  );
}
const about = (id: string, a: Around) => ({ id, "aria-invalid": !!a.error, "aria-describedby": [a.hint && `${id}-hint`, a.error && `${id}-error`].filter(Boolean).join(" ") || undefined });

export function TextInput({ label, hint, error, optional, ...rest }: Around & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId(), a = { label, hint, error, optional };
  return (
    <Field {...a} id={id}>
      <input dir="auto" {...rest} {...about(id, a)} className="uav-input" required={!optional} />
    </Field>
  );
}
export function Select({ label, hint, error, optional, options, ...rest }: Around & { options: { value: string; label: string }[] } & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId(), a = { label, hint, error, optional };
  return (
    <Field {...a} id={id}>
      <select {...rest} {...about(id, a)} className="uav-input uav-select-input">
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Field>
  );
}
export function Check({ label, ...rest }: { label: ReactNode } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="ks-check">
      <input type="checkbox" {...rest} />
      <span>{label}</span>
    </label>
  );
}

const SIGN: Record<string, IconName> = { good: "check", warning: "alert", bad: "close", info: "info" };
/** A state is never only a colour: it always has its word, and here a sign too. */
export function Pill({ kind = "info", children }: { kind?: "good" | "warning" | "bad" | "info"; children: ReactNode }) {
  return (
    <span className={`ks-pill ks-pill--${kind}`}>
      <Icon name={SIGN[kind]} size={14} />
      {children}
    </span>
  );
}
export function Notice({ kind = "info", title, children }: { kind?: "good" | "warning" | "bad" | "info"; title?: string; children?: ReactNode }) {
  return (
    <div className={`ks-notice ks-notice--${kind}`} role={kind === "bad" ? "alert" : "status"}>
      <Icon name={kind === "bad" ? "alert" : SIGN[kind]} size={20} />
      <div>
        {title && <b>{title}</b>}
        {children}
      </div>
    </div>
  );
}

/**
 * What the service said when it said no, in the language of the user, with "Try again" if there is a way to try.
 * A field that is not filled in right (wrong_input) is named with the label of the form: `fields` = {name: label}. The words of the service's checks never show.
 */
export function Wrong({ error, again, fields }: { error?: Refused; again?: () => void; fields?: Record<string, string> }) {
  const { t } = useTexts();
  if (!error) return null;
  const label = error.problem.field ? fields?.[error.problem.field] : undefined;
  const own = error.problem.code === "wrong_input" && label ? "problem.wrong_field" : `problem.${error.problem.code}`, say = t(own, { field: label ?? "", ...(error.problem.wait && { n: Math.ceil(error.problem.wait / 60) }) });
  return (
    <Notice kind="bad" title={say === own ? error.problem.say : say}>
      {error.problem.do && say === own && <p>{error.problem.do}</p>}
      {again && <Button small onClick={again}>{t("kit.again")}</Button>}
    </Notice>
  );
}
export function Busy() {
  const { t } = useTexts();
  return <p className="ks-busy" role="status">{t("kit.loading")}</p>;
}
export function Empty({ title, children }: { title?: string; children?: ReactNode }) {
  const { t } = useTexts();
  return (
    <div className="ks-empty">
      <b>{title ?? t("kit.nothing")}</b>
      {children}
    </div>
  );
}
export function PageHead({ title, text, children }: { title: string; text?: string; children?: ReactNode }) {
  return (
    <div className="ks-head">
      <div>
        <h1>{title}</h1>
        {text && <p>{text}</p>}
      </div>
      {children && <div className="ks-head__do">{children}</div>}
    </div>
  );
}
export function Card({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <section className="ks-card">
      {title && <h2>{title}</h2>}
      {children}
    </section>
  );
}

export interface Column<T> {
  title: string;
  cell: (row: T) => ReactNode;
  /** Numbers stand at the end of their cell, in every direction of writing. */
  number?: boolean;
}
/** On a phone each row becomes a card with the titles beside the values. */
export function Table<T>({ title, columns, rows, rowKey }: { title: string; columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string }) {
  // A button in a row also says what the row is about ("Card, button, Tareq"): in a list of 160 rows a screen reader read 160 times "Card".
  const id = useId(), body = useRef<HTMLTableSectionElement>(null);
  useEffect(() => {
    for (const row of body.current?.rows ?? []) for (const b of row.querySelectorAll("td:not(:first-child) :is(button, a[href])")) if ((b.getAttribute("aria-describedby") ?? id).startsWith(id)) b.setAttribute("aria-describedby", row.cells[0].id);
  });
  if (!rows.length) return <Empty />;
  return (
    <table className="ks-table" ref={cards}>
      <caption className="ks-hidden">{title}</caption>
      <thead>
        <tr>
          {columns.map((c) => (
            <th key={c.title} scope="col" className={c.number ? "ks-number" : ""}>
              {c.title}
            </th>
          ))}
        </tr>
      </thead>
      <tbody ref={body}>
        {rows.map((row, i) => (
          <tr key={rowKey(row)}>
            {columns.map((c, n) => (
              <td key={c.title} id={n ? undefined : `${id}-${i}`} data-title={c.title} className={c.number ? "ks-number" : ""}>
                {c.cell(row)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
