import { Offered } from "../../kit/offers";
import type { Page } from "../../kit/pages";

/** The Knowledge base and UAvatar in this module: the same pages for every role that has them (modules/library/offers.tsx, modules/studio/offers.tsx). */
export const shared: Page[] = [
  { path: "/sm/books", title: "sm.books", roles: ["school_admin"], view: ({ me }) => <Offered name="library.Books" me={me} mod="sm" /> },
  { path: "/sm/books/:id", title: "sm.books", roles: ["school_admin"], view: ({ me, params }) => <Offered name="library.Books" me={me} mod="sm" id={params.id} /> },
];
