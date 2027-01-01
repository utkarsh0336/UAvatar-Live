import { useEffect, useId, useRef } from "react";
import { useTexts } from "../../kit/texts";
import { Ic } from "../../kit/simple";
import { Button, Wrong } from "../../kit/ui";
import { link } from "../../kit/router";
import { helper } from "./attention";
import { useHow, usePop } from "./Helper";
import { switchOff, switchOn, useOwn } from "./own";
import "./camera.css";

/** The own picture, as in a mirror. Only this page has it. */
export function OwnPicture() {
  const { t } = useTexts(), own = useOwn(), film = useRef<HTMLVideoElement>(null), { stream } = own;
  useEffect(() => {
    if (film.current) film.current.srcObject = stream ?? null;
  }, [stream]);
  return stream ? <video ref={film} className="cam-own__film" autoPlay muted playsInline aria-label={t("camera.own.picture")} /> : null;
}

/**
 * `<Offered name="camera.Own" session={id} />`: the camera button in the class of a student, and everything behind it. Off until the student presses "Switch on", each time.
 * It looks like the other round buttons of the bar. Where a yes is missing it says which, and no camera can be opened.
 */
export function Own({ session, teacher = "" }: { session: string; teacher?: string }) {
  const { t } = useTexts(), own = useOwn(), { how, lost } = useHow(session, own.step), id = useId(), button = useRef<HTMLButtonElement>(null), pop = useRef<HTMLDivElement>(null);
  const open = usePop(button, pop, id), on = own.step !== "off", name = t(`camera.helper.${helper(teacher)}`), shut = () => pop.current?.hidePopover();
  useEffect(() => () => switchOff(), [session]); // whoever leaves the class takes the camera along
  const over = on && how && !how.live && !how.may;
  useEffect(() => {
    if (over) switchOff();
  }, [over]);
  return (
    <>
      <button type="button" ref={button} className="st-round cam-own" aria-expanded={open} aria-label={t(own.step === "on" ? "camera.own.is_on" : "camera.own.is_off")} data-on={own.step === "on" || undefined}>
        <span><Ic name={on ? "cam" : "camoff"} size={27} weight={1.9} /></span>{t("camera.own.name")}
      </button>
      <div ref={pop} id={id} popover="auto" className="cam-pop" role="dialog" aria-label={t("camera.own.title")}>
        <p className="cam-pop__who"><b>{t("camera.own.title")}</b></p>
        {own.step === "on" ? (
          <>
            <OwnPicture />
            <p className="cam-pop__now" data-does={own.word === "lesson" || own.word === "down" ? "own" : "off"} role="status"><i aria-hidden="true" /><b>{t(`camera.own.sees.${own.word}`)}</b></p>
            <p>{t("camera.own.never")}</p>
            <Button kind="primary" onClick={() => (switchOff(), shut())}>{t("camera.own.off")}</Button>
          </>
        ) : own.step === "opening" ? <p role="status">{t("camera.opening")}</p> : (
          <>
            {own.ended && <Wrong error={own.ended} />}
            {how?.may ? (
              <>
                <p>{t("camera.own.text", { name })}</p>
                <p>{t("camera.own.never")}</p>
                <div className="ks-row"><Button kind="primary" onClick={() => switchOn(session)}>{t("camera.own.on")}</Button><Button onClick={shut}>{t("camera.own.not_now")}</Button></div>
              </>
            ) : <p>{t(lost ? "camera.helper.line_short" : how ? `camera.own.why.${how.why || "camera_attention_off"}` : "kit.loading")}</p>}
          </>
        )}
        <p><a href={link("/camera/sheet")}>{t("camera.sheet.link")}</a></p>
      </div>
    </>
  );
}
