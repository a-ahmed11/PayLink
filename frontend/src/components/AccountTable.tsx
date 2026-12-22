import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { useDebounced } from "../hooks/useDebounced";
import { formatDate, formatMoney } from "../lib/format";
import { Card, EmptyState, ErrorState, LoadingRows, Pill, SearchBox, selectCls, td, th } from "./ui";
import type { UserWithBalance } from "../lib/types";

export default function AccountTable({ role, reloadKey, onSelect, emptyBody }: {
  /** Omit to list every account (used by the Wallets page). */
  role?: "Customer" | "Agent"; reloadKey: number; onSelect: (u: UserWithBalance) => void; emptyBody: string;
}) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const q = useDebounced(search.trim(), 300);
  const { data, loading, error, reload } = useApi(() => api.users(role, q), [role, q, reloadKey]);
  const rows = (data ?? []).filter((u) => (!status || u.status === status) && (role || !roleFilter || u.role === roleFilter));
  const filtered = Boolean(q || status || roleFilter);
  const noun = role === "Agent" ? "agents" : role === "Customer" ? "customers" : "accounts";

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
        <SearchBox className="w-full sm:w-72" value={search} onChange={setSearch} placeholder={`Search ${noun} by name, email, phone or ID`} />
        {!role && (
          <select aria-label="Filter by role" className={`${selectCls} w-auto`} value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="">All roles</option>
            <option value="Customer">Customers</option>
            <option value="Agent">Agents</option>
          </select>
        )}
        <select aria-label="Filter by account status" className={`${selectCls} w-auto`} value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All statuses</option>
          <option value="Active">Active</option>
          <option value="Blocked">Blocked</option>
        </select>
        {data && <span className="num ml-auto text-sm text-ink-mute">{rows.length} {rows.length === 1 ? noun.slice(0, -1) : noun}</span>}
      </div>
      {loading && !data ? <LoadingRows rows={6} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !rows.length ? (
          <EmptyState title={filtered ? `No ${noun} match your search` : `No ${noun} yet`}
            body={filtered ? "Try a different name, email, phone number or ID." : emptyBody} />
        ) : (
          <div className={`overflow-x-auto ${loading ? "opacity-60" : ""}`}>
            <table className="w-full">
              <thead><tr className="border-b border-line bg-mist/60">
                <th className={th}>ID</th><th className={th}>{role ?? "Account"}</th><th className={th}>Phone</th>
                {!role && <th className={th}>Role</th>}
                {role !== "Agent" && <th className={th}>Verification</th>}
                <th className={th}>Status</th>
                <th className={`${th} text-right`}>Available</th><th className={`${th} text-right`}>On hold</th>
                <th className={th}>Registered</th>
              </tr></thead>
              <tbody>
                {rows.map((u) => (
                  <tr key={u.user_id} tabIndex={0} onClick={() => onSelect(u)} onKeyDown={(e) => e.key === "Enter" && onSelect(u)}
                    className="cursor-pointer border-b border-line last:border-0 hover:bg-mist/60">
                    <td className={`${td} num text-ink-soft`}>#{u.user_id}</td>
                    <td className={td}><p className="font-semibold">{u.name}</p><p className="text-xs text-ink-mute">{u.email}</p></td>
                    <td className={`${td} text-ink-soft`}>{u.phone}</td>
                    {!role && <td className={td}><Pill tone={u.role === "Agent" ? "ok" : "neutral"}>{u.role}</Pill></td>}
                    {role !== "Agent" && (
                      <td className={td}>
                        {u.role === "Agent" ? "–" : <Pill tone={u.verification_level === "Verified" ? "ok" : "neutral"}>{u.verification_level}</Pill>}
                      </td>
                    )}
                    <td className={td}><Pill tone={u.status === "Active" ? "ok" : "bad"}>{u.status}</Pill></td>
                    <td className={`${td} num text-right font-semibold`}>{formatMoney(u.available_balance)}</td>
                    <td className={`${td} num text-right`}>{formatMoney(u.held_balance)}</td>
                    <td className={`${td} text-ink-soft`}>{formatDate(u.registered_at.slice(0, 10))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </Card>
  );
}
