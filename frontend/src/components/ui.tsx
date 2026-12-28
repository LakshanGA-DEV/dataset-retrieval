import { AlertTriangle, CheckCircle2, Info, LoaderCircle, SearchX, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { percent } from "../format";
import { useShared } from "../state";

/** Circular score. The label names exactly what is measured; an unknown score shows a dash, not zero. */
export function ScoreRing({ value, label, size = 70, tone = "teal", hint }: {
  value: number | null; label?: string; size?: number; tone?: "teal" | "violet"; hint?: string;
}) {
  const stroke = Math.max(4, size * 0.09);
  const radius = (size - stroke) / 2;
  const length = 2 * Math.PI * radius;
  const text = value === null ? "–" : `${Math.round(value * 100)}%`;
  return (
    <div className={`ring ring--${tone}`} title={hint}>
      {label && <span className="ring__label">{label}</span>}
      <span className="ring__dial" style={{ width: size, height: size }} role="img"
        aria-label={`${label ?? "Score"}: ${value === null ? "not known" : percent(value)}`}>
        <svg width={size} height={size} aria-hidden="true">
          <circle cx={size / 2} cy={size / 2} r={radius} strokeWidth={stroke} className="ring__track" />
          {value !== null && (
            <circle cx={size / 2} cy={size / 2} r={radius} strokeWidth={stroke} className="ring__value" strokeDasharray={length}
              strokeDashoffset={length * (1 - value)} style={{ "--ring": length } as React.CSSProperties}
              transform={`rotate(-90 ${size / 2} ${size / 2})`} />
          )}
        </svg>
        <span className="ring__text" style={{ fontSize: size * 0.24 }} aria-hidden="true">{text}</span>
      </span>
    </div>
  );
}

export function Meter({ value, tone = "teal" }: { value: number | null; tone?: "teal" | "violet" }) {
  return (
    <span className={`meter meter--${tone}`} aria-hidden="true">
      {value !== null && <span style={{ width: `${Math.max(2, value * 100)}%` }} />}
    </span>
  );
}

export function Modal({ title, onClose, children, wide }: {
  title: string; onClose: () => void; children: ReactNode; wide?: boolean;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const dialog = box.current;
    const before = document.activeElement as HTMLElement | null;
    // showModal gives the focus trap, Escape handling and inert background. jsdom lacks it.
    if (dialog && !dialog.open) { if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", ""); }
    return () => before?.focus?.();
  }, []);
  return createPortal(
    // eslint-disable-next-line jsx-a11y/no-noninteractive-element-interactions, jsx-a11y/click-events-have-key-events -- Escape also closes
    <dialog ref={box} className={`modal ${wide ? "modal--wide" : ""}`} aria-labelledby={id}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      onClick={(event) => { if (event.target === box.current) onClose(); }}>
      <div className="modal__body">
        <header className="modal__head">
          <h2 id={id}>{title}</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close"><X size={20} /></button>
        </header>
        {children}
      </div>
    </dialog>, document.body);
}

export function Confirm({ title, text, action, onConfirm, onClose }: {
  title: string; text: string; action: string; onConfirm: () => Promise<void> | void; onClose: () => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Modal title={title} onClose={onClose}>
      <p>{text}</p>
      <div className="modal__actions">
        <button type="button" className="button button--quiet" onClick={onClose}>Keep</button>
        <button type="button" className="button button--danger" disabled={busy}
          onClick={async () => { setBusy(true); await onConfirm(); onClose(); }}>{action}</button>
      </div>
    </Modal>
  );
}

/** Button with a floating panel that closes on Escape, outside clicks and focus leaving. */
export function Popover({ label, className, trigger, children, onOpen }: {
  label: string; className?: string; trigger: ReactNode; children: (close: () => void) => ReactNode; onOpen?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const outside = (event: Event) => { if (!root.current?.contains(event.target as Node)) setOpen(false); };
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") { setOpen(false); button.current?.focus(); } };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("focusin", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("focusin", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  return (
    <div className="popover" ref={root}>
      <button ref={button} type="button" className={className} aria-label={label} aria-expanded={open}
        onClick={() => { if (!open) onOpen?.(); setOpen(!open); }}>{trigger}</button>
      {open && <div className="popover__panel" role="group" aria-label={label}>{children(() => setOpen(false))}</div>}
    </div>
  );
}

/** `page` marks a message that replaces the whole page, so its title becomes the main heading. */
export function State({ kind, title, children, page = false }: { kind: "empty" | "error" | "loading" | "info"; title: string; children?: ReactNode; page?: boolean }) {
  const Icon = { empty: SearchX, error: AlertTriangle, loading: LoaderCircle, info: Info }[kind];
  return (
    <div className={`state state--${kind}`} role={kind === "error" ? "alert" : "status"}>
      <Icon size={30} strokeWidth={1.600} aria-hidden="true" />
      {page ? <h1 className="state__title">{title}</h1> : <p className="state__title">{title}</p>}
      {children && <div className="state__text">{children}</div>}
    </div>
  );
}

export function CardSkeletons({ count = 3 }: { count?: number }) {
  return (
    <div aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <div className="card card--skeleton" key={i}>
          <span className="skeleton skeleton--art" />
          <span className="skeleton-lines"><span className="skeleton" /><span className="skeleton" /><span className="skeleton" /></span>
          <span className="skeleton skeleton--ring" /><span className="skeleton skeleton--button" />
        </div>
      ))}
    </div>
  );
}

export function Toasts() {
  const { toasts, dismiss } = useShared();
  return (
    <div className="toasts" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div className={`toast toast--${toast.kind}`} key={toast.id}>
          {toast.kind === "success" ? <CheckCircle2 size={18} /> : toast.kind === "error" ? <AlertTriangle size={18} /> : <Info size={18} />}
          <span>{toast.text}</span>
          <button type="button" onClick={() => dismiss(toast.id)} aria-label="Dismiss"><X size={16} /></button>
        </div>
      ))}
    </div>
  );
}

export function Choice({ label, value, options, onChange }: {
  label: string; value: string; options: [string, string][]; onChange: (value: string) => void;
}) {
  return (
    <label className="field"><span>{label}</span>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
      </select>
    </label>
  );
}
