import { useEffect, useRef, useState, type DragEvent } from "react";
import { call, upload, useCall } from "../../kit/api";
import { go, link, newTab } from "../../kit/router";
import { Badge, Btn, Chips, Fold, Ic, Lines, Link, Note, Page, Quiet, Say, Sheet, Tag, useCompact, type Choice } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Check, TextInput, Wrong } from "../../kit/ui";
import { AWAY, useAgain, type Detail, type Shelf, type Upload } from "./api";
import { Ahead, Portrait, eitan, home, useDo, type Mod } from "./simple-parts";
import { Wear, useWorn } from "./Wishes";
import { Erase } from "./Settings";

const PICTURES = ".jpg,.jpeg,.png,.webp,.heic", MOST = 25_000_000; // as the service takes them: 25,000,000 bytes, and 1,024 pixels on the longer side
const LEAST = 1024;

/** Canvas "UmAvatarNew", "UmAvatarForm": one picture, a name, who it is, and one button. With `draft`: it was made already, and its picture was not good. */
export function Fresh({ mod, draft, load }: { mod: Mod; draft?: Detail; load?: () => void }) {
  const { t, language } = useTexts(), small = useCompact(), { data: shelf, error, again } = useCall<Shelf>("/studio/avatars"), { wrong, busy, run } = useDo(), [say, setSay] = useState("");
  const [file, setFile] = useState<File>(), [sample, setSample] = useState(false), [url, setUrl] = useState(""), [size, setSize] = useState(0), [over, setOver] = useState(false);
  const [name, setName] = useState(""), [who, setWho] = useState<"ai" | "real">(), [look, setLook] = useState<"woman" | "man">(), [adult, setAdult] = useState(false), [rented, setRented] = useState(false), [paper, setPaper] = useState<File>();
  const [clothes, setClothes] = useState(""), worn = useWorn(), [make, setMake] = useState(false), [gone, setGone] = useState(false), pick = useRef<HTMLInputElement>(null), form = useRef<HTMLInputElement>(null);
  useAgain(shelf && !shelf.trainer, again, AWAY);
  useEffect(() => {
    if (!file) return setUrl("");
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  const old = draft?.photos[0], full = !!file || sample || !!old, me = mod === "te";

  const forgetSample = () => sample && (setSample(false), setWho(undefined), setLook(undefined), setAdult(false)); // what was known of the practice person says nothing about the next one
  const take = (f?: File) => {
    setOver(false);
    if (!f) return;
    if (f.size > MOST) return setSay(t("problem.too_large"));
    setSay("");
    setSize(0);
    forgetSample();
    setFile(f);
  };
  const drop = (e: DragEvent) => (e.preventDefault(), take(e.dataTransfer.files[0]));
  const another = () => (setFile(undefined), forgetSample(), setSay(""), old ? pick.current?.click() : undefined);
  const invented = () => (setFile(undefined), setSample(true), setMake(false), setSay(""), setWho("ai"), setLook("man"), setAdult(true)); // Eitan: an adult whom the AI made

  const made = (a: Detail) => (draft ? (setFile(undefined), setSample(false), load?.()) : go(home(mod, a.id)));
  const shown = old && !file && !sample; // the picture that is kept already
  const lacks = !full || (shown && old.code) ? "studio.simple.need.picture" : draft ? "" : !name.trim() ? "studio.simple.need.name" : !who ? "studio.simple.need.who" : !look ? "studio.simple.need.look" : !adult ? "studio.simple.need.adult" : who === "real" && !paper ? "studio.simple.need.form" : "";
  const train = () => {
    setSay(lacks && t(lacks));
    if (lacks) return;
    void run(async () => {
      let a = draft ?? (await upload<Detail>("/studio/avatars", who === "real" && paper ? [paper] : [], { name: "consent", fields: { name: name.trim(), language, person: who!, look: look!, adult: String(adult), rented: String(rented && who === "real"), voice_words: "", speed: "1", clothes: who === "ai" ? clothes : "" } }));
      const at = `/studio/avatars/${a.id}`;
      if (file || sample) {
        for (const p of a.photos) await call("DELETE", `${at}/photos/${p.id}`);
        const came = file ? await upload<Upload[]>(`${at}/photos`, [file]) : await call<Upload[]>("POST", `${at}/practice-photos`);
        a = await call<Detail>("GET", at);
        const first = a.photos[0];
        if (file && first && !first.code && !first.place) a = await call<Detail>("PATCH", `${at}/photos/${first.id}`, { place: "head_front" }); // the page asked for one picture from the front
        const bad = came.find((c) => !c.taken);
        if (bad) return setSay(t(`problem.${bad.code || "photo_problem"}`, { n: bad.n ?? 0 })), made(a);
      }
      if (!a.photos.some((p) => p.code)) await call("POST", `${at}/check`);
      made(a);
    });
  };

  const title = draft ? draft.name : t("studio.new"), away = shelf && !shelf.trainer;
  const choice = <T extends string>(values: readonly T[], key: string): Choice<T>[] => values.map((value) => ({ value, label: t(`studio.simple.${key}.${value}`) }));
  return (
    <Page title={title} back={home(mod)}>
      {error && <Wrong error={error} again={again} />}
      <div className="av-two">
        {full ? (
          <div className="av-face">
            {shown ? <Portrait avatar={draft.id} path={old.file} name={draft.name} /> : <img src={sample ? eitan : url} alt={t("studio.simple.chosen")} onLoad={(e) => setSize(sample ? LEAST : Math.max(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight))} onError={() => setSize(0)} />}
            {!shown && <Tag kind="dark" icon="sparkle">{t("kit.ai_teacher")}</Tag>}
            <span className="av-another"><Btn small onClick={another} disabled={busy}>{t("studio.simple.another")}</Btn></span>
          </div>
        ) : (
          <div className="av-put" data-over={over || undefined} onDragOver={(e) => (e.preventDefault(), setOver(true))} onDragLeave={() => setOver(false)} onDrop={drop}>
            <Badge icon="image" size={small ? 60 : 84} />
            <h2>{t("studio.simple.put")}</h2>
            <Quiet>{t("studio.simple.put_sub")}</Quiet>
            <div className="av-row">
              <Btn kind="primary" icon="upload" onClick={() => pick.current?.click()}>{t("studio.simple.choose")}</Btn>
              {!draft && <Btn icon="sparkle" onClick={() => setMake(true)}>{t("studio.simple.make")}</Btn>}
            </div>
          </div>
        )}
        <div className="sf-card">
          {away && <Note kind="info" title={t("studio.no_trainer")}>{t("studio.simple.away_new")}</Note>}
          {size > 0 && size < LEAST && <Note kind="warn" title={t("problem.photo_small", { n: size })} />}
          {shown && old.code && <Note kind="bad" title={t(`problem.${old.code}`, { n: old.n ?? 0 })} />}
          {draft ? <><Quiet>{t("studio.simple.draft")}</Quiet><div><Link href={`/studio/avatar/${draft.id}`}>{t("studio.simple.more")}</Link></div></> : (
            <>
              <TextInput label={t("studio.name")} maxLength={20} autoComplete="off" value={name} onChange={(e) => setName(e.target.value)} />
              <div><p className="av-label">{t("studio.simple.who")}</p><Chips label={t("studio.simple.who")} value={who} set={setWho} options={choice(["ai", "real"] as const, me ? "who_me" : "who")} /></div>
              <div><p className="av-label">{t("studio.simple.look")}</p><Chips label={t("studio.simple.look")} value={look} set={setLook} options={choice(["woman", "man"] as const, "look")} /></div>
              {who && <Check label={t(who === "real" && me ? "studio.simple.adult_me" : "studio.simple.adult")} checked={adult} onChange={(e) => setAdult(e.target.checked)} />}
              {who === "ai" && <><Quiet>{t("studio.simple.no_form")}</Quiet><Lines><Fold icon="image" label={t("studio.wear")} value={worn(clothes)}><Wear value={clothes} set={setClothes} /><Quiet>{t("studio.wear.real")}</Quiet></Fold></Lines></>}
              {who === "real" && (
                <>
                  <div className="av-row av-row--start">
                    <a className="uav-btn uav-btn--secondary ks-btn--small" href={link("/studio/consent-form")} {...newTab}><Ic name="print" size={18} />{t("studio.simple.print")}</a>
                    <Btn kind={paper ? "line" : "soft"} small icon={paper ? "check" : "upload"} onClick={() => form.current?.click()}>{paper ? <bdi>{paper.name}</bdi> : t(me ? "studio.simple.signed_me" : "studio.simple.signed")}</Btn>
                  </div>
                  <Check label={t("studio.simple.rented")} checked={rented} onChange={(e) => setRented(e.target.checked)} />
                </>
              )}
            </>
          )}
          <div className="av-end">
            {who !== "real" && !small && <Ahead />}
            {say ? <Say kind="warn">{say}</Say> : <Wrong error={wrong} />}
            <Btn kind="primary" large wide icon="sparkle" disabled={busy || !shelf?.trainer || (size > 0 && size < LEAST)} onClick={train}>{t(busy ? "studio.simple.train_busy" : "studio.simple.train")}</Btn>
            <Quiet>{t("studio.simple.here")}</Quiet>
            {draft && <Btn kind="ghost" icon="bin" onClick={() => setGone(true)}>{t("studio.simple.delete")}</Btn>}
          </div>
        </div>
      </div>
      <input ref={pick} type="file" hidden accept={PICTURES} aria-label={t("studio.simple.choose")} onChange={(e) => (take(e.target.files?.[0]), (e.target.value = ""))} />
      <input ref={form} type="file" hidden accept=".pdf,.jpg,.jpeg,.png" aria-label={t("studio.consent")} onChange={(e) => (e.target.files?.[0] && setPaper(e.target.files[0]), (e.target.value = ""))} />
      <Sheet open={make} title={t("studio.simple.make")} width={480} onClose={() => setMake(false)} foot={<><Btn onClick={() => setMake(false)}>{t("kit.cancel")}</Btn>{shelf?.practice && <Btn kind="primary" onClick={invented}>{t("studio.simple.sample")}</Btn>}</>}>
        <Quiet>{t("studio.simple.make_later")}</Quiet>
        {shelf?.practice && <Quiet>{t("studio.simple.sample_text")}</Quiet>}
      </Sheet>
      {draft && gone && <Erase a={draft} onClose={() => setGone(false)} onGone={() => go(home(mod))} />}
    </Page>
  );
}
