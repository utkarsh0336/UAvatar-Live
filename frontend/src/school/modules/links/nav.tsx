import { Refused } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { link } from "../../kit/router";
import { useTexts } from "../../kit/texts";

/** UAvatar's admin, who has no school of his own. */
export const isAdmin = (me: Me) => me.roles.includes("platform_admin") && !me.roles.includes("school_admin");
export const refused = (e: unknown) => (e instanceof Refused ? e : new Refused(0, { say: String(e), do: "", code: "mistake" }));

/** The four parts of this module, as a row of links at the top of each page. */
export function Nav({ me, at }: { me: Me; at: string }) {
  const { t } = useTexts();
  const parts = [
    { path: "/links", label: t("links.nav.start") },
    { path: "/links/keys", label: t("links.nav.keys") },
    { path: "/links/docs", label: t("links.nav.docs") },
    ...(isAdmin(me) ? [] : [{ path: "/links/lists", label: t("links.nav.lists") }, { path: "/links/accounts", label: t("links.nav.accounts") }]),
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
