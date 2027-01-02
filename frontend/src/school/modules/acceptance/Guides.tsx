import { useState, type ReactNode } from "react";
import { useCall } from "../../kit/api";
import { PAGES, type Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Notice, PageHead, Tabs, Wrong } from "../../kit/ui";
import { blocks, parts } from "./read";

type Who = "teacher" | "office" | "admin" | "student" | "parents";
const WHO: Who[] = ["teacher", "office", "admin", "student", "parents"];
interface Guide {
  who: Who;
  asked: string;
  language: string;
  text: string;
}

/** The guide of a person's own work opens first. */
export const own = (me: Me): Who => (me.roles.includes("platform_admin") ? "admin" : me.roles.includes("school_admin") ? "office" : me.roles.includes("teacher") ? "teacher" : me.roles.includes("guardian") ? "parents" : "student");

/** 16.2, first version: five short guides, written in docs/school/papers/guides. The service cuts them to the modules that this app has (guide.py). Students and parents get only their own. */
export function Guides({ me }: { me: Me }) {
  const { t } = useTexts();
  const [at, setAt] = useState<Who>(own(me)), alone = at === "student" || at === "parents" ? !me.roles.some((r) => r === "teacher" || r === "school_admin" || r === "platform_admin") : false;
  return (
    <div className="acc">
      <PageHead title={t("acceptance.guides.title")} text={alone ? undefined : t("acceptance.guides.lead")}>
        <Button onClick={() => window.print()}>{t("acceptance.guides.print")}</Button>
      </PageHead>
      {alone ? <One who={at} me={me} /> : <Tabs label={t("acceptance.guides.which")} at={at} onAt={setAt} tabs={WHO.map((w) => ({ id: w, label: t(`acceptance.guides.${w}`), panel: w === at ? <One who={w} me={me} /> : null }))} />}
    </div>
  );
}

function One({ who, me }: { who: Who; me: Me }) {
  const { t, language } = useTexts();
  const { data, error, again } = useCall<Guide>(`/acceptance/guides/${who}?language=${language}`);
  if (error) return <Wrong error={error} again={again} />;
  if (!data || data.who !== who || data.asked !== language) return <Busy />;
  return (
    <div className="acc">
      {data.language !== data.asked && <Notice title={t("acceptance.guides.english")} />}
      <article className="acc-guide" lang={data.language} dir={data.language === "en" ? "ltr" : "rtl"}>
        {blocks(data.text).map((b, i) => {
          if ("items" in b) {
            const List = b.kind;
            return <List key={i}>{b.items.map((item, k) => <li key={k}>{words(item, me)}</li>)}</List>;
          }
          const Tag = b.kind;
          return <Tag key={i}>{words(b.text, me)}</Tag>;
        })}
      </article>
    </div>
  );
}

/** The name of a page is a link where this person may open it, otherwise only its name. `code` stays left to right. */
function words(text: string, me: Me): ReactNode[] {
  return parts(text).map((part, i) => {
    if (typeof part === "string") return part;
    if ("code" in part) return <bdi key={i}><code dir="ltr">{part.code}</code></bdi>;
    const open = PAGES.some((p) => p.path === part.path && p.roles.some((r) => me.roles.includes(r)));
    return open ? <a key={i} href={link(part.path)}>{part.name}</a> : <b key={i}>{part.name}</b>;
  });
}
