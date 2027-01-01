import "./simple.css";
import "./studio.css";
import { Asked } from "./Asked";
import { Fresh } from "./Fresh";
import { Leads } from "./Leads";
import { One } from "./One";
import { Shelf } from "./Shelf";
import type { Mod } from "./simple-parts";

/** UAvatar for UMaster (/um/avatar) and for the teacher (/te/avatar): the same pages, with the own avatars of each. `id`: "new", one avatar on its way, or for UMaster "asked": who waits for
 *  the yes to a real training, and how far those are that have it. */
export function Avatars({ mod, id }: { mod: Mod; id?: string }) {
  if (id === "new") return <Fresh mod={mod} />;
  if (id === "asked" && mod === "um") return <Asked />;
  if (id === "leads" && mod === "um") return <Leads />;
  return id ? <One key={id} id={id} mod={mod} /> : <Shelf mod={mod} />;
}
