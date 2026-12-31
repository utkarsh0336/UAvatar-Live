import { useEffect, useState } from "react";
import { call, Refused } from "../../kit/api";
import { Badge, Btn, Link, Mark, Quiet, Say } from "../../kit/simple";
import { useTexts } from "../../kit/texts";
import { TextInput, Wrong } from "../../kit/ui";
import { useRoomName } from "./office";

const KEY = "uav-room-sign", EVERY = 5 * 60 * 1000;
interface Told {
  room: string;
  school: string;
  sign: string;
}

/** The page on the computer of a classroom, open without a sign-in: here the code of the office is typed once. As long as it is open it says every five minutes that this room is on. */
export function Here() {
  const { t } = useTexts(), roomName = useRoomName(), [told, setTold] = useState<Told>(), [code, setCode] = useState(""), [sign, setSign] = useState(() => localStorage.getItem(KEY) ?? ""), [wrong, setWrong] = useState<Refused>();
  useEffect(() => {
    if (!sign) return;
    const say = () => call<Told>("POST", "/masters/rooms/here", { sign }).then((x) => (setTold(x), setWrong(undefined)), (e: Refused) => {
      setWrong(e);
      if (e.status === 404) forget(); // the office made a new code
    });
    void say();
    const clock = setInterval(say, EVERY);
    return () => clearInterval(clock);
  }, [sign]);
  const forget = () => (localStorage.removeItem(KEY), setSign(""), setTold(undefined));
  const join = () => call<Told>("POST", "/masters/rooms/join", { code }).then((x) => (localStorage.setItem(KEY, x.sign), setWrong(undefined), setTold(x), setSign(x.sign), setCode("")), setWrong);
  return (
    <div className="sm-here">
      <Mark size={56} />
      {told ? (
        <>
          <Badge icon="room" size={72} />
          <h1 dir="auto">{roomName({ name: told.room, class_name: "" })}</h1>
          <Quiet><span dir="auto">{told.school}</span></Quiet>
          {wrong ? <Wrong error={wrong} /> : <Say>{t("sm.here.on")}</Say>}
          <Quiet>{t("sm.here.keep")}</Quiet>
          <Link href="/">{t("sm.here.sign_in")}</Link>
        </>
      ) : sign && !wrong ? <Quiet>{t("kit.loading")}</Quiet> : (
        <form className="sf-col" onSubmit={(e) => (e.preventDefault(), void join())}>
          <h1>{t("sm.here.title")}</h1>
          <Wrong error={wrong} />
          <TextInput label={t("sm.here.code")} hint={t("sm.here.hint")} value={code} onChange={(e) => setCode(e.target.value)} maxLength={20} autoComplete="off" dir="ltr" className="sm-here__code" />
          <Btn kind="primary" large wide type="submit">{t("sm.here.join")}</Btn>
        </form>
      )}
    </div>
  );
}
