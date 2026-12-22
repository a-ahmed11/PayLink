import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, X } from "lucide-react";

type Kind = "success" | "error";
interface ToastItem { id: number; kind: Kind; text: string }
interface ToastApi { success: (text: string) => void; error: (text: string) => void }

const Ctx = createContext<ToastApi | null>(null);

export function useToast(): ToastApi {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useToast must be used inside <ToastProvider>");
  return ctx;
}

let nextId = 1;

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((xs) => xs.filter((x) => x.id !== id)), []);
  const push = useCallback((kind: Kind, text: string) => {
    const id = nextId++;
    setItems((xs) => [...xs, { id, kind, text }]);
    // Errors stay longer: they usually need to be read and acted on.
    setTimeout(() => dismiss(id), kind === "error" ? 9000 : 4500);
  }, [dismiss]);

  const api = useMemo<ToastApi>(() => ({
    success: (t) => push("success", t),
    error: (t) => push("error", t),
  }), [push]);

  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[70] flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} role={t.kind === "error" ? "alert" : "status"}
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border bg-white px-4 py-3 text-sm shadow-lg ${t.kind === "error" ? "border-bad/30" : "border-ok/30"}`}>
            {t.kind === "error"
              ? <AlertTriangle size={18} className="mt-0.5 shrink-0 text-bad" aria-hidden />
              : <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-ok" aria-hidden />}
            <p className="min-w-0 flex-1 break-words">{t.text}</p>
            <button aria-label="Dismiss" onClick={() => dismiss(t.id)} className="rounded p-0.5 text-ink-mute hover:bg-mist"><X size={14} /></button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  );
}
