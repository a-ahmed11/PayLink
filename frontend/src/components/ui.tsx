import { useState } from "react";
import type { ReactNode } from "react";
import {
  AlertTriangle, CheckCircle2, Clock3, Inbox, RotateCcw, Search, ShieldX, XCircle, X,
  ChevronLeft, ChevronRight,
} from "lucide-react";
import { splitWords } from "../lib/format";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-xl border border-line bg-white ${className}`}>{children}</section>;
}

export function CardHeader({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 px-5 pt-4 pb-3">
      <div>
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {hint && <p className="mt-0.5 text-[13px] text-ink-mute">{hint}</p>}
      </div>
      {action}
    </div>
  );
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-ink-soft">{subtitle}</p>}
      </div>
      {action}
    </div>
  );
}

type Tone = "ok" | "wait" | "bad" | "neutral";
const STATUS: Record<string, { tone: Tone; icon: typeof Clock3; label?: string }> = {
  Completed: { tone: "ok", icon: CheckCircle2 },
  Failed: { tone: "bad", icon: XCircle },
  Rejected: { tone: "bad", icon: ShieldX },
  Refunded: { tone: "neutral", icon: RotateCcw },
  Unknown: { tone: "wait", icon: AlertTriangle },
  Initiated: { tone: "wait", icon: Clock3 },
  FundsHeld: { tone: "wait", icon: Clock3 },
  SentToBiller: { tone: "wait", icon: Clock3 },
};
const TONE_CLASS: Record<Tone, string> = {
  ok: "bg-ok-tint text-ok",
  wait: "bg-wait-tint text-wait",
  bad: "bg-bad-tint text-bad",
  neutral: "bg-neutral-tint text-ink-soft",
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? { tone: "neutral" as Tone, icon: Clock3 };
  const Icon = s.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ${TONE_CLASS[s.tone]}`}>
      <Icon size={12} aria-hidden /> {splitWords(status)}
    </span>
  );
}

