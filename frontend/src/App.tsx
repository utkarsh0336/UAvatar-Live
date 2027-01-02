import { lazy, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { AVATARS, findAvatar, visitAvatars, type AvatarProfile } from "./avatars";
import { CodeDialog } from "./components/CodeDialog";
import { AvatarSelect } from "./screens/AvatarSelect";
import { CallRoom } from "./screens/CallRoom";
import { Home } from "./screens/Home";
import { PreCall, type CallPrefs } from "./screens/PreCall";
import { createSession } from "./session/createSession";
import { Calls, callTexts } from "./home/calls";
import type { SofiaPage } from "./sofia/engine";
import { Sofia } from "./sofia/Sofia";
import type { StudioPage } from "./studio/ui";

import { askAccess, byVideo, type PublicCalls } from "./visit/visit";
import { VisitSheet } from "./visit/VisitParts";
import { VisitRoom } from "./visit/VisitRoom";
import { onCard } from "./visit/words";

/** With this switch "Create your own avatar" works with the service of trainer/ on this PC. Without it these pages are a preview. */
const SERVICE = import.meta.env.VITE_TRAINER === "1";
const Studio = lazy(() => (SERVICE ? import("./studio/trainer/Trainer") : import("./studio/Studio")));

type Route =
  | { screen: "home" }
  | { screen: "select" }
  | { screen: "create"; page: StudioPage }
  | { screen: "precall"; avatarId: string }
  | { screen: "call"; avatarId: string; prefs: CallPrefs; key: number }
  /** A public call, from the microphone check to the page after it. */
  | { screen: "visit"; avatarId: string; key: number };

const TITLES: Record<Route["screen"], string> = {
  home: "Talk live with AI avatars",
  select: "Choose an avatar",
  create: "Create your own avatar",
  precall: "Check your microphone",
  call: "In a call",
  visit: "Live call",
};

interface AccessInfo {
  required: boolean;
  ok: boolean;
  video_replies: boolean;
  /** Live video call (streaming avatar on a GPU) is switched on for this server. */
  live_video?: boolean;
  local_video_rehearsal?: boolean;
  /** Calls for every visitor are switched on (PUBLIC_CALLS). Without it the page is as before. */
  public_calls?: PublicCalls;
}

/** What the browser keeps for its Back and Forward buttons. */
interface Kept {
  route?: Route;
  /** How far the page was scrolled. */
  y?: number;
}
const CREATE: Route = { screen: "create", page: { at: "start" } };
/** The first page, or what the address asks for: "#create" opens the custom module. The avatars of the service outlive a reload: then the same page opens again. */
const fromAddress = (): Route => (window.location.hash !== "#create" ? { screen: "home" } : (SERVICE && (window.history.state as Kept | null)?.route) || CREATE);
/** Which page this is. A page of the custom module counts as a page of its own. */
const nameOf = (r: Route) => (r.screen === "create" ? `create ${r.page.at} ${"id" in r.page ? r.page.id : ""}` : r.screen);

/** Scrolls to a part of the home page (its id), or one step "down", or "up" to the beginning. */
function scrollToPart(part: string) {
  const behavior = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
  if (part === "down") return window.scrollBy({ top: window.innerHeight * 0.8, behavior });
  const target = part === "up" ? null : document.getElementById(part);
  if (target instanceof HTMLDetailsElement) target.open = true;
  if (target) target.scrollIntoView({ behavior, block: "start" });
  else window.scrollTo({ top: 0, behavior });
}

export function App() {
  const [route, setRoute] = useState<Route>(fromAddress);
  const [access, setAccess] = useState<AccessInfo>({ required: false, ok: true, video_replies: true });

  useEffect(() => {
    void askAccess<AccessInfo>().then((a) => a && setAccess(a)); // no backend (static preview): keep the defaults
  }, []);
  /** The avatar whose call waits for the access code. */
  const [asked, setAsked] = useState<string | null>(null);
  /** The avatar of a public call whose sheet is open. */
  const [sheet, setSheet] = useState<string | null>(null);
  const calls = access.public_calls;
  const visitors = calls ? visitAvatars(calls.avatars).map((a) => ({ ...a, languages: onCard(calls.languages, a.languages) })) : [];
  const video = (id: string) => byVideo(access.live_video, calls, id);
  /** The sentences about calls, for every page: they follow what the server says. They speak of video only when every avatar has it. */
  const texts = callTexts(calls && { avatars: visitors, video: visitors.every((a) => video(a.id)), callS: calls.call_s, rented: !!calls.rented_gpu });
  const mainFocus = useRef<HTMLDivElement>(null);
  const part = useRef(window.location.hash.slice(1));
  const top = useRef(0);
  const locked = access.required && !access.ok;

  /** Opens a screen. The browser's Back button leads to the one before it; with `instead` the present one is left out. */
  const open = useCallback((next: Route, instead = false) => {
    // Going back must never start a call by itself: its place is kept as the microphone check.
    const kept: Kept = { route: next.screen === "call" ? { screen: "precall", avatarId: next.avatarId } : next.screen === "visit" ? { screen: "home" } : next };
    const address = next.screen === "create" ? "#create" : window.location.pathname + window.location.search;
    if (instead) window.history.replaceState(kept, "", address);
    else {
      window.history.replaceState({ ...window.history.state, y: window.scrollY }, "");
      window.history.pushState(kept, "", address);
    }
    top.current = 0;
    setRoute(next);
  }, []);
  useEffect(() => {
    window.history.replaceState({ route: fromAddress() }, "");
    const back = (e: PopStateEvent) => {
      const kept = e.state as Kept | null, to = kept?.route ?? fromAddress(); // a link to a part of the home page keeps nothing
      top.current = kept?.y ?? 0;
      setRoute((now) => (nameOf(now) === nameOf(to) ? now : to));
    };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);

  // Move focus to the new screen and update the title for screen-reader users.
  const name = nameOf(route);
  useEffect(() => {
    document.title = `${TITLES[route.screen]} · UAvatar-Live`;
    mainFocus.current?.focus({ preventScroll: true });
    window.scrollTo({ top: top.current, behavior: "instant" });
    if (route.screen === "home" && part.current) scrollToPart(part.current);
    part.current = "";
  }, [route.screen, name]);

  const openCreate = () => open(CREATE);
  /** The home page, or one of its parts. "create" is the custom module. */
  const openHome = (to = "") => {
    if (to === "create") return openCreate();
    if (route.screen === "home") return scrollToPart(to || "up");
    part.current = to === "up" || to === "down" ? "" : to;
    open({ screen: "home" });
  };
  const openAvatars = () => open({ screen: "select" });
  /** A public call: the server is asked first, so that nobody allows the microphone for a call that a limit refuses. */
  const openVisit = async (avatarId: string) => {
    const now = await askAccess<AccessInfo>();
    if (now) setAccess(now);
    if (now?.public_calls?.refused) open({ screen: "visit", avatarId, key: Date.now() }, route.screen === "visit");
    else setSheet(avatarId);
  };
  /** Back to the cards. The server is asked again: meanwhile the video calls of the day may be used up. */
  const leaveVisit = () => {
    void askAccess<AccessInfo>().then((a) => a && setAccess(a));
    open({ screen: "home" }, true);
  };
  const openCall = (avatarId: string) => (calls ? void openVisit(avatarId) : locked ? setAsked(avatarId) : open({ screen: "precall", avatarId }));

  const avatar: AvatarProfile | undefined =
    route.screen === "precall" || route.screen === "call" ? findAvatar(route.avatarId) : undefined;

  let content: React.ReactNode;
  const visited = route.screen === "visit" ? visitors.find((a) => a.id === route.avatarId) : undefined;
  if (route.screen === "visit" && visited && calls) {
    content = <VisitRoom key={route.key} avatar={visited} others={visitors.filter((a) => a !== visited)} calls={calls} video={video(visited.id)} onCall={openCall} onLeave={leaveVisit} />;
  } else if (route.screen === "home" || route.screen === "visit") {
    content = <Home visit={calls && { avatars: visitors, video, callS: calls.call_s, onCall: openCall }} onHome={openHome} onPart={openHome} onStart={openAvatars} onCall={() => openCall(AVATARS[0].id)} onCreate={openCreate} />;
  } else if (route.screen === "create") {
    content = (
      <Suspense fallback={<div className="uav-page" aria-busy="true" />}>
        <Studio page={route.page} open={(page, instead) => open({ screen: "create", page }, instead)} onHome={openHome} onPart={openHome} onStart={openAvatars} />
      </Suspense>
    );
  } else if (route.screen === "select" || !avatar || locked) {
    content = <AvatarSelect avatars={calls ? visitors : undefined} onStart={(a) => openCall(a.id)} onHome={openHome} onPart={openHome} onCreate={openCreate} />;
  } else if (route.screen === "precall") {
    content = (
      <PreCall
        avatar={avatar}
        onBack={openAvatars}
        videoRepliesAvailable={access.video_replies}
        liveVideoAvailable={!!access.live_video}
        localVideoRehearsal={!!access.local_video_rehearsal}
        onJoin={(prefs) => open({ screen: "call", avatarId: avatar.id, prefs, key: Date.now() }, true)}
      />
    );
  } else {
    content = (
      <CallRoom
        key={route.key}
        avatar={avatar}
        prefs={route.prefs}
        displayName=""
        createSession={() => createSession(route.prefs.replyMode)}
        onLeave={() => open({ screen: "select" }, true)}
        onRejoin={() => open({ screen: "precall", avatarId: avatar.id }, true)}
      />
    );
  }

  // Sofia, the avatar of the home page: she can open the screens before a call, and is off on the microphone check and in a call.
  const sofiaPage: SofiaPage | null = route.screen === "precall" || route.screen === "call" || route.screen === "visit" ? null : route.screen;
  const sofiaGoes = (page: SofiaPage) => (page === "home" ? openHome() : page === "select" ? openAvatars() : page === "create" ? openCreate() : openCall(AVATARS[0].id));
  // On the other pages "further down" and "up" stay on that page; the parts belong to the home page.
  const sofiaShows = (to: string) => (to === "up" || to === "down" ? scrollToPart(to) : openHome(to));

  return (
    <Sofia page={sofiaPage} can={(page) => page !== "call" || !locked} go={sofiaGoes} show={sofiaShows}>
      <div ref={mainFocus} tabIndex={-1} className="uav-root" data-screen={route.screen}>
        <Calls value={texts}>{content}</Calls>
      </div>
      <VisitSheet
        avatar={visitors.find((a) => a.id === sheet)}
        rented={calls?.rented_gpu}
        languages={calls?.languages}
        onClose={() => setSheet(null)}
        onStart={() => {
          const avatarId = sheet;
          setSheet(null);
          if (avatarId) open({ screen: "visit", avatarId, key: Date.now() }, route.screen === "visit");
        }}
      />
      <CodeDialog
        open={asked !== null}
        onClose={() => setAsked(null)}
        onGranted={() => {
          setAccess((a) => ({ ...a, ok: true }));
          setAsked(null);
          if (asked) open({ screen: "precall", avatarId: asked });
        }}
      />
    </Sofia>
  );
}
