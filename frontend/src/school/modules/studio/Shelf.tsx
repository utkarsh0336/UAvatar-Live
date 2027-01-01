import { useState } from "react";
import { useCall } from "../../kit/api";
import { go } from "../../kit/router";
import { Btn, Cards, Fold, Ic, Line, Lines, Link, None, Note, OneFold, Page, Quiet, Say, Sheet, Tile, Views, useCompact } from "../../kit/simple";
import { subjectName, useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { AWAY, RUNNING, useAgain, type Mine, type Shelf as Shown } from "./api";
import { Bar, Portrait, books, eitan, home, usePercent, type Known, type Mod } from "./simple-parts";
import { Settings } from "./Settings";

/** The subjects of some lessons in the words of the page. */
export const useSubjects = () => {
  const { t, language } = useTexts();
  return (sets: { subject: string }[]) => new Intl.ListFormat(language).format([...new Set(sets.map((s) => subjectName(t, s.subject[0]?.toUpperCase() + s.subject.slice(1))))]);
};

/** Canvas "UmAvatar", "TeAvatar": every AI teacher as a large picture, and one field for a new one. */
export function Shelf({ mod }: { mod: Mod }) {
  const { t } = useTexts(), small = useCompact(), { data, error, again } = useCall<Shown>("/studio/avatars"), known = useCall<Known[]>(mod === "um" ? "/knowledge/admin/avatars" : "/knowledge/known");
  const queue = useCall<{ id: string }[]>(mod === "um" ? "/studio/queue" : ""), runs = useCall<{ id: string; works: boolean }[]>(mod === "um" ? "/studio/runs" : ""), [who, setWho] = useState<"all" | "woman" | "man">("all"), [open, setOpen] = useState<string>(), [one, setOne] = useState<Known>(), subjects = useSubjects();
  useAgain(data?.avatars.some((a) => RUNNING.includes(a.state)), again, 3000);
  useAgain(data && !data.trainer, again, AWAY);
  if (error && !data) return <Page title={t("studio.simple.title")}><Wrong error={error} again={again} /></Page>;
  if (!data || (!known.data && !known.error)) return <Busy />;
  const all = (known.data ?? []).filter((k) => k.avatar === "eitan" && who !== "woman"), mine = data.avatars.filter((a) => who === "all" || a.look === who), waits = queue.data?.length ?? 0, allowed = runs.data?.length ?? 0;
  return (
    <Page title={t("studio.simple.title")} act={mod === "um" && <Views label={t("studio.simple.show")} value={who} set={setWho} options={(["all", "woman", "man"] as const).map((v) => ({ value: v, label: t(`studio.simple.show.${v}`) }))} />}>
      {waits > 0 && <Note kind="warn" icon="clock" title={t("studio.simple.queue", { n: waits })} act={<Btn kind="primary" small href={home("um", "asked")}>{t("studio.simple.look_at")}</Btn>} />}
      {!waits && allowed > 0 && <Note kind="info" icon="sync" title={t("studio.run.many", { n: allowed })} act={<Btn small href={home("um", "asked")}>{t("studio.simple.look_at")}</Btn>} />}
      {!data.trainer && <Note kind="info" title={t("studio.simple.away")} />}
      <div className="av-shelf">
        <Cards n={all.length + mine.length < 2 ? 2 : 3} phone={2} list label={t("studio.simple.title")}>
          {all.map((k) => (
            <li key={k.avatar}>
              <Tile none className="av-card" onClick={() => setOne(k)}>
                <Portrait name={k.name} url={eitan} />
                <span className="av-card__t"><span className="sf-name" dir="auto">{k.name}</span><span className="sf-quiet">{subjects(k.sets) || t("studio.lessons.none")}</span><Say>{t("studio.state.ready")}</Say></span>
              </Tile>
            </li>
          ))}
          {mine.map((a) => <li key={a.id}><OwnOne a={a} open={() => (a.state === "ready" ? setOpen(a.id) : go(home(mod, a.id)))} /></li>)}
          <li><Tile mid className="av-new" onClick={() => go(home(mod, "new"))}><span className="sf-badge" style={{ width: small ? 56 : 84, height: small ? 56 : 84, borderRadius: 20, background: "var(--sf-acc)", color: "#fff" }}><Ic name="plus" size={small ? 28 : 40} /></span><span className="sf-name">{t("studio.new")}</span><span className="sf-quiet">{t("studio.simple.one_picture")}</span></Tile></li>
        </Cards>
      </div>
      {mod === "um" && <div className="av-row av-row--start"><Link href="/studio/queue">{t("studio.everyone.title")}</Link><Link href={home("um", "leads")}>{t("studio.leads.title")}</Link></div>}
      {open && <Settings id={open} mod={mod} onClose={() => (setOpen(undefined), again())} />}
      {one && <EitanSheet of={one} mod={mod} onClose={() => setOne(undefined)} />}
    </Page>
  );
}

function OwnOne({ a, open }: { a: Mine; open: () => void }) {
  const { t } = useTexts(), running = RUNNING.includes(a.state), percent = usePercent(), ready = a.state === "ready";
  return (
    <Tile none className="av-card" onClick={open}>
      <Portrait avatar={a.id} path={a.face} name={a.name} grey={!ready} />
      <span className="av-card__t">
        <span className="sf-name" dir="auto">{a.name}</span>
        {running ? <><span className="sf-quiet">{t(`studio.state.${a.state}`)}, {percent(a.percent)}</span><Bar percent={a.percent} label={t("studio.progress")} /></>
          : a.waiting ? <Say kind="wait">{t("studio.request.waiting")}</Say>
          : <Say kind={ready ? "good" : a.state === "failed" ? "bad" : "warn"}>{t(ready && a.practice ? "studio.state.ready_practice" : `studio.state.${a.state}`)}</Say>}
      </span>
    </Tile>
  );
}

/** The AI teacher of every school: what is known here, and where the rest is set. */
function EitanSheet({ of, mod, onClose }: { of: Known; mod: Mod; onClose: () => void }) {
  const { t } = useTexts(), subjects = useSubjects();
  return (
    <Sheet title={of.name} sub={t("studio.state.ready")} width={760} onClose={onClose} foot={<Btn kind="primary" onClick={onClose}>{t("kit.close")}</Btn>}>
      <div className="av-half">
        <Portrait name={of.name} url={eitan} />
        <OneFold>
          <Lines label={of.name}>
            <Fold icon="book" label={t("studio.simple.teaches")} value={subjects(of.sets) || t("studio.lessons.none")}>
              {of.sets.length > 0 ? <Lines>{of.sets.slice(0, 8).map((s) => <Line key={s.name + s.language} name={s.name} sub={[t("studio.simple.grade", { grade: s.grade }), t(`studio.language.${s.language}`)].join(", ")} />)}</Lines> : <None icon="book" title={t("studio.lessons.none")} />}
            </Fold>
            <Line icon="file" name={t("studio.simple.document")} sub={t("studio.simple.document_sub")} href={books(mod)} />
            <Line icon="sliders" name={t("studio.simple.settings")} sub={t("studio.simple.settings_sub")} href={mod === "um" ? "/um/ai" : "/te/lesson"} />
            <Fold icon="sync" label={t("studio.simple.version")} value={t("studio.simple.version_now")}><Quiet>{t("studio.simple.version_text")}</Quiet></Fold>
          </Lines>
        </OneFold>
      </div>
    </Sheet>
  );
}
