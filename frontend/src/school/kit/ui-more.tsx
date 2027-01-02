import { useEffect, useId, useRef, useState, useSyncExternalStore, type DragEvent, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Icon } from "../../components/Icon";
import { cards, topWindow } from "./focus";
import { bytes, checkFiles, messages, nextTab, pageNumbers, scale, share, type FileFault, type FileRules } from "./parts";
import { useTexts } from "./texts";

/** The newer parts of the kit (module 7). Import them from "./ui", like all others. What they decide without a browser is in parts.ts. */

/** Mathematics, a number with its unit, a code: stays left to right inside Hebrew and Arabic. `<Formula>2x + 3 = 11</Formula>` */
export function Formula({ children }: { children: ReactNode }) {
  return (
    <bdi dir="ltr" className="ks-formula">
      {children}
    </bdi>
  );
}

export interface Tab<T extends string> {
  id: T;
  label: string;
  panel: ReactNode;
}
/** Tabs. The arrow keys follow the eye in both directions of writing, Home and End go to the first and the last. Without `at` the tabs keep their own place. */
export function Tabs<T extends string>({ label, tabs, at, onAt }: { label: string; tabs: Tab<T>[]; at?: T; onAt?: (id: T) => void }) {
  const base = useId();
  const [own, setOwn] = useState<T>(tabs[0]?.id);
  const now = at ?? own;
  const choose = (id: T) => (setOwn(id), onAt?.(id));
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const next = nextTab(tabs.findIndex((t) => t.id === now), e.key, tabs.length, getComputedStyle(e.currentTarget).direction === "rtl");
    if (next === undefined) return;
    e.preventDefault();
    choose(tabs[next].id);
    document.getElementById(`${base}${tabs[next].id}`)?.focus();
  };
  return (
    <div className="ks-tabs">
      <div className="ks-tabs__row" role="tablist" aria-label={label} onKeyDown={move}>
        {tabs.map((t) => (
          <button key={t.id} id={`${base}${t.id}`} type="button" role="tab" className="ks-tab" aria-selected={t.id === now} aria-controls={`${base}${t.id}-panel`} tabIndex={t.id === now ? 0 : -1} onClick={() => choose(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div key={t.id} id={`${base}${t.id}-panel`} role="tabpanel" aria-labelledby={`${base}${t.id}`} hidden={t.id !== now} className="ks-tabs__panel">
          {t.panel}
        </div>
      ))}
    </div>
  );
}

/**
 * Choosing files: drag them onto the field, or the button opens the window of the computer (and on a phone the camera and the files).
 * What does not fit is said at once, by name; `onFiles` gets only the others. Send them with `upload()` of api.ts; the service checks them again.
 */
export function FileDrop({ label, hint, onFiles, disabled, ...rules }: { label: string; hint?: string; onFiles: (files: File[]) => void; disabled?: boolean } & FileRules) {
  const { t, language } = useTexts();
  const id = useId(), input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [faults, setFaults] = useState<FileFault[]>([]);
  // Files dropped beside the field would make the browser leave the page to open them: while a field is there, that does not happen.
  useEffect(() => {
    const stay = (e: Event) => (e as globalThis.DragEvent).dataTransfer?.types.includes("Files") && e.preventDefault();
    window.addEventListener("dragover", stay);
    window.addEventListener("drop", stay);
    return () => (window.removeEventListener("dragover", stay), window.removeEventListener("drop", stay));
  }, []);
  const take = (list: FileList | null) => {
    if (!list || disabled) return;
    const { ok, faults } = checkFiles([...list], rules);
    setFaults(faults);
    if (ok.length) onFiles(ok);
  };
  const drop = (e: DragEvent) => (e.preventDefault(), setOver(false), take(e.dataTransfer.files));
  const say = (f: FileFault) => (f.why === "many" ? t("kit.files.many", { n: rules.max ?? 1 }) : f.why === "total" ? t("kit.files.total", { size: bytes(rules.maxTotal ?? 0, language) }) : f.why === "size" ? t("kit.files.size", { name: f.name, size: bytes(rules.maxBytes ?? 0, language) }) : t("kit.files.kind", { name: f.name }));
  return (
    <div className="uav-field">
      <span className="uav-field__label" id={`${id}-label`}>{label}</span>
      <div
        className={`ks-drop${over ? " ks-drop--over" : ""}${disabled ? " ks-drop--off" : ""}`}
        onDragOver={(e) => (e.preventDefault(), !disabled && setOver(true))}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <span className="ks-drop__icon"><Icon name="upload" size={22} /></span>
        <p>
          {t("kit.files.drop")}{" "}
          <button type="button" className="ks-drop__choose" disabled={disabled} aria-describedby={hint ? `${id}-hint` : undefined} aria-labelledby={`${id}-label ${id}-choose`} onClick={() => input.current?.click()}>
            <span id={`${id}-choose`}>{t("kit.files.choose")}</span>
          </button>
        </p>
        {hint && <p id={`${id}-hint`} className="uav-field__hint">{hint}</p>}
        <input ref={input} type="file" className="ks-hidden" tabIndex={-1} aria-hidden="true" multiple={(rules.max ?? 1) > 1} accept={rules.accept?.join(",")} onChange={(e) => (take(e.target.files), (e.target.value = ""))} />
      </div>
      {faults.length > 0 && (
        <ul className="uav-field__error ks-drop__faults" role="alert">
          {faults.map((f, i) => <li key={i}>{say(f)}</li>)}
        </ul>
      )}
    </div>
  );
}

/** How far something is. Without `value` it is busy without a known end. The number beside it is in the numbers of the language. */
export function Progress({ label, value, max = 1, hint }: { label: string; value?: number; max?: number; hint?: string }) {
  const { language } = useTexts();
  const part = value === undefined ? undefined : share(value, max);
  return (
    <div className="ks-progress">
      <div className="ks-progress__top">
        <span>{label}</span>
        {part !== undefined && <span className="ks-number">{new Intl.NumberFormat(language, { style: "percent" }).format(part)}</span>}
      </div>
      <div className={`ks-progress__track${part === undefined ? " ks-progress__track--busy" : ""}`} role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={part === undefined ? undefined : Math.round(part * 100)}>
        <div className="ks-progress__bar" style={part === undefined ? undefined : { inlineSize: `${part * 100}%` }} />
      </div>
      {hint && <p className="uav-field__hint">{hint}</p>}
    </div>
  );
}

/** The pages of a long list. Nothing when everything fits on one page. With pageCount() and pageOf() of parts.ts, or with the numbers of the service. */
export function Pager({ page, pages, onPage, label }: { page: number; pages: number; onPage: (page: number) => void; label?: string }) {
  const { t, language } = useTexts();
  const id = useId();
  if (pages <= 1) return null;
  const about = label ? id : undefined, number = (n: number) => new Intl.NumberFormat(language).format(n);
  return (
    <nav className="ks-pager" aria-label={label ?? t("kit.pager.label")}>
      {label && <span id={id} hidden>{label}</span>}{/* two lists on one page: "Next page" of which */}
      <button type="button" className="ks-pager__step" disabled={page <= 1} onClick={() => onPage(page - 1)} aria-describedby={about} aria-label={t("kit.pager.previous")}>
        <span className="ks-turn"><Icon name="arrowRight" size={16} /></span>
      </button>
      <ul>
        {pageNumbers(page, pages).map((p, i) =>
          p === "…" ? (
            <li key={`gap${i}`} aria-hidden="true" className="ks-pager__gap">…</li>
          ) : (
            <li key={p}>
              <button type="button" aria-current={p === page ? "page" : undefined} aria-describedby={about} aria-label={t("kit.pager.where", { page: number(p), pages: number(pages) })} onClick={() => onPage(p)}>
                {number(p)}
              </button>
            </li>
          ),
        )}
      </ul>
      <span className="ks-pager__where">{t("kit.pager.where", { page: number(page), pages: number(pages) })}</span>
      <button type="button" className="ks-pager__step" disabled={page >= pages} onClick={() => onPage(page + 1)} aria-describedby={about} aria-label={t("kit.pager.next")}>
        <span className="ks-flip"><Icon name="arrowRight" size={16} /></span>
      </button>
    </nav>
  );
}

/** What is only more to look at: numbers, tables, what was before. In the simple mode of module 8 it is folded away under one line, and one click opens it;
 * otherwise it is simply there. */
export function Extra({ title, children }: { title: string; children: ReactNode }) {
  const { simple } = useTexts();
  if (!simple) return <>{children}</>;
  return (
    <details className="ks-extra">
      <summary>{title}</summary>
      <div className="ks-extra__in">{children}</div>
    </details>
  );
}

const told = messages();
/** The short message after saving: `tell(t("kit.saved"))`, or `tell(text, "bad")`. It shows at the bottom of the page and goes by itself. */
export const tell = told.tell;
/** Where the messages appear: once in the app (App.tsx). Over an open window they stand inside of it, else nobody could read, press or hear them.
 * They come a moment later than they are told: a window that closes with "Saved" is gone by then, and a screen reader hears the page again. */
export function Messages() {
  const { t } = useTexts();
  const now = useSyncExternalStore(told.listen, told.now), [{ shown, over }, show] = useState<{ shown: typeof now; over?: Element }>({ shown: [] });
  useEffect(() => {
    const look = () => {
      const over = now.length ? topWindow() : undefined;
      show((s) => (s.shown === now && s.over === over ? s : { shown: now, over }));
    };
    const first = setTimeout(look, 150), i = now.length ? setInterval(look, 300) : 0;
    return () => (clearTimeout(first), clearInterval(i));
  }, [now]);
  // A message gives way: it stands at the top as long as it would lie over what has the keyboard, and at the bottom again when that is at the top
  const [up, lift] = useState(false);
  useEffect(() => {
    if (!shown.length) return lift(false);
    const look = () => {
      const on = document.activeElement, a = on?.getBoundingClientRect();
      if (!on || !a || on === document.body || on.matches("main, h1, h2") || on.closest(".ks-messages")) return;
      const lies = [...document.querySelectorAll(".ks-message")].some((m) => { const b = m.getBoundingClientRect(); return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top; });
      if (lies) lift((u) => !u);
    };
    const first = requestAnimationFrame(look); // once it stands there
    document.addEventListener("focusin", look);
    return () => (cancelAnimationFrame(first), document.removeEventListener("focusin", look));
  }, [shown, over]);
  // in a window that ends at the edge of the screen (a phone) it stands above the buttons at its foot; a screen as low as that of 400 % zoom has no room for that
  const foot = over?.querySelector(".sf-sheet__foot")?.getBoundingClientRect(), above = foot && !up && window.innerHeight > 400 && window.innerHeight - foot.bottom < 76 ? { insetBlockEnd: window.innerHeight - foot.top + 8 } : undefined;
  const place = `ks-messages${up ? " ks-messages--up" : ""}`, all = shown.map((m) => (
    <div key={m.id} className={`ks-message ks-message--${m.kind}`}>
      <Icon name={m.kind === "good" ? "check" : "alert"} size={20} />
      <span>{m.text}</span>
      <button type="button" aria-label={t("kit.close")} onClick={() => told.close(m.id)}>
        <Icon name="close" size={16} />
      </button>
    </div>
  ));
  return <><div className={place} role="status" aria-live="polite">{!over && all}</div>{over && createPortal(<div className={place} style={above} role="alert">{all}</div>, over)}</>;
}

export interface Bar {
  label: string;
  value: number;
}
/**
 * A simple chart: one bar for each row, in the colour of the brand, the number at its end, a scale with round numbers, and the same numbers as a table.
 * One series only: more than one would need colours that the website does not have. For more, show two charts or a table.
 */
export function BarChart({ title, rows, label, value, percent }: { title: string; rows: Bar[]; label?: string; value?: string; percent?: boolean }) {
  const { t, language } = useTexts();
  const [table, setTable] = useState(false);
  const { end, ticks } = scale(rows.map((r) => r.value));
  // percent: the values are 0 to 100 and are written with the sign of percent of the language, on the bars, the axis and in the table
  const number = (n: number) => new Intl.NumberFormat(language, percent ? { style: "percent", maximumFractionDigits: 0 } : {}).format(percent ? n / 100 : n);
  const at = (n: number) => `${share(n, end) * 100}%`;
  return (
    <figure className="ks-chart">
      <figcaption className="ks-chart__head">
        <b>{title}</b>
        {/* one name; pressed: the table is shown */}
        <button type="button" className="ks-chart__switch" aria-pressed={table} onClick={() => setTable(!table)}>
          {t("kit.chart.table")}
        </button>
      </figcaption>
      {table ? (
        <table className="ks-table" ref={cards}>
          <caption className="ks-hidden">{title}</caption>
          <thead>
            <tr>
              <th scope="col">{label ?? t("kit.chart.what")}</th>
              <th scope="col" className="ks-number">{value ?? t("kit.chart.how_many")}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.label}>
                <td data-title={label ?? t("kit.chart.what")}>{r.label}</td>
                <td data-title={value ?? t("kit.chart.how_many")} className="ks-number">{number(r.value)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="ks-chart__plot">
          {rows.map((r, i) => (
            <div key={`${r.label}${i}`} className="ks-chart__row">
              <span className="ks-chart__label">{r.label}</span>
              <span className="ks-chart__track">
                {ticks.slice(1).map((k) => <i key={k} className="ks-chart__grid" style={{ insetInlineStart: at(k) }} aria-hidden="true" />)}
                <svg className="ks-chart__bar" width="100%" height="14" aria-hidden="true" focusable="false">
                  <rect x="0" y="0" width={at(r.value)} height="14" rx="4">
                    <title>{`${r.label}: ${number(r.value)}`}</title>
                  </rect>
                </svg>
              </span>
              <span className="ks-chart__value ks-number">{number(r.value)}</span>
            </div>
          ))}
          <div className="ks-chart__row ks-chart__axis" aria-hidden="true">
            <span />
            <span className="ks-chart__track">
              {ticks.map((k) => <i key={k} style={{ insetInlineStart: at(k) }}>{number(k)}</i>)}
            </span>
            <span />
          </div>
        </div>
      )}
    </figure>
  );
}
