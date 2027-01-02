import { use as given, useState, type CSSProperties, type ReactNode } from "react";
import { AVATARS, PLANNED, TEACHERS, type AvatarProfile } from "../avatars";
import { Brand, Portrait } from "../components/Brand";
import { Icon, type IconName } from "../components/Icon";
import { OwnArt, WaveArt } from "../home/art";
import { Calls, type CallTexts } from "../home/calls";
import { Carousel, type CarouselCard } from "../home/Carousel";
import { Modules, ON_MODULES } from "../home/Modules";
import { SiteHeader } from "../home/SiteHeader";
import { Tabs } from "../home/Tabs";
import { SOFIA_CREDITS, SofiaPicture, SofiaSlot, useSofia } from "../sofia/Sofia";
import { callLine } from "../visit/visit";
import { VisitCards } from "../visit/VisitParts";
import "../home/home.css";

const NANCY = AVATARS[0];
const [NOA, EITAN] = TEACHERS, [RIYA, DANIEL, MEERA, KABIR] = PLANNED;

/** Measured with scripts/verify-sofia-speed.mjs, see docs/SOFIA.md. Measure again before changing a number. */
const ANSWER_SECONDS = "0.7";
const LINES = 235; // in scripts/sofia/lines.json

const TOOLS: [IconName, string][] = [
  ["voice", "Supertonic 3"],
  ["browser", "WebGL"],
  ["mic", "Web Speech API"],
  ["captions", "Whisper"],
  ["code", "React"],
];

const FEATURES: [IconName, string, string][] = [
  ["hand", "Interrupt her any time", "Start to speak and she stops, listens and answers you. Say “go on”, and she picks up where she was."],
  ["smile", "Lips that follow the voice", "Every sound has its own shape of the mouth. She blinks, looks at you and nods while you talk."],
  ["compass", "She shows you around", "Say “open the avatar page”, and she opens it. Ask for a tour, and she scrolls along with you."],
  ["keyboard", "Speak or type", "Can't talk right now? Type your question. She answers aloud either way, with captions if you like."],
  ["shield", "Your talk stays yours", "This page doesn't save the talk with Sofia. After about three minutes of silence the microphone closes."],
  ["browser", "Nothing to install", "Her face is drawn by your own device, inside the browser. There is no app, no plug-in and no account."],
];

/** Example talks. Sofia's sentences are her real recorded lines: verify-sofia-brain.mjs compares them. */
const TALKS: { id: "hello" | "cut" | "pages"; label: string; lines: [who: "Sofia" | "You", text: string][] }[] = [
  {
    id: "hello",
    label: "First hello",
    lines: [
      ["Sofia", "Hi, I'm Sofia! Nice of you to stop by. What would you like to know?"],
      ["You", "What is UAvatar?"],
      ["Sofia", "UAvatar lets you talk to AI avatars in real time. You speak, they answer, and you can cut in whenever you like."],
      ["You", "And what does it cost?"],
      ["Sofia", "Talking to me is free. The prices for everything else aren't set yet."],
    ],
  },
  {
    id: "cut",
    label: "Cutting in",
    lines: [
      ["Sofia", "Nancy is our product and sales presenter. You call her by voice, and …"],
      ["You", "Wait, is Nancy real?"],
      ["Sofia", "Nancy is an AI avatar too, just like me."],
      ["You", "Okay, go on."],
      ["Sofia", "Okay. As I was saying."],
      ["Sofia", "You call her by voice, and she talks you through products and answers your questions."],
    ],
  },
  {
    id: "pages",
    label: "Moving around",
    lines: [
      ["You", "Open the avatar page."],
      ["Sofia", "Here you choose who to talk to. Press Start a call when you're ready."],
      ["You", "Start a call with Nancy."],
      ["Sofia", "Sure, I'll take you to Nancy. Test your microphone there, and then join the call. Have a good talk!"],
    ],
  },
];

