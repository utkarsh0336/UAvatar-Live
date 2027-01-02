import { use, useEffect, useId, useRef, useState, type MouseEvent } from "react";
import { Brand } from "../components/Brand";
import { Icon } from "../components/Icon";
import { Calls, type CallTexts } from "./calls";
import { EducationSignIn } from "./EducationSignIn";

/** The parts of the home page (their ids), and "create", the custom module. Sofia scrolls to some of them: see SECTIONS in public/assets/sofia/v3/brain.js. */
interface Item {
  title: string;
  text: string;
  part: string;
}
const menus = (t: CallTexts): { label: string; items: Item[] }[] => [
  {
    label: "Avatars",
    items: [
      { title: "Sofia", text: "The guide on this page, live and free", part: "avatars" },
      { title: t.menuName, text: t.menuText, part: "calls" },
      { title: t.menuTeachers, text: t.menuTeachersText, part: "avatars" },
      { title: "Create your own avatar", text: "From photos to a teacher, as a preview", part: "create" },
    ],
  },
  {
    label: "Features",
    items: [
      { title: "What a talk can do", text: "Interrupt, type, be shown around", part: "features" },
      { title: "Speed", text: "How fast she answers, as measured", part: "speed" },
      { title: "Example talks", text: "What people say, and what she answers", part: "how" },
    ],
  },
];
const LINKS: { label: string; part: string }[] = [
  { label: "Modules", part: "modules" },
  { label: "How it works", part: "how" },
  { label: "Use cases", part: "use-cases" },
  { label: "FAQ", part: "faq" },
];

interface Props {
  /** True on the home page: links to its parts then work as plain anchors. */
  home: boolean;
  onHome: () => void;
  /** Opens the home page at one of its parts. */
  onPart: (part: string) => void;
  onStart: () => void;
  onTalk: () => void;
}

export function SiteHeader({ home, onHome, onPart, onStart, onTalk }: Props) {
  const MENUS = menus(use(Calls));
  const [open, setOpen] = useState(false);
  const panel = useId();
  const burger = useRef<HTMLButtonElement>(null);
  const to = (part: string, after?: () => void) => ({
    href: `#${part}`,
    onClick: (e: MouseEvent) => {
      setOpen(false);
      after?.();
      if (home && part !== "create") return;
      e.preventDefault();
      onPart(part);
    },
  });

  useEffect(() => {
    if (!open) return;
    const wide = matchMedia("(min-width: 1024px)");
    const close = () => setOpen(false);
    const key = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      close();
      burger.current?.focus();
    };
    wide.addEventListener("change", close);
    document.addEventListener("keydown", key);
    return () => {
      wide.removeEventListener("change", close);
      document.removeEventListener("keydown", key);
    };
  }, [open]);

  return (
    <header className="hm-header">
      <div className="hm-wrap hm-header__in">
        <a
          className="hm-logo"
          href="/"
          aria-label="UAvatar-Live, first page"
          onClick={(e) => {
            e.preventDefault();
            setOpen(false);
            onHome();
          }}
        >
          <Brand tone="dark" />
        </a>
        <nav className="hm-nav" aria-label="Main">
          <ul>
            {MENUS.map((menu) => (
              <Menu key={menu.label} label={menu.label} items={menu.items} to={to} />
            ))}
            {LINKS.map((l) => (
              <li key={l.part}>
                <a className="hm-nav__link" {...to(l.part)}>
                  {l.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="hm-header__right">
          <EducationSignIn className="hm-header__edu" />
          <button type="button" className="hm-btn hm-btn--small hm-btn--soft hm-header__talk" onClick={onTalk}>
            Talk to Sofia
          </button>
          <button type="button" className="hm-btn hm-btn--small hm-btn--main" onClick={onStart}>
            Start a call
            <Icon name="arrowRight" size={15} />
          </button>
          <button ref={burger} type="button" className="hm-burger" aria-expanded={open} aria-controls={panel} aria-label="Menu" onClick={() => setOpen((o) => !o)}>
            <Icon name={open ? "close" : "menu"} size={18} />
          </button>
        </div>
      </div>

      <div id={panel} className="hm-mobile" data-open={open}>
        <nav className="hm-mobile__list" aria-label="Menu">
          {MENUS.map((menu) => (
            <details key={menu.label}>
              <summary>
                {menu.label}
                <Icon name="chevronDown" size={16} />
              </summary>
              <ul>
                {menu.items.map((i) => (
                  <li key={i.title}>
                    <a className="hm-menu__item" {...to(i.part)}>
                      <b>{i.title}</b>
                      <span>{i.text}</span>
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          ))}
          {LINKS.map((l) => (
            <a key={l.part} className="hm-mobile__link" {...to(l.part)}>
              {l.label}
              <Icon name="arrowRight" size={16} />
            </a>
          ))}
        </nav>
        <div className="hm-mobile__foot">
          <EducationSignIn className="hm-mobile__edu" />
          <button
            type="button"
            className="hm-btn hm-btn--line"
            onClick={() => {
              setOpen(false);
              onTalk();
            }}
          >
            <span className="hm-red" aria-hidden="true" />
            Talk to Sofia
          </button>
          <button
            type="button"
            className="hm-btn hm-btn--main"
            onClick={() => {
              setOpen(false);
              onStart();
            }}
          >
            Start a call
          </button>
        </div>
      </div>
    </header>
  );
}

/** A plain list of links behind a button. It opens with a click or a key; a mouse may also just point at it. */
function Menu({ label, items, to }: { label: string; items: Item[]; to: (part: string, after?: () => void) => { href: string; onClick: (e: MouseEvent) => void } }) {
  const [open, setOpen] = useState(false);
  const pointed = useRef(false);
  const button = useRef<HTMLButtonElement>(null);
  const id = useId();
  return (
    <li
      className="hm-menu"
      onPointerEnter={(e) => {
        if (e.pointerType !== "mouse") return;
        pointed.current = true;
        setOpen(true);
      }}
      onPointerLeave={(e) => {
        if (e.pointerType !== "mouse") return;
        pointed.current = false;
        setOpen(false);
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || !open) return;
        setOpen(false);
        button.current?.focus();
      }}
    >
      <button ref={button} type="button" className="hm-nav__link" aria-expanded={open} aria-controls={id} onClick={(e) => setOpen(e.detail > 0 && pointed.current ? true : !open)}>
        {label}
        <Icon name="chevronDown" size={14} />
      </button>
      <div id={id} className="hm-menu__panel" data-open={open}>
        <ul>
          {items.map((i) => (
            <li key={i.title}>
              <a className="hm-menu__item" {...to(i.part, () => setOpen(false))}>
                <b>{i.title}</b>
                <span>{i.text}</span>
              </a>
            </li>
          ))}
        </ul>
      </div>
    </li>
  );
}
