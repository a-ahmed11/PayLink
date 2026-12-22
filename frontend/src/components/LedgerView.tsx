import { useState } from "react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney } from "../lib/format";
import { EmptyState, ErrorState, LoadingRows, Pagination, Pill, selectCls, inputCls, td, th } from "./ui";

// The entry types the backend's wallet and commission code actually write.
const ENTRY_TYPES = ["TopUp", "Hold", "Capture", "Release", "Commission"];

/** Paged, filterable ledger. With `userId` it shows one wallet, otherwise every wallet. */
export default function LedgerView({ userId, pageSize = 20, refreshKey = 0 }: { userId?: number; pageSize?: number; refreshKey?: number }) {
  const [entryType, setEntryType] = useState("");
  const [bucket, setBucket] = useState("");
  const [direction, setDirection] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [offset, setOffset] = useState(0);

  const { data, loading, error, reload } = useApi(
    () => api.ledger({
      user_id: userId, entry_type: entryType || undefined, bucket: bucket || undefined,
      direction: direction || undefined, date_from: from || undefined, date_to: to || undefined,
      limit: pageSize, offset,
    }),
    [userId, entryType, bucket, direction, from, to, offset, refreshKey],
  );
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setOffset(0); };
  const filtered = Boolean(entryType || bucket || direction || from || to);
  const showOwner = userId === undefined;

  return (
    <div className="rounded-xl border border-line bg-white">
      <div className="flex flex-wrap items-end gap-3 border-b border-line p-4">
        <label className="text-xs font-medium text-ink-soft">Type
          <select className={`${selectCls} mt-1 block w-auto`} value={entryType} onChange={(e) => reset(setEntryType)(e.target.value)}>
            <option value="">All types</option>
            {ENTRY_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="text-xs font-medium text-ink-soft">Bucket
          <select className={`${selectCls} mt-1 block w-auto`} value={bucket} onChange={(e) => reset(setBucket)(e.target.value)}>
            <option value="">Both</option><option value="available">Available</option><option value="held">Held</option>
          </select>
        </label>
        <label className="text-xs font-medium text-ink-soft">Direction
          <select className={`${selectCls} mt-1 block w-auto`} value={direction} onChange={(e) => reset(setDirection)(e.target.value)}>
            <option value="">Both</option><option value="credit">Credit</option><option value="debit">Debit</option>
          </select>
        </label>
        <label className="text-xs font-medium text-ink-soft">From
          <input type="date" className={`${inputCls} mt-1 block w-auto`} value={from} max={to || undefined} onChange={(e) => reset(setFrom)(e.target.value)} />
        </label>
        <label className="text-xs font-medium text-ink-soft">To
          <input type="date" className={`${inputCls} mt-1 block w-auto`} value={to} min={from || undefined} onChange={(e) => reset(setTo)(e.target.value)} />
        </label>
        {filtered && (
          <button className="pb-2 text-sm font-semibold text-teal-deep hover:underline"
            onClick={() => { setEntryType(""); setBucket(""); setDirection(""); setFrom(""); setTo(""); setOffset(0); }}>Clear filters</button>
        )}
      </div>

      {loading && !data ? <LoadingRows rows={6} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !data?.items.length ? (
          <EmptyState title={filtered ? "No ledger entries match these filters" : "No ledger entries yet"}
            body={filtered ? "Try a different type or date range." : "Entries appear when a wallet is topped up or a payment moves money."} />
        ) : (
          <div className={`overflow-x-auto ${loading ? "opacity-60" : ""}`}>
            <table className="w-full">
              <thead><tr className="border-b border-line bg-mist/60">
                <th className={th}>Entry</th>{showOwner && <th className={th}>Wallet owner</th>}<th className={th}>Type</th>
                <th className={th}>Bucket</th><th className={th}>Direction</th><th className={`${th} text-right`}>Amount</th>
                <th className={th}>Reason</th><th className={th}>Reference</th><th className={th}>Created</th>
              </tr></thead>
              <tbody>
                {data.items.map((e) => (
                  <tr key={e.ledger_entry_id} className="border-b border-line last:border-0">
                    <td className={`${td} num text-ink-soft`}>#{e.ledger_entry_id}</td>
                    {showOwner && <td className={td}><span className="font-semibold">{e.owner_name}</span> <span className="text-xs text-ink-mute">· {e.owner_role}</span></td>}
                    <td className={`${td} font-semibold`}>{e.entry_type}</td>
                    <td className={`${td} text-ink-soft`}>{e.bucket}</td>
                    <td className={td}><Pill tone={e.direction === "credit" ? "ok" : "neutral"}>{e.direction}</Pill></td>
                    <td className={`${td} num text-right font-semibold ${e.direction === "credit" ? "text-ok" : ""}`}>
                      {e.direction === "credit" ? "+" : "−"}{formatMoney(e.amount)}
                    </td>
                    <td className={`${td} max-w-[18rem] truncate text-ink-soft`} title={e.reason}>{e.reason}</td>
                    <td className={`${td} text-ink-soft`}>{e.reference ?? "–"}</td>
                    <td className={`${td} text-ink-soft`}>{formatDateTime(e.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      {data && <Pagination total={data.total} limit={pageSize} offset={offset} onChange={setOffset} />}
    </div>
  );
}
