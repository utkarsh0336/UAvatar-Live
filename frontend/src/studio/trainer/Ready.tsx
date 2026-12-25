import { change, fileUrl, remove, useCall } from "../api";
import { GROUPS, IsReady, Lesson as StillLesson, Profile } from "../Ready";
import { example } from "../store";
import { Hear, Shot } from "../ui";
import { rupees } from "./Run";
import { called, Face, type PageProps } from "./parts";
import { Clips } from "./Yes";

export const Done = ({ avatar, open }: PageProps) => <IsReady name={called(avatar)} face={<Face avatar={avatar} />} onLesson={() => open({ at: "lesson", id: avatar.id })} onOpen={() => open({ at: "avatar", id: avatar.id })} />;

/** The lesson of the preview: still pictures with sound of the sample Eitan. The real board and the moving teacher come with prompt 6. */
export const Lesson = ({ avatar, open }: PageProps) => <StillLesson avatar={example(avatar.id, avatar.name)} open={open} />;

export function Avatar({ avatar, open }: PageProps) {
  const { id } = avatar;
  const { say, run } = useCall();
  const voice = avatar.voices.find((v) => v.id === avatar.voice);
  return (
    <>
      <Profile
        name={called(avatar)}
        face={<Face avatar={avatar} alt={`${called(avatar)}, an AI avatar`} />}
        stage={avatar.state === "ready" ? "ready" : "check"}
        state={avatar.state === "ready" ? "Ready" : "Not published"}
        voice={
          voice && (
            <>
              {voice.name}
              <Hear file={fileUrl(id, voice.file)} what={`the voice “${voice.name}”`} />
            </>
          )
        }
        onLesson={() => open({ at: "lesson", id })}
        onAgain={() => open({ at: "check", id })}
        onRename={(name) => run(() => change(id, { name }))}
        onDelete={() =>
          run(async () => {
            await remove(id);
            open({ at: "start" }, true);
          })
        }
      >
        <div>
          <dt>Charged</dt>
          <dd>{avatar.inr ? rupees(avatar.inr) : "₹0, practice only"}</dd>
        </div>
      </Profile>
      <p className="st-say" role="status">
        {say}
      </p>
      <section className="st-block" aria-labelledby="pictures-title">
        <h2 id="pictures-title">All {avatar.pictures.length} pictures</h2>
        {GROUPS.map(([title, look, test]) => (
          <div key={look}>
            <h3>{title}</h3>
            <ul className={`st-gallery st-gallery--${look}`}>
              {avatar.pictures
                .filter((p) => test.test(p.id))
                .map((p) => (
                  <li key={p.id}>
                    <Shot url={fileUrl(id, p.file)} alt={p.text} />
                    <span aria-hidden="true">{p.text}</span>
                  </li>
                ))}
            </ul>
          </div>
        ))}
      </section>
      <section className="st-block st-lists" aria-labelledby="can-title">
        <h2 id="can-title">What {called(avatar)} can do</h2>
        <Clips avatar={avatar} part="movements" title="Movements" clips={avatar.movements} />
        <Clips avatar={avatar} part="expressions" title="Facial expressions" clips={avatar.expressions} />
      </section>
    </>
  );
}
