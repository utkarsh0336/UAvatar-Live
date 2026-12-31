import { useState, type ReactNode } from "react";
import type { IcName } from "../../kit/icons";
import { Languages } from "../../kit/Frame";
import { Btn, Chips, Ic, Line, Lines, OnOff, Page, Stage, Switch } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Captions } from "../access/offers";
import { TIMES } from "../access/store";
import { CaptionLook, Size, Speed, useHelp } from "./Help";

type Open = "" | "text" | "captions" | "read" | "more";

/** Canvas "StSettings", "StCaps", "StBig": what makes it easier to see, hear and answer. Every choice works at once, and the picture beside it shows it. */
export function Settings() {
  const { t } = useTexts();
  const { settings: s, set, caption } = useHelp();
  const [open, setOpen] = useState<Open>("");
  const row = (key: Open, icon: IcName, name: string, right: ReactNode, inside: ReactNode) => (
    <>
      <Line icon={icon} name={name} right={<>{right}<Btn kind="ghost" small icon="sliders" label={`${name}: ${t("st.set.choose")}`} aria-expanded={open === key} onClick={() => setOpen(open === key ? "" : key)} /></>} />
      {open === key && <div className="st-set">{inside}</div>}
    </>
  );
  const time = String(s.more_time).replace(".", "_");
  return (
    <Page title={t("st.set.title")}>
      <div className="st-settings">
        <section className="sf-card">
          <Lines label={t("st.set.title")} grow={!open}>
            <Line icon="globe" name={t("st.set.language")} right={<Languages />} />
            {row("text", "text", t("st.set.text"), <Switch label={t("st.set.text")} on={s.text_size > 1} set={(on) => set({ text_size: on ? 1.25 : 1 })} />, <Size label={t("st.cap.size")} value={s.text_size} set={(text_size) => set({ text_size })} />)}
            <OnOff icon="contrast" name={t("st.set.contrast")} on={s.contrast} set={(contrast) => set({ contrast })} />
            {row("captions", "caption", t("st.cap.title"), <Switch label={t("st.cap.title")} on={s.captions.on} set={(on) => caption({ on })} />, <CaptionLook />)}
            {row("read", "sound", t("st.set.read"), <span className="st-now">{t(`st.speed.${String(s.speech).replace(".", "_")}`)}</span>, <><Speed /><p className="sf-quiet">{t("st.set.read_where")}</p></>)}
            {row("more", "help", t("st.set.more"), null, (
              <>
                <OnOff name={t("st.set.simple")} sub={t("st.set.simple_sub")} on={s.simple} set={(simple) => set({ simple })} />
                <OnOff name={t("st.set.sounds")} sub={t("st.set.sounds_sub")} on={s.captions.sounds} set={(sounds) => caption({ sounds })} />
                <div className="st-choice"><small>{t("st.set.time")}</small><Chips label={t("st.set.time")} value={time} set={(v) => set({ more_time: v === "null" ? null : Number(v.replace("_", ".")) })} options={TIMES.map((n) => String(n).replace(".", "_")).map((n) => ({ value: n, label: t(`st.time.${n}`) }))} /></div>
                <p className="st-links"><a href="#/access">{t("st.set.all")}</a><a href="#/languages">{t("st.set.words")}</a><a href="#/box/answers">{t("st.set.device")}</a></p>
              </>
            ))}
          </Lines>
        </section>
        <div className="st-try" data-place={s.captions.place}>
          <Stage fill x={50} size={1.6} lines={["3x + 5 = 20", "3x = 15", { gold: "x = 5" }]} />
          <span className="st-try__say"><Captions text={t("st.set.example")} /></span>
          {!s.captions.on && <span className="st-try__off"><Ic name="caption" size={18} />{t("st.set.off")}</span>}
        </div>
      </div>
    </Page>
  );
}
