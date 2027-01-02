import { useState } from "react";
import { Refused } from "../../kit/api";
import { useTexts } from "../../kit/texts";
import { BarChart, Busy, bytes, Button, Card, Check, Dialog, Empty, Extra, FileDrop, Formula, Icon, keepMath, Notice, PageHead, Pager, Pill, Progress, Select, Table, Tabs, TextInput, tell, Wrong } from "../../kit/ui";

/**
 * Only in practice mode: every part of the kit in every state, in the language of the page. For the builders of the modules and for the reviewers.
 * Nothing here is sent anywhere; the same parts at work are on /languages.
 */
const ICONS = ["check", "alert", "info", "plus", "upload", "chat", "user", "arrowRight", "close", "again"] as const;

/** The same numbers as on the page "Languages" and in its service. */
const EACH = 25 * 1024 * 1024, TOGETHER = 30 * 1024 * 1024;

export function Parts() {
  const { t, language } = useTexts();
  const [page, setPage] = useState(3);
  const [picked, setPicked] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  // every button of this page does something: it says what was pressed
  const pressed = (name: string) => tell(t("languages.parts.pressed", { name: t(name) }));
  const sample = new Refused(409, { say: "Practice: this is how a refusal of the service looks.", do: "", code: "practice_refusal" });
  return (
    <>
      <PageHead title={t("languages.parts.title")} text={t("languages.parts.about")}>
        <Button kind="primary" icon="check" onClick={() => tell(t("kit.saved"))}>{t("languages.parts.say_saved")}</Button>
        <Button onClick={() => tell(t("languages.parts.failed"), "bad")}>{t("languages.parts.say_failed")}</Button>
      </PageHead>
      <Notice kind="warning" title={t("languages.parts.practice")} />

      <Card title={t("languages.parts.buttons")}>
        <div className="ks-row">
          <Button kind="primary" icon="plus" onClick={() => pressed("languages.parts.primary")}>{t("languages.parts.primary")}</Button>
          <Button onClick={() => pressed("languages.parts.secondary")}>{t("languages.parts.secondary")}</Button>
          <Button kind="ghost" onClick={() => pressed("languages.parts.ghost")}>{t("languages.parts.ghost")}</Button>
          <Button kind="danger" onClick={() => pressed("kit.delete")}>{t("kit.delete")}</Button>
          <Button disabled>{t("languages.parts.disabled")}</Button>
          <Button small onClick={() => pressed("languages.parts.small")}>{t("languages.parts.small")}</Button>
        </div>
      </Card>

      <Card title={t("languages.parts.fields")}>
        <div className="lg-two">
          <TextInput label={t("languages.parts.field")} hint={t("languages.parts.hint")} defaultValue="Dana Levi" />
          <TextInput label={t("languages.parts.field")} error={t("languages.parts.error")} defaultValue="" />
          <TextInput label={t("languages.parts.field")} optional />
          <Select label={t("languages.parts.choose")} options={["8A", "8B", "9A"].map((c) => ({ value: c, label: c }))} />
        </div>
        <div className="ks-row">
          <Check label={t("languages.parts.check")} defaultChecked />
          <Check label={t("languages.parts.check")} />
          <Check label={t("languages.parts.disabled")} disabled />
        </div>
      </Card>

      <Card title={t("languages.parts.states")}>
        <div className="ks-row">
          <Pill kind="good">{t("languages.state.works")}</Pill>
          <Pill kind="warning">{t("languages.state.first_version")}</Pill>
          <Pill kind="bad">{t("languages.why.kind")}</Pill>
          <Pill>{t("languages.parts.info")}</Pill>
        </div>
        <Notice kind="good" title={t("kit.saved")} />
        <Notice kind="info" title={t("languages.parts.info")} />
        <Notice kind="warning" title={t("languages.honest.title")} />
        <Wrong error={sample} again={() => tell(t("kit.again"))} />
        <div className="ks-row">{loading ? <Busy /> : <Button small onClick={() => (setLoading(true), setTimeout(() => setLoading(false), 4000))}>{t("languages.parts.loading")}</Button>}</div>
        <Empty />
      </Card>

      <Card title={t("languages.parts.tabs")}>
        <Tabs
          label={t("languages.parts.tabs")}
          tabs={["one", "two", "three"].map((id, i) => ({ id, label: t("languages.parts.tab", { n: i + 1 }), panel: <p>{t("languages.parts.panel", { n: i + 1 })}</p> }))}
        />
      </Card>

      <Card title={t("languages.parts.lists")}>
        <Table
          title={t("languages.parts.lists")}
          rows={[{ id: "1", name: "Noam Peretz", n: 12 }, { id: "2", name: "Lina Khoury", n: 7 }]}
          rowKey={(r) => r.id}
          columns={[{ title: t("languages.files.name"), cell: (r) => <bdi>{r.name}</bdi> }, { title: t("kit.chart.how_many"), cell: (r) => r.n, number: true }]}
        />
        <Pager page={page} pages={12} onPage={setPage} />
      </Card>

      <Card title={t("languages.parts.extra")}>
        <Extra title={t("languages.parts.extra")}><p>{t("languages.parts.extra_in")}</p></Extra>
      </Card>

      <Card title={t("languages.parts.progress")}>
        <Progress label={t("languages.parts.progress")} value={0} />
        <Progress label={t("languages.parts.progress")} value={0.4} hint={t("languages.parts.hint")} />
        <Progress label={t("languages.parts.progress")} value={12} max={12} />
        <Progress label={t("languages.files.sending")} />
      </Card>

      <Card title={t("languages.parts.files")}>
        <FileDrop label={t("languages.files.label")} hint={t("languages.files.hint", { size: bytes(EACH, language), total: bytes(TOGETHER, language) })} accept={[".pdf", ".docx", ".pptx", "image/*"]} max={10} maxBytes={EACH} maxTotal={TOGETHER} onFiles={(f) => setPicked(f.map((x) => x.name))} />
        {picked.length > 0 && <p>{picked.map((n) => <bdi key={n}>{n} </bdi>)}</p>}
        <FileDrop label={t("languages.parts.disabled")} onFiles={() => undefined} disabled />
      </Card>

      <Card>
        <BarChart title={t("languages.parts.chart")} rows={[{ label: "8A", value: 41 }, { label: "8B", value: 27 }, { label: "9A", value: 3 }, { label: "9B", value: 0 }]} />
      </Card>

      <Card title={t("languages.parts.dialog")}>
        <div className="ks-row">
          <Button onClick={() => setOpen(true)}>{t("languages.parts.open")}</Button>
          {ICONS.map((name) => (
            <span key={name} className="lg-icon">
              <Icon name={name} />
            </span>
          ))}
        </div>
        <Dialog open={open} title={t("languages.parts.dialog")} onClose={() => setOpen(false)}>
          <p>{t("languages.parts.inside")}</p>
          <div className="ks-row">
            <Button kind="primary" data-first onClick={() => setOpen(false)}>{t("languages.parts.close")}</Button>
          </div>
        </Dialog>
      </Card>

      <Card title={t("languages.sample.title")}>
        <p className="lg-sample">
          {t("languages.sample.solve")} <Formula>2x + 3 = 11</Formula>
        </p>
        <p className="lg-sample" lang="he" dir="rtl">פתרו את המשוואה <Formula>(3 + 4) × 2 = 14</Formula> ובדקו.</p>
        <p className="lg-sample" lang="ar" dir="rtl">حلّ المعادلة <Formula>(3 + 4) × 2 = 14</Formula> ثم تحقّق.</p>
        <p className="lg-sample">{keepMath(t("languages.sample.caption"))}</p>
      </Card>
    </>
  );
}
