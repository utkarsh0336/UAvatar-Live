import { useEffect, useRef, useState } from "react";
import { AVATARS, findAvatar, type AvatarProfile } from "./avatars";
import { AvatarSelect } from "./screens/AvatarSelect";
import { CallRoom } from "./screens/CallRoom";
import { PreCall, type CallPrefs } from "./screens/PreCall";
import { SignIn } from "./screens/SignIn";
import { createSession } from "./session/createSession";
import type { SofiaPage } from "./sofia/engine";
import { Sofia } from "./sofia/Sofia";

type Route =
  | { screen: "signin" }
  | { screen: "select" }
  | { screen: "precall"; avatarId: string }
  | { screen: "call"; avatarId: string; prefs: CallPrefs; key: number };

const TITLES: Record<Route["screen"], string> = {
  signin: "Welcome",
  select: "Choose an avatar",
  precall: "Check your microphone",
  call: "In a call",
};

interface AccessInfo {
  required: boolean;
  ok: boolean;
  video_replies: boolean;
  /** Live video call (streaming avatar on a GPU) is switched on for this server. */
  live_video?: boolean;
  local_video_rehearsal?: boolean;
}

export function App() {
  const [route, setRoute] = useState<Route>({ screen: "signin" });
  const [access, setAccess] = useState<AccessInfo>({ required: false, ok: true, video_replies: true });

  useEffect(() => {
    fetch("/api/access", { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : null))
      .then((a: AccessInfo | null) => a && setAccess(a))
      .catch(() => undefined); // no backend (static preview): keep the defaults
  }, []);
  const [displayName, setDisplayName] = useState("");
  const mainFocus = useRef<HTMLDivElement>(null);

  // Move focus to the new screen and update the title for screen-reader users.
  useEffect(() => {
    document.title = `${TITLES[route.screen]} · UAvatar-Live`;
    mainFocus.current?.focus();
    window.scrollTo(0, 0);
  }, [route.screen]);

  const avatar: AvatarProfile | undefined =
    route.screen === "precall" || route.screen === "call" ? findAvatar(route.avatarId) : undefined;

  let content: React.ReactNode;
  if (route.screen === "signin") {
    content = (
      <SignIn
        initialName={displayName}
        accessRequired={access.required && !access.ok}
        onAccessGranted={() => setAccess((a) => ({ ...a, ok: true }))}
        onContinue={(n) => {
          setDisplayName(n);
          setRoute({ screen: "select" });
        }}
      />
    );
  } else if (route.screen === "select" || !avatar) {
    content = (
      <AvatarSelect
        displayName={displayName}
        onStart={(a) => setRoute({ screen: "precall", avatarId: a.id })}
        onSignOut={() => setRoute({ screen: "signin" })}
      />
    );
  } else if (route.screen === "precall") {
    content = (
      <PreCall
        avatar={avatar}
        onBack={() => setRoute({ screen: "select" })}
        videoRepliesAvailable={access.video_replies}
        liveVideoAvailable={!!access.live_video}
        localVideoRehearsal={!!access.local_video_rehearsal}
        onJoin={(prefs) => setRoute({ screen: "call", avatarId: avatar.id, prefs, key: Date.now() })}
      />
    );
  } else {
    content = (
      <CallRoom
        key={route.key}
        avatar={avatar}
        prefs={route.prefs}
        displayName={displayName}
        createSession={() => createSession(route.prefs.replyMode)}
        onLeave={() => setRoute({ screen: "select" })}
        onRejoin={() => setRoute({ screen: "precall", avatarId: avatar.id })}
      />
    );
  }

  // Sofia, the avatar of the home page: she can open the screens before a call, and is off on the microphone check and in a call.
  const sofiaPage: SofiaPage | null = route.screen === "signin" ? "home" : route.screen === "select" ? "select" : null;
  const sofiaGoes = (page: SofiaPage) => setRoute(page === "home" ? { screen: "signin" } : page === "select" ? { screen: "select" } : { screen: "precall", avatarId: AVATARS[0].id });

  return (
    <Sofia page={sofiaPage} can={(page) => page === "home" || !access.required || access.ok} go={sofiaGoes}>
      <div ref={mainFocus} tabIndex={-1} className="uav-root" data-screen={route.screen}>
        {content}
      </div>
    </Sofia>
  );
}