const faq = (t: CallTexts): { id?: string; q: string; a: string; create?: boolean }[] => [
  { q: "What is UAvatar?", a: "UAvatar lets you talk to AI avatars in real time. You speak, the avatar answers aloud, and you can cut in whenever you like." },
  { q: "Who can I talk to today?", a: t.faqWho },
  { q: "Is Sofia a real person?", a: "No. Sofia is an AI-made character, and she is not made after a real person. Your browser draws her face, and a computer made her voice." },
  { q: "What can Sofia answer?", a: "Sofia has prepared answers about this site. With live answers on, she can also answer other questions in English. A small AI on our server helps her and can make mistakes." },
  { q: t.faqHowTitle, a: t.faqHow },
  { q: "What does it cost?", a: t.faqCost },
  { q: "Can I interrupt the avatars?", a: t.faqInterrupt },
  { q: "Which languages do they speak?", a: "English for now. Hebrew and Arabic are planned for the AI teachers." },
  { q: "Which browsers work?", a: "Speaking to Sofia works in Chrome, Edge and Safari. In other browsers you type your question, and she still answers aloud." },
  {
    id: "faq-privacy",
    q: "What happens to my voice?",
    a: `With live answers on, our server receives new questions and up to eight recent exchanges. We do not save your talk with Sofia. Your browser turns your voice into text, and some browsers, Chrome for example, use an online service of their maker for that. The microphone is open only during a talk. ${t.faqVoice}`,
  },
  { q: "When do the AI teachers come?", a: t.faqTeachers },
  { q: "Can I get an avatar of my own?", a: "That is planned: you give us photos, and they become an avatar that can teach. The training isn't open yet and has no price, but you can already try every step as a preview.", create: true },
];

interface Props {
  /** Calls for every visitor are switched on. */
  visit?: { avatars: AvatarProfile[]; video: (id: string) => boolean; callS: number; onCall: (id: string) => void };
  onHome: () => void;
  onPart: (part: string) => void;
  /** Opens the page with all avatars. */
  onStart: () => void;
  /** Opens the microphone check before a call with Nancy. */
  onCall: () => void;
  /** Opens the custom module for an own avatar. */
  onCreate: () => void;
}

type UseCase = "sales" | "teaching" | "guide";

