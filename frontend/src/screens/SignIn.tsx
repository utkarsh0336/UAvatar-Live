import { useId, useState, type FormEvent } from "react";
import { AVATARS } from "../avatars";
import { Brand, Portrait } from "../components/Brand";
import { Icon } from "../components/Icon";

interface Props {
  initialName: string;
  onContinue: (displayName: string) => void;
  /** Hosted deployments ask for an access code; the server checks it and sets an HttpOnly cookie. */
  accessRequired?: boolean;
  onAccessGranted?: () => void;
}

/**
 * Preview entry screen. Authentication is not wired yet, so this screen collects
 * no credentials: it offers a clearly labelled "Continue to preview" action and an
 * optional first name: kept in this browser tab and sent to the call only so Nancy can greet the caller by it.
 */
export function SignIn({ initialName, onContinue, accessRequired = false, onAccessGranted }: Props) {
  const [name, setName] = useState(initialName);
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState("");
  const [checking, setChecking] = useState(false);
  const nameId = useId();
  const hintId = useId();
  const codeId = useId();
  const codeErrId = useId();
  const nancy = AVATARS[0];

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (accessRequired) {
      if (!code.trim()) {
        setCodeError("Enter the access code you were given.");
        return;
      }
      setChecking(true);
      setCodeError("");
      try {
        const r = await fetch("/api/access", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ code: code.trim() }),
          credentials: "same-origin",
        });
        if (!r.ok) {
          const body = (await r.json().catch(() => ({}))) as { error?: string };
          setCodeError(r.status === 401 ? "That access code isn't right." : body.error ?? "Couldn't check the code. Try again.");
          return;
        }
        onAccessGranted?.();
      } catch {
        setCodeError("Couldn't reach the server. Check your connection and try again.");
        return;
      } finally {
        setChecking(false);
      }
    }
    onContinue(name.trim().slice(0, 40));
  };

  return (
    <main className="uav-signin">
      <section className="uav-signin__hero" aria-labelledby="hero-title">
        <div className="uav-signin__hero-top">
          <Brand tone="light" />
        </div>
        <div className="uav-signin__hero-body">
          <h1 id="hero-title" className="uav-hero-title">
            Real conversations,
            <span className="uav-hero-title__soft"> face to face.</span>
          </h1>
          <p className="uav-hero-lead">Speak naturally with a live AI presenter who listens, answers, and lets you interrupt.</p>
          {nancy && (
            <figure className="uav-hero-portrait">
              <Portrait avatar={nancy} className="uav-hero-portrait__img" eager alt={`${nancy.name}, your presenter`} />
              <figcaption className="uav-glass-chip">
                <span className="uav-dot uav-dot--live" aria-hidden="true" />
                {nancy.name} · {nancy.role}
              </figcaption>
            </figure>
          )}
          <ul className="uav-hero-points">
            <li>
              <Icon name="mic" size={18} /> Just talk: no typing
            </li>
            <li>
              <Icon name="sparkle" size={18} /> Interrupt any time
            </li>
            <li>
              <Icon name="camera" size={18} /> Camera optional
            </li>
          </ul>
        </div>
      </section>

      <section className="uav-signin__panel" aria-labelledby="signin-title">
        <div className="uav-signin__panel-brand">
          <Brand tone="dark" />
        </div>
        <form className="uav-form" onSubmit={submit} noValidate>
          <span className="uav-badge">Preview</span>
          <h2 id="signin-title" className="uav-form__title">
            Welcome to UAvatar-Live
          </h2>
          {accessRequired ? (
            <p className="uav-form__lead">
              This preview is private. Enter the access code you were given.
            </p>
          ) : (
            <p className="uav-form__lead">
              Sign-in isn't connected in this preview. No account or password is needed, and nothing you enter leaves this
              browser tab.
            </p>
          )}

          {accessRequired && (
            <label className="uav-field" htmlFor={codeId}>
              <span className="uav-field__label">Access code</span>
              <input
                id={codeId}
                className="uav-input"
                type="password"
                autoComplete="current-password"
                maxLength={200}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                aria-invalid={codeError ? true : undefined}
                aria-describedby={codeError ? codeErrId : undefined}
              />
              {codeError && (
                <span id={codeErrId} className="uav-field__error" role="alert">
                  {codeError}
                </span>
              )}
            </label>
          )}

          <label className="uav-field" htmlFor={nameId}>
            <span className="uav-field__label">
              Your first name <span className="uav-field__optional">(optional)</span>
            </span>
            <input
              id={nameId}
              className="uav-input"
              type="text"
              autoComplete="given-name"
              maxLength={40}
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Alex"
              aria-describedby={hintId}
            />
            <span id={hintId} className="uav-field__hint">
              Used only to greet you, on screen and by voice in the call. Not saved.
            </span>
          </label>

          <button type="submit" className="uav-btn uav-btn--primary uav-btn--block" disabled={checking}>
            {checking ? "Checking…" : "Continue to preview"}
          </button>
          <p className="uav-form__foot">Real sign-in will appear here once authentication is connected.</p>
        </form>
      </section>
    </main>
  );
}
