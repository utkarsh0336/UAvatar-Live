import { useState } from "react";
import { Refused } from "../../kit/api";
import { Btn, Line } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { tell } from "../../kit/ui";

/** Runs one thing at a time, and keeps why it did not work. */
export function useDo() {
  const [busy, setBusy] = useState(false), [no, setNo] = useState<Refused>();
  const run = async (work: () => Promise<unknown>, said?: string) => {
    setBusy(true);
    setNo(undefined);
    try {
      await work();
      if (said) tell(said);
      return true;
    } catch (e) {
      if (!(e instanceof Refused)) throw e;
      setNo(e);
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, no, run };
}

/** One address or number, and a button that copies it. */
export function Copied({ label, text }: { label: string; text: string }) {
  const { t } = useTexts(), [done, setDone] = useState(false);
  return <Line name={label} sub={<bdi dir="ltr" className="lk-address">{text}</bdi>} right={<Btn small icon={done ? "check" : "clip"} label={`${t("links.copy")}: ${label}`} onClick={() => navigator.clipboard.writeText(text).then(() => setDone(true), () => tell(t("links.copy_by_hand")))}>{t(done ? "links.keys.copied" : "links.copy")}</Btn>} />;
}
