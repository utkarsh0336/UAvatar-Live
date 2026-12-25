import { useId, type KeyboardEvent, type ReactNode } from "react";

export interface Tab<T extends string> {
  id: T;
  label: string;
  panel: ReactNode;
}

/** Tabs: arrow keys, Home and End move between them, and the panel follows. All panels are in the page, only one is shown. */
export function Tabs<T extends string>({ label, tabs, at, onAt, look, focusPanel = false }: { label: string; tabs: Tab<T>[]; at: T; onAt: (id: T) => void; look: "pills" | "files"; focusPanel?: boolean }) {
  const base = useId();
  const move = (e: KeyboardEvent) => {
    const now = tabs.findIndex((t) => t.id === at);
    const next = { ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: tabs.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    const tab = tabs[(next + tabs.length) % tabs.length];
    onAt(tab.id);
    document.getElementById(`${base}${tab.id}`)?.focus();
  };
  return (
    <div className={`hm-tabs hm-tabs--${look}`}>
      <div className="hm-tabs__row" role="tablist" aria-label={label} onKeyDown={move}>
        {tabs.map((t) => (
          <button key={t.id} id={`${base}${t.id}`} type="button" role="tab" className="hm-tab" aria-selected={t.id === at} aria-controls={`${base}${t.id}-panel`} tabIndex={t.id === at ? 0 : -1} onClick={() => onAt(t.id)}>
            {t.label}
          </button>
        ))}
      </div>
      {tabs.map((t) => (
        <div key={t.id} id={`${base}${t.id}-panel`} role="tabpanel" aria-labelledby={`${base}${t.id}`} hidden={t.id !== at} tabIndex={focusPanel ? 0 : undefined}>
          {t.panel}
        </div>
      ))}
    </div>
  );
}
