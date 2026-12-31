import "./simple.css";
import "./studio.css";
import { Fresh } from "./Fresh";
import { One } from "./One";
import { Shelf } from "./Shelf";
import type { Mod } from "./simple-parts";

/** UAvatar for UMaster (/um/avatar) and for the teacher (/te/avatar): the same pages, with the own avatars of each. `id`: "new" or one avatar on its way. */
export function Avatars({ mod, id }: { mod: Mod; id?: string }) {
  if (id === "new") return <Fresh mod={mod} />;
  return id ? <One key={id} id={id} mod={mod} /> : <Shelf mod={mod} />;
}
