import { useEffect, useState, type DragEvent } from "react";
import { call, useCall } from "../../kit/api";
import type { Me } from "../../kit/pages";
import { go, link } from "../../kit/router";
import { Btn, Cards, Find, Go, Ic, Link, None, Note, Page, Quiet, Say, Tile, useCompact } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Busy, Wrong, tell } from "../../kit/ui";
import { Sign, useDo, usePlace, useStands, type Choices, type Folder, type Mod, type Thing } from "./parts";
import { FileWindow, FolderWindow, ForWindow, GoneWindow, LinkWindow, MoreWindow, MoveWindow, NewWindow, RenameWindow, UploadWindow, WaitWindow, type Around, type Win } from "./windows";
import "./library.css";

/** What a search asks for: only when nobody has typed for a moment. */
function useSlow(value: string) {
  const [slow, setSlow] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(value), value ? 250 : 0);
    return () => clearTimeout(timer);
  }, [value]);
  return value ? slow : "";
}
const OLD = { um: "/knowledge", sm: "/knowledge/material", te: "/knowledge/material" };

/** Canvas "SmBooks", "UmBooks", "TeBooks": folders in folders and files, one window for each file, and what an AI teacher may teach from. */
export function Books({ mod, id }: { me: Me; mod: Mod; id?: string }) {
  const { t } = useTexts(), small = useCompact(), place = usePlace(), at = id || "top", base = `/${mod}/books`;
  const { data, error, again } = useCall<Folder>(`/library/folders/${encodeURIComponent(at)}`), choices = useCall<Choices>("/library/choices");
  const [words, setWords] = useState(""), q = useSlow(words.trim()), found = useCall<Thing[]>(q ? `/library/find?q=${encodeURIComponent(q)}` : ""), [win, open] = useState<Win>(), { wrong, run } = useDo();
  const things = q ? found.data : data?.things, moving = things?.some((x) => x.reading === "reading" || x.given.some((g) => g.state === "reading")), foundAgain = found.again;
  const changed = () => (again(), q && foundAgain());
  useEffect(() => setWords(""), [at]);
  useEffect(() => { // what is being read is ready in a moment
    if (!moving) return;
    const timer = setInterval(() => (again(), q && foundAgain()), 2500);
    return () => clearInterval(timer);
  }, [moving, again, foundAgain, q]);
  const wall = error ?? choices.error;
  if (wall && !data) return <Page title={t("library.title")}><Wrong error={wall} again={again} />{at !== "top" && <Link href={base}>{t("library.to_top")}</Link>}</Page>;
  if (!data || !choices.data) return <Busy />;
  const bin = at === "bin" && !q, last = data.path[data.path.length - 1], up = data.path[data.path.length - 2], path = (x: { id: string }) => (x.id === "top" ? base : `${base}/${x.id}`);
  const to = data.may_add ? { id: at, name: place(last) } : mod === "te" ? { id: "mine", name: t("library.place.mine") } : { id: "top", name: place(data.path[0]) };
  const around: Around = { mod, choices: choices.data, to, inherited: data.may_add ? data : { subject: "", grade: null, language: "" }, open, changed };
  const list = things ?? [], span = small ? 2 - (list.length % 2) : 4 - (list.length % 4), adds = !q && data.may_add;
  const add = <Btn kind="primary" icon="plus" onClick={() => open({ is: "new" })}>{t("library.new")}</Btn>;
  const search = <Find label={t("library.find")} value={words} set={setWords} />;
  const drop = (to?: Thing) => ({
    onDragOver: (e: DragEvent<HTMLElement>) => (e.preventDefault(), (e.currentTarget.dataset.over = "true")),
    onDragLeave: (e: DragEvent<HTMLElement>) => void delete e.currentTarget.dataset.over,
    onDrop: (e: DragEvent<HTMLElement>) => {
      e.preventDefault();
      delete e.currentTarget.dataset.over;
      const files = [...e.dataTransfer.files], held = e.dataTransfer.getData("text/x-library");
      if (files.length) open({ is: "upload", files, to: to && { id: to.id, name: place(to) } });
      else if (held && to && held !== to.id) void run(() => call("PATCH", `/library/items/${held}`, { at: to.id })).then((ok) => ok && (tell(t("library.done.moved_in", { name: place(to) })), changed()));
    },
  });
  return (
    <Page title={t("library.title")} act={!small && <><div className="lib-head">{search}</div>{add}</>}>
      <div className="lib-bar">
        {small && up && !q && <Btn kind="ghost" icon="prev" href={path(up)} label={t("library.one_up")} />}
        <nav className="lib-way" aria-label={t("library.way")}>
          <ol>{q ? <li><h2 role="status">{t("library.found", { n: list.length })}</h2></li> : (small ? [last] : data.path).map((x) => <li key={x.id}>{x === last ? <h2 aria-current="page" dir="auto">{place(x)}</h2> : <><a href={link(path(x))} dir="auto">{place(x)}</a><Go /></>}</li>)}</ol>
        </nav>
        {!bin && <Btn kind="ghost" icon="bin" href={`${base}/bin`}>{t("library.place.bin")}</Btn>}
      </div>
      {small && <div>{search}</div>}
      <Wrong error={wrong ?? found.error} />
      {data.waiting > 0 && !bin && <Note kind="warn" icon="file" title={t("library.wait", { n: data.waiting })} act={<Btn kind="primary" small onClick={() => open({ is: "wait" })}>{t("library.look")}</Btn>} />}
      {!list.length && !adds ? (q && !found.data ? <Busy /> : <None icon={bin ? "bin" : q ? "search" : "folder"} title={t(bin ? "library.bin_empty" : q ? "library.found_none" : "library.folder_empty")} />) : (
        <Cards n={4} phone={2} grow list label={q ? t("library.found", { n: list.length }) : place(last)}>
          {list.map((x) => <Cell key={x.id} x={x} mod={mod} open={open} drop={drop(x)} go={() => (x.binned_at ? open({ is: "more", of: x }) : x.kind === "folder" ? go(path(x)) : open({ is: "file", of: x }))} />)}
          {adds && <li className="lib-drop" style={{ "--span": span } as never} {...drop()}><button type="button" onClick={() => open({ is: "upload", files: [] })}><Ic name="upload" size={22} /><span>{t(small ? "library.add" : "library.drop")}</span></button></li>}
        </Cards>
      )}
      {at === "top" && !q && <Link href={OLD[mod]}>{t(mod === "um" ? "library.old_admin" : "library.old_material")}</Link>}
      {bin && list.length > 0 && <Quiet>{t("library.bin_days", { n: choices.data.bin_days })}</Quiet>}
      {small && !bin && <div className="lib-float">{add}</div>}
      {win?.is === "new" && <NewWindow {...around} />}
      {win?.is === "folder" && <FolderWindow {...around} />}
      {win?.is === "link" && <LinkWindow {...around} />}
      {win?.is === "upload" && <UploadWindow {...around} win={win} />}
      {win?.is === "file" && <FileWindow {...around} of={win.of} />}
      {win?.is === "more" && <MoreWindow {...around} of={win.of} />}
      {win?.is === "rename" && <RenameWindow {...around} of={win.of} />}
      {win?.is === "for" && <ForWindow {...around} of={win.of} />}
      {win?.is === "move" && <MoveWindow {...around} of={win.of} />}
      {win?.is === "gone" && <GoneWindow {...around} of={win.of} />}
      {win?.is === "wait" && <WaitWindow {...around} />}
    </Page>
  );
}

function Cell({ x, mod, open, go, drop }: { x: Thing; mod: Mod; open: (w: Win) => void; go: () => void; drop: object }) {
  const { t } = useTexts(), place = usePlace(), stands = useStands(mod)(x), folder = x.kind === "folder", name = place(x);
  const foot = folder ? (x.files ? t("library.files", { n: x.files }) : t("library.empty")) : x.binned_at ? "" : (stands?.text ?? t("library.is.free"));
  return (
    <li className="lib-cell" draggable={x.mine && !x.binned_at} onDragStart={(e) => e.dataTransfer.setData("text/x-library", x.id)} {...(folder && x.mine && !x.binned_at ? drop : {})}>
      <Tile mid onClick={go}>
        <Sign of={x} />
        <span className="sf-name" dir="auto">{name}</span>
        {stands && !x.binned_at ? <Say kind={stands.kind} icon={stands.icon}>{stands.text}</Say> : foot && <span className="sf-quiet">{foot}</span>}
      </Tile>
      {x.mine && <Btn kind="ghost" icon="dots" className="lib-dots" label={t("library.more", { name })} onClick={() => open({ is: "more", of: x })} />}
    </li>
  );
}
