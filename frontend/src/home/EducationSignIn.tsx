import { useEffect, useState, type MouseEvent } from "react";
import { educationAddress, SHOW } from "./education";

/** "": nobody can reach the module from here. */
export const EDUCATION = educationAddress(import.meta.env.VITE_EDUCATION_URL, window.location.hostname);

/** "Sign In for Education Module", in two lines so that the button stays short. On this PC it looks first whether the module is open: the browser's own error page would say nothing useful. */
export function EducationSignIn({ className = "" }: { className?: string }) {
  const [closed, setClosed] = useState(false);
  useEffect(() => {
    if (!closed) return;
    const later = setTimeout(() => setClosed(false), 12_000);
    return () => clearTimeout(later);
  }, [closed]);
  if (!EDUCATION) return null;
  const go = (e: MouseEvent) => {
    if (EDUCATION !== SHOW || e.ctrlKey || e.metaKey || e.shiftKey) return;
    e.preventDefault();
    fetch(EDUCATION, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(3000) }).then(
      () => window.location.assign(EDUCATION),
      () => setClosed(true),
    );
  };
  return (
    <span className={`hm-edu ${className}`}>
      <a className="hm-btn hm-btn--soft hm-edu__button" href={EDUCATION} onClick={go}>
        <span>
          Sign In for <span>Education Module</span>
        </span>
      </a>
      <span className="hm-edu__note" role="status">
        {closed && (
          <span>
            The education module is not open on this computer. Start it in the folder frontend with <code>npm run show</code>, then click again.
          </span>
        )}
      </span>
    </span>
  );
}
