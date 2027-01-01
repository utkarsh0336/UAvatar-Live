import { Refused } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { Btn } from "../../kit/simple";
import { useTexts } from "../../kit/texts";

/** UAvatar's admin, who has no school of his own. */
export const isAdmin = (me: Me) => me.roles.includes("platform_admin") && !me.roles.includes("school_admin");
export const refused = (e: unknown) => (e instanceof Refused ? e : new Refused(0, { say: String(e), do: "", code: "mistake" }));

/** The four parts of this module, as a row of links at the top of each page. */
export function Nav({ me, at }: { me: Me; at: string }) {
  const { t } = useTexts();
  if (!isAdmin(me)) return <div><Btn kind="ghost" icon="prev" href="/links">{t("links.hub.title")}</Btn></div>; // the office has its hub (programs.tsx)
  const parts = [
    { path: "/links", label: t("links.nav.start") },
    { path: "/links/clients", label: t("links.nav.accounts") },
    { path: "/links/keys", label: t("links.nav.keys") },
    { path: "/links/docs", label: t("links.nav.docs") },
  ];
  return (
    <nav className="lk-nav" aria-label={t("links.title")}>
      {parts.map((p) => (
        <a key={p.path} href={link(p.path)} aria-current={p.path === at ? "page" : undefined}>
          {p.label}
        </a>
      ))}
    </nav>
  );
}
