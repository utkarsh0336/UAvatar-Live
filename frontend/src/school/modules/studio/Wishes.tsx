import { call } from "../../kit/api";
import { Chips, OnOff, Quiet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Wrong } from "../../kit/ui";
import type { Detail } from "./api";
import { useDo } from "./simple-parts";

const PIECES = ["shirt", "jacket", "sweater"], COLOURS = ["navy", "blue", "grey", "red"]; // as the service takes them: no green and no white, they would vanish before the green wall and beside the stylus

/** "shirt navy" in the words of the page; "" is what the person in the picture wears. */
export const useWorn = () => {
  const { t } = useTexts();
  return (clothes: string) => {
    const [piece, colour] = clothes.split(" ");
    return piece && colour ? t("studio.wear.worn", { piece: t(`studio.wear.${piece}`), colour: t(`studio.wear.${colour}`) }) : t("studio.simple.as_picture");
  };
};

/** What the avatar wears: first the piece, then its colour. `other`: only other clothes than in the picture. */
export function Wear({ value, set, other }: { value: string; set: (clothes: string) => void; other?: boolean }) {
  const { t } = useTexts(), [piece = "", colour = ""] = value.split(" ");
  return (
    <>
      <Chips label={t("studio.wear")} value={piece} set={(p) => set(p && `${p} ${colour || COLOURS[0]}`)} options={[...(other ? [] : [{ value: "", label: t("studio.simple.as_picture") }]), ...PIECES.map((p) => ({ value: p, label: t(`studio.wear.${p}`) }))]} />
      {piece && <Chips label={t("studio.wear.colour")} value={colour} set={(c) => set(`${piece} ${c}`)} options={COLOURS.map((c) => ({ value: c, label: t(`studio.wear.${c}`) }))} />}
    </>
  );
}

/** Its maker lets the own school use it. An avatar of UAvatar itself is in no school, and a practice one serves only a practice school: then the sentence says why. */
export function InClass({ a, set }: { a: Detail; set: (a: Detail) => void }) {
  const { t } = useTexts(), { wrong, busy, run } = useDo();
  if (!a.may_use) return <Quiet>{t(a.known_as ? "studio.simple.no_school" : a.practice ? "studio.simple.no_class" : "studio.ready.no_class.why")}</Quiet>;
  return (
    <>
      <OnOff icon="users" name={t("studio.class.may")} sub={t(a.practice ? "studio.class.practice" : a.in_use ? "studio.class.on" : "studio.class.off")} on={a.in_use} disabled={busy}
        set={(on) => void run(() => call<Detail>("PUT", `/studio/avatars/${a.id}/in-class`, { on }).then(set))} />
      <Wrong error={wrong} />
    </>
  );
}
