import type { Me } from "../../kit/pages";
import { useCall } from "../../kit/api";
import { Btn, Line, Lines, Link, Page, Part, Say, Tile } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong } from "../../kit/ui";
import { printPage, useSpan } from "./offers";

/** Whose sheet it is, and how many points it has. The words are the same as on the paper that the office prints (sm.paper.*): nobody reads one thing here and another there. */
const SHEETS = { students: 6, teachers: 6, parents: 7, others: 3 };
const sheetOf = (me: Me): keyof typeof SHEETS => (me.roles.includes("student") ? "students" : me.roles.includes("guardian") ? "parents" : me.roles.some((r) => r === "teacher" || r === "school_admin") ? "teachers" : "others");

/** What every person of the school may know about the AI teacher and the own data, in simple words and on one page (PDF 9.3). */
export function Notice({ me }: { me: Me }) {
  const { t, language } = useTexts(), span = useSpan(language), who = sheetOf(me), key = who === "others" ? "safety.notice.others" : `sm.paper.${who}`;
  const keep = useCall<{ keep: Record<string, { days: number | null }> }>(who === "parents" ? "/safety/map" : "");
  if (who === "parents" && !keep.data) return keep.error ? <Wrong error={keep.error} again={keep.again} /> : <Busy />;
  const points = Array.from({ length: SHEETS[who] }, (_, i) => t(`${key}.${i + 1}`, { time: span(keep.data?.keep.learning_record?.days ?? 730) }));
  return (
    <Page title={t(`${key}.title`)} act={<Btn icon="print" onClick={() => printPage(language, t(`${key}.title`), points)}>{t("safety.notice.print")}</Btn>}>
      <Tile>
        <Part title={t("safety.notice.know")} right={<Link href="/safety/map">{t("safety.notice.all")}</Link>}>
          <Lines label={t(`${key}.title`)}>{points.map((p) => <Line key={p} icon="ok" name={p} />)}</Lines>
        </Part>
      </Tile>
      <Say kind="off" icon="chat">{t("safety.notice.ask")}</Say>
    </Page>
  );
}
