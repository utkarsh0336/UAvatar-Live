import { useId, useState, type FormEvent } from "react";
import { Dialog } from "./Dialog";

interface Props {
  open: boolean;
  onClose: () => void;
  onGranted: () => void;
}

/**
 * The access code, asked only when a call is started on a server that demands one (GET /api/access says `required`).
 * The server checks the code and sets an HttpOnly cookie; the page never keeps it.
 */
export function CodeDialog({ open, onClose, onGranted }: Props) {
  return (
    <Dialog open={open} title="Calls here are private" onClose={onClose}>
      <CodeForm onGranted={onGranted} />
    </Dialog>
  );
}

function CodeForm({ onGranted }: { onGranted: () => void }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const field = useId();
  const problem = useId();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!code.trim()) return setError("Enter the access code you were given.");
    setChecking(true);
    setError("");
    try {
      const r = await fetch("/api/access", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code.trim() }),
        credentials: "same-origin",
      });
      if (r.ok) return onGranted();
      const body = (await r.json().catch(() => ({}))) as { error?: string };
      setError(r.status === 401 ? "That access code isn't right." : (body.error ?? "Couldn't check the code. Try again."));
    } catch {
      setError("Couldn't reach the server. Check your connection and try again.");
    } finally {
      setChecking(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      <p className="uav-muted">Enter the access code you were given, and the microphone check opens.</p>
      <label className="uav-field" htmlFor={field}>
        <span className="uav-field__label">Access code</span>
        <input id={field} className="uav-input" type="password" autoComplete="current-password" maxLength={200} value={code} onChange={(e) => setCode(e.target.value)} aria-invalid={error ? true : undefined} aria-describedby={error ? problem : undefined} data-first />
        {error && (
          <span id={problem} className="uav-field__error" role="alert">
            {error}
          </span>
        )}
      </label>
      <button type="submit" className="uav-btn uav-btn--primary uav-btn--block" disabled={checking}>
        {checking ? "Checking…" : "Go on to the call"}
      </button>
    </form>
  );
}
