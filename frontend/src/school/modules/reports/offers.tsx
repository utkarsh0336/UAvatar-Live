import { useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Btn, Chips, Fold, Line, Lines, Quiet, Sheet } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Wrong, tell } from "../../kit/ui";

export { MyEvening } from "./Evening";

interface Sign {
  kind: "falls" | "away" | "homework" | "again";
  class_id: string;
  class: string;
  topic: string;
  now: number | null;
  before: number | null;
}
/** `<Offered name="reports.Signs" />`: one line for the office, "Worth a look: 3", and the classes in a window. Nothing while nothing stands out. A number with its class, never a student. */
export function Signs() {
  const { t, language } = useTexts(), [open, setOpen] = useState(false), signs = useCall<Sign[]>(`/reports/signs?language=${language}`).data;
  const form = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 0 }), pct = (x: number | null) => (x === null ? "" : form.format(x));
  if (!signs?.length) return null;
  return (
    <>
      <Lines><Line icon="target" name={t("reports.signs")} sub={[...new Set(signs.map((s) => s.class))].join(", ")} onClick={() => setOpen(true)} /></Lines>
      {open && (
        <Sheet title={t("reports.signs")} onClose={() => setOpen(false)} foot={<Btn kind="primary" onClick={() => setOpen(false)}>{t("kit.close")}</Btn>}>
          <Lines>{signs.map((s, i) => <Line key={i} icon="chart" name={t(`reports.sign.${s.kind}`, { name: s.class, topic: s.topic, now: pct(s.now), before: pct(s.before) })} href={`/reports/class/${s.class_id}`} />)}</Lines>
        </Sheet>
      )}
    </>
  );
}

const TIMES = ["15:00", "16:00", "17:00", "18:00", "19:00", "20:00"];
/** `<Offered name="reports.Evening" />`: when the reports of the day go up by themselves, as one line that opens. Stands inside a list of lines. */
export function Evening() {
  const { t } = useTexts(), { data, again } = useCall<{ at: string; on: boolean }>("/reports/evening"), [wrong, setWrong] = useState<Refused>();
  if (!data) return null;
  const choose = (v: string) => void call("PUT", "/reports/evening", { at: v || data.at, on: !!v }).then(() => (setWrong(undefined), tell(t("reports.evening_kept"), "good"), again()), setWrong);
  return (
    <Fold icon="clock" label={t("reports.evening")} value={data.on ? data.at : t("reports.evening_off")}>
      <Chips label={t("reports.evening_at")} value={data.on ? data.at : ""} set={choose} options={[...[...new Set([...TIMES, data.at])].sort().map((x) => ({ value: x, label: x })), { value: "", label: t("reports.evening_off") }]} />
      <Quiet>{t("reports.evening_about")}</Quiet>
      <Wrong error={wrong} />
    </Fold>
  );
}
