import { useEffect, useState } from "react";
import { call, useCall, type Refused } from "../../kit/api";
import { Badge, Btn, Ic, Quiet, Sheet, Tag, Tile } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { Wrong, tell } from "../../kit/ui";

interface Note { key: string; kind: "mistake" | "question"; n: number; text: string; about: string; says: string }
interface Notes { name: string; voice: boolean; speaking: boolean; notes: Note[] }

/** The notes of the second avatar for the human teacher: the same mistake of three or more, and open questions. It speaks only when the teacher hands over (module 2, 2.6). */
export function Assistant({ id, turn, can }: { id: string; turn: string; can: boolean }) {
  const { t } = useTexts(), path = `/classroom/sessions/${id}/assistant`, { data, again } = useCall<Notes>(path), [open, setOpen] = useState(false), [busy, setBusy] = useState(""), [wrong, setWrong] = useState<Refused>();
  useEffect(() => void (turn && again()), [turn, again]);
  if (!data?.notes.length) return null;
  const name = data.name || t("classroom.assistant.name"), first = data.notes[0];
  const hand = (n: Note) => {
    setBusy(n.key);
    setWrong(undefined);
    void call("POST", `${path}/say`, { key: n.key }).then(() => (setOpen(false), tell(t("te.assistant.speaks", { name })), again()), setWrong).finally(() => setBusy(""));
  };
  return (
    <>
      <Tile className="te-hand" onClick={() => setOpen(true)}><Badge icon="sparkle" /><span className="te-now__t"><b>{t("te.assistant.notes", { name })}</b><Quiet>{t(`te.assistant.${first.kind}`, { n: first.n })}</Quiet></span><Ic name="next" className="sf-go" /></Tile>
      <Sheet open={open} title={t("te.assistant.notes", { name })} sub={t(data.voice ? "te.assistant.sub" : "te.assistant.sub_text")} onClose={() => setOpen(false)}>
        <div><Tag icon="sparkle">{t("te.assistant.ai")}</Tag></div>
        <Wrong error={wrong} />
        {data.notes.map((n) => (
          <Tile key={n.key}>
            <b>{t(`te.assistant.${n.kind}`, { n: n.n })}</b>
            {n.about && <Quiet><span dir="auto">{n.about}</span></Quiet>}
            <p className="te-question" dir="auto">{n.text}</p>
            <div className="te-would"><small>{t("te.assistant.would")}</small><span dir="auto">{n.says}</span></div>
            <Btn kind="primary" icon="sound" busy={busy === n.key} disabled={!can || !!busy} onClick={() => hand(n)}>{t("te.assistant.hand")}</Btn>
          </Tile>
        ))}
      </Sheet>
    </>
  );
}
