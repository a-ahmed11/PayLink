import { useMemo, useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { inputCls, selectCls } from "./ui";
import type { UserWithBalance } from "../lib/types";

/**
 * Pick a customer or agent. Loads the real account list once and filters it locally
 * as you type (name, email, phone or ID).
 */
export default function AccountSelect({ role, value, onChange, label, noneLabel, disabled, compact = false }: {
  role: "Customer" | "Agent"; value: number | null; onChange: (u: UserWithBalance | null) => void;
  label: string; noneLabel?: string; disabled?: boolean; compact?: boolean;
}) {
  const { data, loading, error } = useApi(() => api.users(role), [role]);
  const [filter, setFilter] = useState("");

  const options = useMemo(() => {
    const q = filter.trim().toLowerCase();
    const list = (data ?? []).filter((u) =>
      !q || u.name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q) ||
      u.phone.includes(q) || String(u.user_id) === q);
    // Always keep the current selection visible, even if the filter would hide it.
    const current = data?.find((u) => u.user_id === value);
    return current && !list.includes(current) ? [current, ...list] : list;
  }, [data, filter, value]);

  return (
    <div className="space-y-1.5">
      {!compact && (
        <input className={inputCls} placeholder={`Filter ${role.toLowerCase()}s…`} aria-label={`Filter ${role.toLowerCase()} list`}
          value={filter} onChange={(e) => setFilter(e.target.value)} disabled={disabled || loading} />
      )}
      <select className={selectCls} aria-label={label} value={value ?? ""} disabled={disabled || loading}
        onChange={(e) => onChange(data?.find((u) => u.user_id === Number(e.target.value)) ?? null)}>
        <option value="">{loading ? "Loading…" : noneLabel ?? `Select ${role.toLowerCase()}`}</option>
        {options.map((u) => (
          <option key={u.user_id} value={u.user_id}>
            {u.name} · #{u.user_id}{u.status !== "Active" ? " (blocked)" : ""}
          </option>
        ))}
      </select>
      {error && <p role="alert" className="text-xs font-medium text-bad">{error}</p>}
      {!loading && !error && !data?.length && <p className="text-xs text-ink-mute">No {role.toLowerCase()}s registered yet.</p>}
    </div>
  );
}