export function Pill({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-semibold ${TONE_CLASS[tone]}`}>{children}</span>;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`skeleton ${className}`} aria-hidden />;
}

export function LoadingRows({ rows = 5 }: { rows?: number }) {
  return (
    <div className="space-y-3 p-5" role="status" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-5 w-full" />)}
    </div>
  );
}

export function EmptyState({ title, body }: { title: string; body?: string }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-3 rounded-full bg-mist p-3 text-ink-mute"><Inbox size={22} aria-hidden /></div>
      <p className="font-semibold">{title}</p>
      {body && <p className="mt-1 max-w-sm text-sm text-ink-mute">{body}</p>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center px-6 py-10 text-center">
      <div className="mb-3 rounded-full bg-bad-tint p-3 text-bad"><AlertTriangle size={22} aria-hidden /></div>
      <p className="font-semibold">Couldn't load this data</p>
      <p className="mt-1 max-w-md text-sm text-ink-soft">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="mt-4 rounded-lg bg-ink px-3.5 py-2 text-sm font-semibold text-white hover:bg-ink-soft">
          Try again
        </button>
      )}
    </div>
  );
}

export function Pagination({ total, limit, offset, onChange }: {
  total: number; limit: number; offset: number; onChange: (offset: number) => void;
}) {
  if (total === 0) return null;
  const from = offset + 1;
  const to = Math.min(offset + limit, total);
  return (
    <div className="flex items-center justify-between border-t border-line px-5 py-3 text-sm text-ink-soft">
      <span className="num">{from}–{to} of {total}</span>
      <div className="flex gap-1">
        <button aria-label="Previous page" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}
          className="rounded-lg border border-line p-1.5 enabled:hover:bg-mist disabled:opacity-40"><ChevronLeft size={16} /></button>
        <button aria-label="Next page" disabled={to >= total} onClick={() => onChange(offset + limit)}
          className="rounded-lg border border-line p-1.5 enabled:hover:bg-mist disabled:opacity-40"><ChevronRight size={16} /></button>
      </div>
    </div>
  );
}

export function Drawer({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-40 flex justify-end" role="dialog" aria-modal="true" aria-label={title}>
      <button aria-label="Close" className="absolute inset-0 bg-ink/30" onClick={onClose} />
      <aside className="drawer-in relative flex h-full w-full max-w-md flex-col bg-white shadow-xl">
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close panel" className="rounded-lg p-1.5 hover:bg-mist"><X size={18} /></button>
        </header>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </aside>
    </div>
  );
}

export const th = "px-5 py-2.5 text-left text-xs font-semibold text-ink-mute whitespace-nowrap";
export const td = "px-5 py-3 text-sm whitespace-nowrap";

/* ------------------------------------------------------------------ */
/* Form + dialog building blocks                                       */
/* ------------------------------------------------------------------ */
export const inputCls =
  "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm placeholder:text-ink-mute disabled:bg-mist disabled:text-ink-mute";
export const selectCls = inputCls;

type BtnVariant = "primary" | "secondary" | "danger" | "ghost";
const BTN: Record<BtnVariant, string> = {
  primary: "bg-teal-brand text-white enabled:hover:bg-teal-deep",
  secondary: "border border-line bg-white text-ink enabled:hover:bg-mist",
  danger: "bg-bad text-white enabled:hover:opacity-90",
  ghost: "text-teal-deep enabled:hover:bg-teal-tint",
};

export function Button({
  variant = "primary", busy = false, icon, children, className = "", disabled, ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: BtnVariant; busy?: boolean; icon?: ReactNode }) {
  return (
    <button {...rest} disabled={disabled || busy}
      className={`inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${BTN[variant]} ${className}`}>
      {busy ? <Spinner /> : icon}
      {children}
    </button>
  );
}

export function Spinner() {
  return <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden />;
}

export function Field({ label, error, hint, children, className = "" }: {
  label: string; error?: string | null; hint?: string; children: ReactNode; className?: string;
}) {
  return (
    <label className={`block text-xs font-medium text-ink-soft ${className}`}>
      <span className="mb-1 block">{label}</span>
      {children}
      {hint && !error && <span className="mt-1 block font-normal text-ink-mute">{hint}</span>}
      {error && <span role="alert" className="mt-1 block font-medium text-bad">{error}</span>}
    </label>
  );
}

export function Modal({ title, onClose, children, footer, wide = false }: {
  title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean;
}) {
  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
      <button aria-label="Close dialog" className="absolute inset-0 bg-ink/40" onClick={onClose} />
      <div className={`relative flex max-h-[90vh] w-full flex-col rounded-2xl bg-white shadow-xl ${wide ? "max-w-2xl" : "max-w-md"}`}>
        <header className="flex items-center justify-between border-b border-line px-5 py-4">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 hover:bg-mist"><X size={18} /></button>
        </header>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
        {footer && <footer className="flex justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
      </div>
    </div>
  );
}

/** Confirmation step for anything that changes money, status or availability. */
export function ConfirmDialog({ title, body, confirmLabel, danger = false, onConfirm, onCancel }: {
  title: string; body: ReactNode; confirmLabel: string; danger?: boolean;
  onConfirm: () => Promise<void> | void; onCancel: () => void;
}) {
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true);
    try { await onConfirm(); } finally { setBusy(false); }
  }
  return (
    <Modal title={title} onClose={busy ? () => {} : onCancel}
      footer={<>
        <Button variant="secondary" onClick={onCancel} disabled={busy}>Cancel</Button>
        <Button variant={danger ? "danger" : "primary"} busy={busy} onClick={go}>{confirmLabel}</Button>
      </>}>
      <div className="text-sm text-ink-soft">{body}</div>
    </Modal>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: {
  tabs: { id: T; label: string }[]; value: T; onChange: (id: T) => void;
}) {
  return (
    <div role="tablist" className="flex gap-1 border-b border-line">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={`-mb-px border-b-2 px-3.5 py-2 text-sm font-semibold ${value === t.id ? "border-teal-brand text-teal-deep" : "border-transparent text-ink-soft hover:text-ink"}`}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function SearchBox({ value, onChange, placeholder, className = "" }: {
  value: string; onChange: (v: string) => void; placeholder: string; className?: string;
}) {
  return (
    <label className={`relative block ${className}`}>
      <span className="sr-only">{placeholder}</span>
      <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-mute" aria-hidden />
      <input className={`${inputCls} pl-9`} placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

export function DetailRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-2 text-sm">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="num text-right font-semibold">{value}</dd>
    </div>
  );
}

export function Notice({ tone, title, children }: { tone: "wait" | "bad" | "ok" | "info"; title: string; children?: ReactNode }) {
  const cls = {
    wait: "border-wait/30 bg-wait-tint text-wait",
    bad: "border-bad/30 bg-bad-tint text-bad",
    ok: "border-ok/30 bg-ok-tint text-ok",
    info: "border-line bg-mist text-ink-soft",
  }[tone];
  return (
    <div role={tone === "bad" ? "alert" : "status"} className={`rounded-xl border px-4 py-3 text-sm ${cls}`}>
      <p className="font-semibold">{title}</p>
      {children && <div className="mt-1 text-ink-soft">{children}</div>}
    </div>
  );
}

export const PAGE_SIZE = 15;
