import { useState } from "react";
import { call, Refused, useCall } from "../../kit/api";
import type { Me, Page } from "../../kit/pages";
import { useTexts } from "../../kit/texts";
import { Busy, Button, Card, Dialog, Notice, PageHead, Pill, Select, Table, TextInput, Wrong } from "../../kit/ui";

/** A small complete page to copy from. It shows every part of the kit once, and exists only in practice mode. */
interface Note {
  id: string;
  class_name: string;
  writer: string;
  text: string;
  at: string;
  mine: boolean;
}

function Notices({ me }: { me: Me }) {
  const { t, date } = useTexts();
  const { data, error, again } = useCall<Note[]>("/pattern/notices");
  const [open, setOpen] = useState(false);
  const [wrong, setWrong] = useState<Refused>();
  const teacher = me.roles.includes("teacher");
  const remove = (id: string) => call("DELETE", `/pattern/notices/${id}`).then(again, setWrong);

  return (
    <>
      <PageHead title={t("pattern.title")} text={t("pattern.about")}>
        {teacher && <Button kind="primary" icon="plus" onClick={() => setOpen(true)}>{t("pattern.new")}</Button>}
      </PageHead>
      <Notice title={t("pattern.practice")} />
      <Wrong error={wrong ?? error} again={() => (setWrong(undefined), again())} />
      {!data && !error && <Busy />}
      {data && (
        <Card title={t("kit.entries", { n: data.length })}>
          <Table
            title={t("pattern.title")}
            rows={data}
            rowKey={(n) => n.id}
            columns={[
              { title: t("pattern.class"), cell: (n) => <Pill>{n.class_name}</Pill> },
              { title: t("pattern.text"), cell: (n) => <span dir="auto">{n.text}</span> },
              { title: t("pattern.writer"), cell: (n) => n.writer },
              { title: t("pattern.at"), cell: (n) => date(n.at) },
              ...(teacher ? [{ title: t("pattern.do"), cell: (n: Note) => n.mine && <Button kind="ghost" small onClick={() => remove(n.id)}>{t("kit.delete")}</Button> }] : []),
            ]}
          />
        </Card>
      )}
      <Dialog open={open} title={t("pattern.new")} onClose={() => setOpen(false)}>
        <Write done={() => (setOpen(false), again())} cancel={() => setOpen(false)} />
      </Dialog>
    </>
  );
}

function Write({ done, cancel }: { done: () => void; cancel: () => void }) {
  const { t } = useTexts();
  const { data: classes, error } = useCall<{ id: string; name: string }[]>("/pattern/classes");
  const [wrong, setWrong] = useState<Refused>();
  if (!classes) return error ? <Wrong error={error} /> : <Busy />;
  return (
    <form className="ks-form" onSubmit={(e) => (e.preventDefault(), call("POST", "/pattern/notices", Object.fromEntries(new FormData(e.currentTarget))).then(done, setWrong))}>
      <Select label={t("pattern.class")} name="class_id" options={classes.map((c) => ({ value: c.id, label: c.name }))} />
      <TextInput label={t("pattern.text")} name="text" maxLength={500} hint={t("pattern.hint")} data-first />
      <Wrong error={wrong} />
      <div className="ks-row">
        <Button kind="primary" type="submit">{t("kit.save")}</Button>
        <Button onClick={cancel}>{t("kit.cancel")}</Button>
      </div>
    </form>
  );
}

export const pages: Page[] = import.meta.env.DEV ? [{ path: "/pattern", title: "pattern.title", roles: ["teacher", "student"], menu: { order: 990, icon: "info", rare: true }, view: Notices }] : [];
