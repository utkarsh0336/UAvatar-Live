import { useState, type ReactNode } from "react";
import { call, Refused } from "../../kit/api";
import type { IcName } from "../../kit/icons";
import { Badge, Btn, Go, Say, Sheet, Tall, Tile, useCompact, type Kind } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { LANGUAGES } from "../../kit/texts-core";
import { tell } from "../../kit/ui-more";

export interface Admin { id: string; name: string; login: string; in_already: boolean; until: string | null }
export interface School {
  id: string; uid: string; name: string; country: string; city: string; language: string; languages: string[]; time_zone: string; state: "open" | "stopping" | "stopped"; stops_at: string | null;
  students: number; teachers: number; classes: number; rooms: number; rooms_here: number; admins: Admin[]; unused: boolean;
}
export interface Licence { id: string; plan_id: string; plan_name: string; starts_on: string; ends_on: string; ended_on: string | null; seats: number; state: "none" | "future" | "active" | "ending" | "ended" }
export interface Overview { schools: { id: string; name: string; licence: Licence | null; usage: { students: number; minutes: number }; open_invoices: number }[] }
export interface Plan { id: string; code: string; name: string; price: string; currency: string; functions: string[]; hours_month: number | null; active: boolean; schools: number }

export const endOf = (l: Licence) => l.ended_on ?? l.ends_on;
/** Days from today until this day; under zero: it is over. */
export const daysTo = (day: string) => Math.round((new Date(`${day}T12:00:00`).getTime() - new Date().setHours(12, 0, 0, 0)) / 86_400_000);
export const LAW: string[] = LANGUAGES.map((l) => l.code);

/** One change that is asked of the service: `run` gives true when it was done; `no` is what the service said against it. */
export function useDo() {
  const [busy, setBusy] = useState(false), [no, setNo] = useState<Refused>();
  const run = async (work: () => Promise<unknown>, said?: string) => {
    setBusy(true);
    setNo(undefined);
    try {
      await work();
      if (said) tell(said);
      return true;
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      setNo(e);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, no, run, clear: () => setNo(undefined) };
}

/** A thing that opens: a high card in the middle of the computer's page, a row with an arrow on the phone. */
export function Thing({ icon, kind, size = 56, top, name, sub, foot, onClick, href, dash }: { icon?: IcName; kind?: Kind; size?: number; top?: (size: number) => ReactNode; name: ReactNode; sub?: ReactNode; foot?: ReactNode; onClick?: () => void; href?: string; dash?: boolean }) {
  const phone = useCompact(), sign = (s: number) => top?.(s) ?? (icon && <Badge icon={icon} kind={kind} size={s} />);
  if (!phone) return <Tall top={sign(size)} name={name} sub={sub} foot={foot} onClick={onClick} href={href} dash={dash} />;
  return <Tile className="um-row" onClick={onClick} href={href}>{sign(46)}<span className="um-row__t"><b dir="auto">{name}</b>{sub && <small dir="auto">{sub}</small>}{foot}</span><Go /></Tile>;
}
/** The same for the smaller things in a row of their own. */
export function Small({ icon, top, kind = "acc", name, sub, onClick, href }: { icon?: IcName; top?: ReactNode; kind?: Kind; name: ReactNode; sub?: ReactNode; onClick?: () => void; href?: string }) {
  return <Tile className="um-row" onClick={onClick} href={href}>{top ?? (icon && <Badge icon={icon} kind={kind} size={46} />)}<span className="um-row__t"><b dir="auto">{name}</b>{sub && <small dir="auto">{sub}</small>}</span><Go /></Tile>;
}

export interface Card { name: string; login?: string; email?: string; code: string; until: string }
/** A start code, seen once. No message is sent from here: UMaster gives it on, by hand or in an e-mail of their own. */
export function Invitation({ card, onClose }: { card: Card; onClose: () => void }) {
  const { t, date } = useTexts(), to = card.login ?? card.email ?? "", until = date(card.until, { day: "numeric", month: "long" });
  const letter = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(t("um.code.subject"))}&body=${encodeURIComponent(t("um.code.letter", { name: card.name, login: to, code: card.code, until, page: `${location.origin}${location.pathname}` }))}`;
  return (
    <Sheet title={t("um.code.title", { name: card.name })} sub={to} lead={<Badge icon="key" size={52} />} onClose={onClose}
      foot={<><Btn icon="clip" onClick={() => void navigator.clipboard.writeText(card.code).then(() => tell(t("um.code.copied")))}>{t("um.code.copy")}</Btn><Btn kind="primary" icon="pen" href={letter} data-first>{t("um.code.write")}</Btn></>}>
      <p className="um-code" dir="ltr">{card.code}</p>
      <Say kind="info">{t("um.code.once", { until })}</Say>
    </Sheet>
  );
}
export const invite = (school: string, person: string) => call<Card>("POST", `/people/schools/${school}/admins/${person}/start`);

/** The name of a country or a language in the language of the page. */
export function useNames() {
  const { language } = useTexts();
  return { country: (code: string) => new Intl.DisplayNames([language], { type: "region" }).of(code) ?? code, tongue: (code: string) => new Intl.DisplayNames([language], { type: "language" }).of(code) ?? code };
}
