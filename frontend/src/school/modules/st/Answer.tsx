import { useId, useState } from "react";
import { Btn, Ic, Views } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Said } from "../classroom/offers";
import { drawn, scaleOf, useDrawnName } from "./pictures";
import type { Draft, Given, Item } from "./paper";
import type { useVoice } from "./voice";

/** "Solve: 3x + 5 = 20": the formula large, the words below it. Every other question stays as it is. */
function parted(text: string): { large: string; small?: string } {
  const m = /^([^:]+):\s*([^:]*=[^:]*)$/.exec(text);
  return m && !/\p{L}{2}/u.test(m[2]) ? { large: m[2], small: m[1] } : { large: text };
}
export function Asked({ text }: { text: string }) {
  const { large, small } = parted(text);
  return <div className="st-asked" data-long={large.length > 90 ? "very" : large.length > 26 || undefined}><p dir="auto"><Said text={large} /></p>{small && <small dir="auto">{small}</small>}{small && scaleOf(large)}</div>;
}

/** An answer to read: the option, the number, the words, the pairs. */
export function Answered({ item, given: g }: { item: Item; given: Given }) {
  const name = useDrawnName(), options = item.body.options ?? [], right = item.body.right ?? [];
  if (item.kind === "one" || item.kind === "picture") return <b dir="auto"><Said text={name(options[g.choice ?? -1] ?? "")} /></b>;
  if (item.kind === "many") return <b dir="auto">{(g.choices ?? []).map((c) => <span key={c} className="st-own__one"><Said text={options[c] ?? ""} /></span>)}</b>;
  if (item.kind === "match") return <b>{(item.body.left ?? []).map((l, i) => <span key={l} className="st-own__one"><Said text={l} /> <Ic name="right" size={16} className="sf-go" /> <Said text={right[g.pairs?.[i] ?? -1] ?? ""} /></span>)}</b>;
  return <b dir="auto"><Said text={g.value ?? g.text ?? ""} /></b>;
}

/** All ways to answer one question, large. Nothing is chosen beforehand. */
export function Answer({ item, draft, put, voice }: { item: Item; draft: Draft; put: (d: Draft) => void; voice: ReturnType<typeof useVoice> }) {
  const { t } = useTexts();
  const id = useId(), name = useDrawnName(), g = draft.given, options = item.body.options ?? [], [speaks, setSpeaks] = useState(false), [hearing, setHearing] = useState(false), [nothing, setNothing] = useState(false);
  if (item.kind === "one" || item.kind === "picture" || item.kind === "many") {
    const many = item.kind === "many", press = (i: number, on: boolean) => put({ way: item.kind === "picture" ? "picture" : "text", given: many ? { choices: on ? g.choices!.filter((c) => c !== i) : [...(g.choices ?? []), i].sort() } : { choice: i } });
    return (
      <div className="st-options" data-n={options.length} data-long={options.some((o) => name(o).length > 24) || undefined} role="group" aria-label={t(many ? "st.play.press_many" : "st.play.press")}>
        {options.map((o, i) => {
          const on = many ? !!g.choices?.includes(i) : g.choice === i;
          return <button key={i} type="button" className="sf-card sf-tap st-option" aria-pressed={on} onClick={() => press(i, on)}>{drawn(o)}<b dir="auto"><Said text={name(o)} /></b>{on && <i><Ic name="check" size={20} weight={2.8} /></i>}</button>;
        })}
      </div>
    );
  }
  if (item.kind === "match") {
    const left = item.body.left ?? [], right = item.body.right ?? [], pairs = g.pairs ?? left.map(() => -1);
    return (
      <div className="sf-card st-match">
        {left.map((l, i) => (
          <div key={l} role="group" aria-label={l}>
            <b dir="auto"><Said text={l} /></b>
            <span className="sf-chips">{right.map((r, j) => <button key={j} type="button" className="sf-chip" aria-pressed={pairs[i] === j} onClick={() => put({ way: "text", given: { pairs: pairs.map((p, k) => (k === i ? j : p)) } })}><Said text={r} /></button>)}</span>
          </div>
        ))}
      </div>
    );
  }
  const text = item.kind === "text", now = (text ? g.text : g.value) ?? "", write = (v: string, way: Draft["way"]) => put({ way, given: text ? { text: v } : { value: v } });
  const hear = async () => {
    if (hearing) return voice.stop();
    setHearing(true);
    const heard = await voice.listen();
    setHearing(false);
    setNothing(!heard);
    if (heard) write(heard, "voice");
  };
  return (
    <>
      {voice.hears && <Views label={t("st.play.how")} value={speaks ? "speak" : "type"} options={[{ value: "type", label: t("st.play.type") }, { value: "speak", label: t("st.play.speak") }]} set={(v) => setSpeaks(v === "speak")} />}
      {speaks && voice.hears ? (
        <div className="sf-card sf-card--mid st-field">
          <span className="sf-quiet" role="status">{t(hearing ? "st.said.listens" : nothing ? "st.play.not_heard" : now ? "st.play.heard" : "st.play.say")}</span>
          {now && !hearing && <b className="st-heard" dir="auto">{now}</b>}
          <Btn icon={hearing ? "check" : "mic"} round large onClick={() => void hear()}>{t(hearing ? "st.call.done" : now ? "st.play.say_again" : "st.play.speak")}</Btn>
          {voice.hears === "school" && <small className="sf-quiet">{t("st.play.ear")}</small>}
        </div>
      ) : (
        <div className="sf-card st-field">
          <label className="ks-hidden" htmlFor={id}>{t("st.play.yours")}</label>
          {text ? <textarea id={id} className="uav-input st-area" dir="auto" maxLength={1000} placeholder={t("st.play.yours")} value={now} onChange={(e) => write(e.target.value, "text")} />
            : <input id={id} className="uav-input st-number" dir="ltr" autoComplete="off" maxLength={60} placeholder={t("st.play.yours")} value={now} onChange={(e) => write(e.target.value, "text")} />}
        </div>
      )}
    </>
  );
}