export function Home({ visit, onHome, onPart, onStart, onCall, onCreate }: Props) {
  const { talk, talking, end } = useSofia();
  const t = given(Calls);
  const [use, setUse] = useState<UseCase>("sales");
  const [example, setExample] = useState<(typeof TALKS)[number]["id"]>("hello");
  const talkLabel = talking ? "End the talk" : "Talk to Sofia";

  /** An avatar that nobody can call yet: Sofia tells about it. */
  const laterCard = (a: AvatarProfile): CarouselCard => ({
    id: a.id,
    name: a.name,
    about: a.role,
    chip: PLANNED.includes(a) ? "Planned" : "In the making",
    picture: <Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} />,
    icon: "chat",
    action: "Ask Sofia",
    actionLabel: `Ask Sofia about ${a.name}`,
    onAction: () => talk(`Who is ${a.name}?`),
  });
  const cards: CarouselCard[] = [
    { id: "sofia", name: "Sofia", about: "AI avatar, live right here", chip: "Live", live: true, picture: <SofiaSlot />, icon: "mic", action: talkLabel, onAction: talking ? end : () => talk() },
    { id: "nancy", name: "Nancy", about: "AI avatar, talks about products", chip: t.kind, live: true, picture: <Portrait avatar={NANCY} className="hm-photo" alt="Nancy, an AI avatar" />, icon: "phone", action: "Call Nancy", onAction: onCall },
    laterCard(NOA),
    laterCard(RIYA),
    laterCard(DANIEL),
    { id: "own", name: "You", about: "Your own avatar, from photos", chip: "Preview", picture: <OwnArt />, icon: "plus", action: "Create yours", actionLabel: "Create your own avatar", onAction: onCreate },
    laterCard(MEERA),
    laterCard(KABIR),
    laterCard(EITAN),
  ];
  /** Callable, but on none of the module cards. */
  const others = visit?.avatars.filter((a) => !ON_MODULES.includes(a.id)) ?? [];
  const callable = visit?.avatars.length ? visit.avatars.map((a) => ({ name: a.name, call: () => visit.onCall(a.id) })) : [{ name: "Nancy", call: onCall }];
  if (visit) {
    const calls = visit.avatars.map((a): CarouselCard => ({ id: a.id, name: a.name, about: a.role, chip: "Live call", live: true, picture: <Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} />, icon: "phone", action: `Talk to ${a.name}`, onAction: () => visit.onCall(a.id) }));
    // Who can be called now is not "in the making" any more. The card keeps its place: the visitor may be looking at it already.
    for (const c of calls) {
      const i = cards.findIndex((x) => x.id === c.id);
      cards.splice(i < 0 ? 1 : i, i < 0 ? 0 : 1, c);
    }
    if (!calls.some((c) => c.id === NANCY.id)) cards.splice(cards.findIndex((c) => c.id === NANCY.id), 1); // her sales call is another one
  }

  return (
    <div className="hm" id="top">
      <SiteHeader home onHome={onHome} onPart={onPart} onStart={onStart} onTalk={() => talk()} />
      <main>
        <section className="hm-hero" aria-labelledby="hero-title">
          <div className="hm-hero__lines" aria-hidden="true" />
          <div className="hm-hero__glow" aria-hidden="true" />
          <div className="hm-wrap hm-hero__in">
            <div className="hm-hero__text">
              <a className="hm-news" href="#features">
                New: Sofia answers you by voice
                <Icon name="arrowRight" size={14} />
              </a>
              <h1 id="hero-title">
                Talk live with <em>AI&nbsp;avatars</em> that listen
              </h1>
              <p className="hm-lead">Speak naturally with an avatar who listens, answers aloud and lets you interrupt. Right here in your browser, without an account.</p>
              <div className="hm-actions">
                <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onStart}>
                  Start a call
                  <Icon name="arrowRight" size={16} />
                </button>
                <button type="button" className="hm-btn hm-btn--line hm-btn--large" onClick={talking ? end : () => talk()}>
                  <span className="hm-red hm-red--beat" aria-hidden="true" />
                  {talking ? "End the talk" : "Talk to Sofia live"}
                </button>
              </div>
              <p className="hm-print">
                <strong>Free to talk to Sofia</strong> · No sign-up · Interrupt her any time
              </p>
            </div>
            <div className="hm-hero__side">
              <Carousel cards={cards} />
              <div className="hm-ask">
                <span>Try asking Sofia:</span>
                {["What can you do?", "Is Nancy real?"].map((q) => (
                  <button key={q} type="button" className="hm-ask__chip" onClick={() => talk(q)}>
                    “{q}”
                  </button>
                ))}
              </div>
              <p className="hm-tiny">
                Your browser turns your voice into text. Live AI answers use recent messages on our server and may be wrong. <PrivacyLink />
              </p>
            </div>
          </div>
        </section>

        <section className="hm-wrap hm-first" id="modules" aria-labelledby="modules-title">
          <Head center id="modules-title" eyebrow="Modules" title="What do you need an avatar for?" />
          <Modules open={visit?.avatars.map((a) => a.id)} video={(id) => !!visit?.video(id)} line={visit && ((id) => callLine(visit.video(id), visit.callS))} onCall={(id) => (visit ? visit.onCall(id) : onCall())} onAsk={() => talk("Tell me about the AI teachers")} onAvatars={onStart} />
        </section>

        {visit && others.length > 0 && (
          <section className="hm-wrap" id="live-calls" aria-label="Live calls">
            <VisitCards avatars={others} video={visit.video} callS={visit.callS} onCall={visit.onCall} />
          </section>
        )}

        <section className="hm-wrap" aria-labelledby="tools-title">
          <div className="hm-ruled">
            <h2 id="tools-title">Made with open tools and web standards</h2>
          </div>
          <ul className="hm-tools">
            {TOOLS.map(([icon, name]) => (
              <li key={name}>
                <Icon name={icon} size={20} />
                {name}
              </li>
            ))}
          </ul>
        </section>

        <section className="hm-facts" aria-label="In short">
          <dl>
            <Fact big="Free" small="to talk to Sofia, as long as you like" />
            <Fact big="No account" small="no name, no password, no app" />
            <Fact big="Any time" small="you can cut in, and she listens" />
            <Fact big="3 minutes" small="of silence, then the microphone closes" />
          </dl>
        </section>

        <section className="hm-wrap hm-section" aria-labelledby="ways-title">
          <Head center id="ways-title" eyebrow="Get started" title="Three ways to meet an avatar" text={t.waysText} />
          <ul className="hm-ways">
            <Way first eyebrow="On this page" name="Sofia" price="Free" priceText="without a time limit" text="Ask her what UAvatar is, how a call works or who Nancy is. She answers aloud and can open the pages for you.">
              <button type="button" className="hm-btn hm-btn--main" onClick={talking ? end : () => talk()}>
                {talkLabel}
              </button>
              <a className="hm-more" href="#how">
                See example talks <Icon name="arrowRight" size={14} />
              </a>
            </Way>
            <Way eyebrow="In a call" name={t.wayName} price={t.wayPrice} priceText={t.wayPriceText} text={t.wayText}>
              {callable.map((c) => (
                <button key={c.name} type="button" className="hm-btn hm-btn--main" onClick={c.call}>
                  Call {c.name}
                </button>
              ))}
              <a className="hm-more" href="#calls">
                How a call works <Icon name="arrowRight" size={14} />
              </a>
            </Way>
            <Way eyebrow="In the making" name="AI teachers" price="Planned" priceText="for schools, in Israel first" text={t.teachersText}>
              <button type="button" className="hm-btn hm-btn--line" onClick={() => talk("Tell me about the AI teachers")}>
                Ask Sofia about them
              </button>
              <a className="hm-more" href="#use-cases">
                See the use cases <Icon name="arrowRight" size={14} />
              </a>
            </Way>
          </ul>
        </section>

        <section className="hm-wrap hm-section" id="avatars" aria-labelledby="avatars-title">
          <Head id="avatars-title" eyebrow="Avatars" title="Meet the avatars" text={t.avatarsText} />
          <ul className="hm-people">
            <Person name="Sofia" about="Guide on this page" chip="Live" picture={<SofiaPicture alt="Sofia, an AI avatar" />} pill="Say hello" onPill={() => talk("Hello!")} action={talkLabel} live onAction={talking ? end : () => talk()} />
            {visit?.avatars.filter((a) => a.id !== NANCY.id).map((a) => (
              <Person key={a.id} name={a.name} about={a.role} chip={t.kind} picture={<Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} />} action="Start a call" actionLabel={`Start a call with ${a.name}`} live onAction={() => visit.onCall(a.id)} />
            ))}
            <Person name="Nancy" about="Product and sales presenter" chip={t.kind} picture={<Portrait avatar={NANCY} className="hm-photo" alt="Nancy, an AI avatar" />} pill="Who is she?" onPill={() => talk("Who is Nancy?")} action="Start a call" actionLabel="Start a call with Nancy" live onAction={onCall} />
            {TEACHERS.filter((a) => !visit?.avatars.some((v) => v.id === a.id)).map((a) => (
              <Person key={a.id} board name={a.name} about={a.role} chip="In the making" picture={<Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar, at a smart board`} />} pill={`Who is ${a.name}?`} onPill={() => talk(`Who is ${a.name}?`)} action="About the AI teachers" onAction={() => talk("Tell me about the AI teachers")} />
            ))}
            {PLANNED.map((a) => (
              <Person key={a.id} name={a.name} about={a.role} chip="Planned" picture={<Portrait avatar={a} className="hm-photo" alt={`${a.name}, an AI avatar`} />} action="Ask Sofia" actionLabel={`Ask Sofia about ${a.name}`} onAction={() => talk(`Who is ${a.name}?`)} />
            ))}
          </ul>
          <div className="hm-panel">
            <Faces />
            <div className="hm-panel__text">
              <h3>All avatars in one place</h3>
              <p>{t.panelText}</p>
            </div>
            <button type="button" className="hm-btn hm-btn--line" onClick={onStart}>
              Open the avatar page
            </button>
          </div>
        </section>

        <section className="hm-wrap hm-section hm-two" id="calls" aria-labelledby="calls-title">
          <div>
            <Head id="calls-title" eyebrow={t.callsEyebrow} title="A call where you can cut in" text={t.callsText} />
            <Ticks two items={t.callsTicks} />
            <div className="hm-actions hm-actions--row">
              {callable.map((c) => (
                <button key={c.name} type="button" className="hm-btn hm-btn--main" onClick={c.call}>
                  Call {c.name} <Icon name="arrowRight" size={15} />
                </button>
              ))}
              <a className="hm-btn hm-btn--line" href="#how">
                How a talk works
              </a>
            </div>
          </div>
          <figure className="hm-call">
            <div className="hm-call__picture">
              <Portrait avatar={NANCY} className="hm-photo" alt="Nancy, an AI avatar, in a call" />
              <span className="hm-chip hm-call__left">
                <span className="hm-red" aria-hidden="true" />
                Example call
              </span>
              <span className="hm-chip hm-call__right">AI avatar</span>
              <figcaption>
                <p>
                  <b>Nancy</b>
                  Stop me whenever you like. What would you like to compare?
                </p>
                <span className="hm-call__buttons" aria-hidden="true">
                  <span>
                    <Icon name="mic" size={18} />
                  </span>
                  <span>
                    <Icon name="phoneEnd" size={18} />
                  </span>
                </span>
              </figcaption>
            </div>
            <p className="hm-call__note">
              <b>Microphone</b>
              <span>We can hear you</span>
            </p>
          </figure>
        </section>

        <section className="hm-wrap hm-section" id="features" aria-labelledby="features-title">
          <Head id="features-title" eyebrow="Features" title="What makes a talk feel natural" text="It's the small things you would notice in any conversation." />
          <ul className="hm-features">
            {FEATURES.map(([icon, title, text]) => (
              <li key={title}>
                <span className="hm-tile">
                  <Icon name={icon} size={20} />
                </span>
                <h3>{title}</h3>
                <p>{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section className="hm-wrap hm-section hm-two hm-two--speed" id="speed" aria-labelledby="speed-title">
          <div>
            <Head id="speed-title" eyebrow="Speed" title="Quick to answer, quick to stop" text="These times are for prepared answers. New AI answers can take longer. Your device draws her face as she talks." />
            <div className="hm-actions hm-actions--row">
              <button type="button" className="hm-btn hm-btn--main" onClick={() => talk()}>
                Try it yourself <Icon name="arrowRight" size={15} />
              </button>
              <a className="hm-btn hm-btn--line" href="#faq">
                Read the answers
              </a>
            </div>
          </div>
          <div className="hm-speed">
            <div>
              <p className="hm-speed__big">
                {ANSWER_SECONDS}
                <span>s</span>
              </p>
              <p className="hm-speed__label">from your recognised words to her voice</p>
              <WaveArt />
              <p className="hm-tiny hm-tiny--left">Middle value of 12 answers in our own test in December 2026: Chrome on one Windows computer that also held the files, and a simulated visitor. The time your browser needs to understand your words comes on top.</p>
            </div>
            <dl>
              <Fact big={String(LINES)} small="recorded voice lines" />
              <Fact big="24 MB" small="for her face, loaded once and then kept by your browser" />
            </dl>
          </div>
        </section>

        <section className="hm-dark" id="how" aria-labelledby="how-title">
          <div className="hm-wrap hm-dark__in">
            <div>
              <Head id="how-title" eyebrow="How it works" title="From the first hello to a real call" text="Everything works by voice. If you can't speak right now, type, and she still answers aloud." />
              <Steps
                items={[
                  ["Say hello.", "Press “Talk to Sofia” and allow the microphone. She greets you and listens."],
                  ["Ask, or cut in.", "Use your own words. You don't have to wait until she has finished."],
                  ["Let her take you there.", "Ask for a tour of this page, or for a call with Nancy, and she opens it."],
                ]}
              />
              <p className="hm-say">
                <Icon name="mic" size={16} />
                <span>“Show me around”</span>
                <button type="button" onClick={() => talk("Show me around")}>
                  Try it
                </button>
              </p>
              <div className="hm-actions hm-actions--row">
                <button type="button" className="hm-btn hm-btn--main" onClick={talking ? end : () => talk()}>
                  {talkLabel} <Icon name="arrowRight" size={15} />
                </button>
                <button type="button" className="hm-btn hm-btn--night" onClick={onStart}>
                  Choose an avatar
                </button>
              </div>
            </div>
            <Tabs
              label="Example talks"
              look="files"
              focusPanel
              at={example}
              onAt={setExample}
              tabs={TALKS.map((t) => ({
                id: t.id,
                label: t.label,
                panel: (
                  <dl className="hm-script">
                    {t.lines.map(([who, text], i) => (
                      <div key={i} data-who={who}>
                        <dt>{who}</dt>
                        <dd>{text}</dd>
                      </div>
                    ))}
                  </dl>
                ),
              }))}
            />
          </div>
        </section>

        <section className="hm-uses" id="use-cases" aria-labelledby="uses-title">
          <div className="hm-wrap">
            <Head center id="uses-title" eyebrow="Use cases" title="Where a face helps more than a form" />
            <Tabs<UseCase>
              label="Use cases"
              look="pills"
              at={use}
              onAt={setUse}
              tabs={[
                {
                  id: "sales",
                  label: "Sales",
                  panel: (
                    <Use word="Sales" picture={<Portrait avatar={NANCY} className="hm-photo" alt="" />} title="A presenter with time for every question" text={t.salesText} items={[t.salesTick, "Can be interrupted at any time", "Says openly that she is an AI"]}>
                      <button type="button" className="hm-textlink" onClick={onCall}>
                        Call Nancy <Icon name="arrowRight" size={14} />
                      </button>
                    </Use>
                  ),
                },
                {
                  id: "teaching",
                  label: "Teaching",
                  panel: (
                    <Use word="Teaching" picture={<Portrait avatar={NOA} className="hm-photo" alt="" />} title="A patient teacher for the whole class" text="The AI teacher joins a live video call, explains each step on a smart board and stops when a student asks. We are building it now." items={["Works from the school's own documents", "Answers, then goes on from the same place", "English first, then Hebrew and Arabic"]}>
                      <button type="button" className="hm-textlink" onClick={onCreate}>
                        See how you'll make your own teacher <Icon name="arrowRight" size={14} />
                      </button>
                    </Use>
                  ),
                },
                {
                  id: "guide",
                  label: "Website guide",
                  panel: (
                    <Use word="Guide" picture={<SofiaPicture />} title="Someone who knows the way" text="Sofia is the example: she answers short questions, scrolls to the right part of the page and opens the next one." items={["Runs in the visitor's browser", "Answers spoken and typed questions", "Optional live answers can be wrong"]}>
                      <button type="button" className="hm-textlink" onClick={() => talk("Show me around")}>
                        Let Sofia show you around <Icon name="arrowRight" size={14} />
                      </button>
                    </Use>
                  ),
                },
              ]}
            />
          </div>
        </section>

        <section className="hm-wrap hm-section" id="own-avatar" aria-labelledby="own-title">
          <div className="hm-box hm-own">
            <div>
              <Head id="own-title" eyebrow="Your own avatar" title="An avatar with your own face" text="Photos of you, or of a person you choose, become an avatar that can teach. The training isn't open yet, but you can already try every step." />
              <Steps
                dark
                items={[
                  ["Upload photos.", "Of one person, who has agreed to it."],
                  ["Let it train.", "The plan is about three hours for one avatar."],
                  ["Approve it.", "You watch a sample lesson. Nothing goes live without your yes."],
                ]}
              />
            </div>
            <div className="hm-price">
              <p className="hm-price__name">Preview</p>
              <p className="hm-price__big">
                <b>Try the steps</b>
              </p>
              <Ticks items={["Photos, voice, training and check", "With your photos or with samples", "Nothing is uploaded and nothing is trained", "No price yet, and not open for orders"]} />
              <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onCreate}>
                Create your own avatar
              </button>
              <button type="button" className="hm-btn hm-btn--line" onClick={() => talk("Can I have an avatar of my own?")}>
                Ask Sofia about it
              </button>
            </div>
          </div>
        </section>

        <section className="hm-wrap hm-section hm-faq" id="faq" aria-labelledby="faq-title">
          <div className="hm-faq__head">
            <Head id="faq-title" eyebrow="FAQ" title="Good to know" text="Short answers about the avatars, your microphone and what comes next." plain />
            <div className="hm-actions hm-actions--row">
              <button type="button" className="hm-btn hm-btn--main" onClick={() => talk()}>
                Ask Sofia <Icon name="arrowRight" size={15} />
              </button>
              <button type="button" className="hm-btn hm-btn--line" onClick={onStart}>
                Choose an avatar
              </button>
            </div>
          </div>
          <div className="hm-faq__list">
            {faq(t).map((f) => (
              <details key={f.q} id={f.id}>
                <summary>
                  {f.q}
                  <span aria-hidden="true">+</span>
                </summary>
                <p>
                  {f.a}
                  {f.create && (
                    <button type="button" className="hm-textlink" onClick={onCreate}>
                      Create your own avatar <Icon name="arrowRight" size={14} />
                    </button>
                  )}
                </p>
              </details>
            ))}
          </div>
        </section>

        <section className="hm-wrap hm-last" aria-labelledby="last-title">
          <div className="hm-last__in">
            <Faces />
            <h2 id="last-title">Say hello to an AI avatar</h2>
            <p>{t.lastText}</p>
            <div className="hm-actions">
              <button type="button" className="hm-btn hm-btn--main hm-btn--large" onClick={onStart}>
                Start a call <Icon name="arrowRight" size={16} />
              </button>
              <button type="button" className="hm-btn hm-btn--night hm-btn--large" onClick={talking ? end : () => talk()}>
                <span className="hm-red hm-red--beat" aria-hidden="true" />
                {talking ? "End the talk" : "Talk to Sofia live"}
              </button>
            </div>
            <p className="hm-last__links">
              Look again: <a href="#avatars">Avatars</a> <a href="#features">Features</a> <a href="#how">How it works</a> <a href="#use-cases">Use cases</a> <a href="#faq">FAQ</a>
            </p>
          </div>
        </section>
      </main>
      <Footer text={t.footText} callable={callable} onStart={onStart} onCreate={onCreate} onTalk={() => talk()} />
    </div>
  );
}

/** The answer about privacy is closed at first: the link opens it. */
function PrivacyLink() {
  const open = () => document.getElementById("faq-privacy")?.setAttribute("open", "");
  return (
    <a href="#faq-privacy" onClick={open}>
      Privacy
    </a>
  );
}

function Footer({ text, callable, onStart, onCreate, onTalk }: { text: string; callable: { name: string; call: () => void }[]; onStart: () => void; onCreate: () => void; onTalk: () => void }) {
  return (
    <footer className="hm-foot">
      <div className="hm-wrap hm-foot__in">
        <div>
          <Brand tone="dark" />
          <p>{text}</p>
        </div>
        <nav aria-label="Avatars">
          <h2>Avatars</h2>
          <ul>
            <li>
              <button type="button" onClick={onTalk}>
                Talk to Sofia
              </button>
            </li>
            {callable.map((c) => (
              <li key={c.name}>
                <button type="button" onClick={c.call}>
                  Call {c.name}
                </button>
              </li>
            ))}
            <li>
              <button type="button" onClick={onStart}>
                Avatar page
              </button>
            </li>
            <li>
              <button type="button" onClick={onCreate}>
                Create your own avatar
              </button>
            </li>
          </ul>
        </nav>
        <nav aria-label="Use cases">
          <h2>Use cases</h2>
          <ul>
            <li>
              <a href="#use-cases">Sales</a>
            </li>
            <li>
              <a href="#use-cases">Teaching</a>
            </li>
            <li>
              <a href="#use-cases">Website guide</a>
            </li>
          </ul>
        </nav>
        <nav aria-label="This page">
          <h2>This page</h2>
          <ul>
            <li>
              <a href="#features">Features</a>
            </li>
            <li>
              <a href="#speed">Speed</a>
            </li>
            <li>
              <a href="#how">How it works</a>
            </li>
            <li>
              <a href="#faq">Questions and answers</a>
            </li>
          </ul>
        </nav>
        <nav aria-label="Legal">
          <h2>Legal</h2>
          <ul>
            <li>
              <PrivacyLink />
            </li>
            <li>
              <a href={SOFIA_CREDITS} target="_blank" rel="noopener">
                Credits and licences
              </a>
            </li>
            <li>
              <a href="/credits.html" target="_blank" rel="noopener">
                Models and programs
              </a>
            </li>
          </ul>
        </nav>
      </div>
      <div className="hm-foot__line">
        <div className="hm-wrap">
          <p>© 2026 UAvatar-Live. Everybody you can meet on this site is an AI avatar. Names of other products belong to their owners.</p>
        </div>
      </div>
    </footer>
  );
}

function Head({ id, eyebrow, title, text, center = false, plain = false }: { id: string; eyebrow: string; title: string; text?: string; center?: boolean; plain?: boolean }) {
  return (
    <div className={`hm-head${center ? " hm-head--center" : ""}${plain ? " hm-head--plain" : ""}`}>
      <p className="hm-eyebrow">{eyebrow}</p>
      <h2 id={id}>{title}</h2>
      {text && <p className="hm-lead">{text}</p>}
    </div>
  );
}

const Fact = ({ big, small }: { big: string; small: string }) => (
  <div>
    <dt>{small}</dt>
    <dd>{big}</dd>
  </div>
);

function Way({ first = false, eyebrow, name, price, priceText, text, children }: { first?: boolean; eyebrow: string; name: string; price: string; priceText: string; text: string; children: ReactNode }) {
  return (
    <li className={first ? "hm-way hm-way--first" : "hm-way"}>
      <p className="hm-eyebrow">{eyebrow}</p>
      <h3>{name}</h3>
      <p className="hm-way__price">
        <b>{price}</b> {priceText}
      </p>
      <p className="hm-way__text">{text}</p>
      <div className="hm-way__go">{children}</div>
    </li>
  );
}

function Person(p: { board?: boolean; name: string; about: string; chip: string; picture: ReactNode; pill?: string; onPill?: () => void; action: string; actionLabel?: string; live?: boolean; onAction: () => void }) {
  return (
    <li className={p.board ? "hm-person hm-person--board" : "hm-person"}>
      <div className="hm-person__picture">
        {p.picture}
        <span className="hm-chip">{p.chip}</span>
        {p.pill && (
          <button type="button" className="hm-pill" onClick={p.onPill} aria-label={`${p.pill}: Sofia answers`}>
            <span className="hm-play">
              <Icon name="play" size={12} />
            </span>
            {p.pill}
          </button>
        )}
      </div>
      <div className="hm-person__text">
        <h3>{p.name}</h3>
        <p>{p.about}</p>
        <button type="button" className="hm-btn hm-btn--line" onClick={p.onAction} aria-label={p.actionLabel}>
          {p.live && <span className="hm-red" aria-hidden="true" />}
          {p.action}
        </button>
      </div>
    </li>
  );
}

const Faces = () => (
  <ul className="hm-faces" aria-hidden="true">
    <li>
      <SofiaPicture round />
    </li>
    {[NANCY, ...TEACHERS, ...PLANNED].map((a) => (
      <li key={a.id} style={{ "--x": a.face.x, "--y": a.face.y, "--zoom": a.face.zoom } as CSSProperties}>
        <Portrait avatar={a} alt="" />
      </li>
    ))}
  </ul>
);

const Ticks = ({ items, two = false }: { items: ReactNode[]; two?: boolean }) => (
  <ul className={two ? "hm-ticks hm-ticks--two" : "hm-ticks"}>
    {items.map((item, i) => (
      <li key={i}>
        <Icon name="check" size={16} />
        <span>{item}</span>
      </li>
    ))}
  </ul>
);

const Steps = ({ items, dark = false }: { items: [string, string][]; dark?: boolean }) => (
  <ol className={dark ? "hm-steps hm-steps--dark" : "hm-steps"}>
    {items.map(([title, text]) => (
      <li key={title}>
        <p>
          <strong>{title}</strong> {text}
        </p>
      </li>
    ))}
  </ol>
);

function Use({ word, picture, title, text, items, children }: { word: string; picture: ReactNode; title: string; text: string; items: string[]; children: ReactNode }) {
  return (
    <div className="hm-use">
      <div className="hm-use__picture">
        {picture}
        <p aria-hidden="true">{word}</p>
      </div>
      <div className="hm-use__text">
        <h3>{title}</h3>
        <p>{text}</p>
        <Ticks items={items} />
        {children}
      </div>
    </div>
  );
}
