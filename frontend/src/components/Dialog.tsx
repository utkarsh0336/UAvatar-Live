import { useEffect, useId, useRef, type MouseEvent, type ReactNode } from "react";
import { Icon } from "./Icon";

interface Props {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
  /** The name of the ✕ for a screen reader; the school gives it in the language of the page. */
  closeLabel?: string;
  /** Something is being done that cannot be called back: until it is done, neither the ✕ nor Esc nor a click beside the dialog closes it. */
  busy?: boolean;
}

/**
 * A native modal dialog. The browser keeps the focus inside, closes it with Esc or a click beside it, and gives the focus back afterwards.
 * The element with `data-first` gets the focus: the first field, or the safe answer to a question.
 */
export function Dialog({ open, title, onClose, children, closeLabel = "Close", busy = false }: Props) {
  const box = useRef<HTMLDialogElement>(null);
  const heading = useId();
  useEffect(() => {
    const dialog = box.current;
    if (open && dialog && !dialog.open) {
      dialog.showModal();
      dialog.querySelector<HTMLElement>("[data-first]")?.focus();
    }
    if (!open && dialog?.open) dialog.close();
  }, [open]);

  // Safari does not know `closedby`: there a click beside the dialog is found by its place.
  const beside = (e: MouseEvent<HTMLDialogElement>) => {
    if (busy || "closedBy" in HTMLDialogElement.prototype || e.target !== e.currentTarget) return;
    const r = e.currentTarget.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) onClose();
  };

  return (
    <dialog
      ref={box}
      className="uav-dialog"
      aria-labelledby={heading}
      closedby={busy ? "none" : "any"}
      // Esc: the event "close" comes only with the next picture on the screen. On a busy PC the next key is pressed by then, so the page has to know it at once.
      onCancel={(e) => e.target === e.currentTarget && (busy ? e.preventDefault() : onClose())}
      onClose={() => !box.current?.open && onClose()} // it was opened again in the meantime: then it stays open
      onClick={beside}
    >
      {open && (
        <>
          <button type="button" className="uav-dialog__close" onClick={onClose} disabled={busy} aria-label={closeLabel}>
            <Icon name="close" size={18} />
          </button>
          <h1 id={heading}>{title}</h1>
          {children}
        </>
      )}
    </dialog>
  );
}
