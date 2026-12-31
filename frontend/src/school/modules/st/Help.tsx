import { Chips } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { change, SIZES, SPEEDS, useAccess, type Captions, type Part } from "../access/store";

/** The choices of module 8 (accessibility) in the words of this module. They are the student's own, on every page and every device. */
export function useHelp() {
  const { t } = useTexts();
  const { settings } = useAccess();
  const set = (part: Part) => change(part, { saved: t("st.help.saved"), failed: t("st.help.failed") });
  return { settings, set, caption: (captions: Partial<Captions>) => set({ captions }) };
}
const named = (n: number) => String(n).replace(".", "_");

export function Size({ label, value, set }: { label: string; value: number; set: (n: number) => void }) {
  const { t } = useTexts();
  return <div className="st-choice"><small>{label}</small><Chips label={label} value={String(value)} options={SIZES.map((n) => ({ value: String(n), label: t(`st.size.${named(n)}`) }))} set={(v) => set(Number(v))} /></div>;
}
/** How the captions look. */
export function CaptionLook() {
  const { t } = useTexts();
  const { settings: s, caption } = useHelp();
  return (
    <>
      <Size label={t("st.cap.size")} value={s.captions.size} set={(size) => caption({ size })} />
      <div className="st-choice"><small>{t("st.cap.colour")}</small><Chips label={t("st.cap.colour")} value={s.captions.colour} set={(colour) => caption({ colour })} options={(["light", "yellow", "dark"] as const).map((c) => ({ value: c, label: t(`st.colour.${c}`) }))} /></div>
      <div className="st-choice"><small>{t("st.cap.place")}</small><Chips label={t("st.cap.place")} value={s.captions.place} set={(place) => caption({ place })} options={(["bottom", "top"] as const).map((p) => ({ value: p, label: t(`st.place.${p}`) }))} /></div>
    </>
  );
}
export function Speed() {
  const { t } = useTexts();
  const { settings: s, set } = useHelp();
  return <div className="st-choice"><small>{t("st.speed")}</small><Chips label={t("st.speed")} value={String(s.speech)} set={(v) => set({ speech: Number(v) })} options={SPEEDS.map((n) => ({ value: String(n), label: t(`st.speed.${named(n)}`) }))} /></div>;
}
