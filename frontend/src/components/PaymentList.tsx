import { useState } from "react";
import { api } from "../lib/api";
import type { PaymentFilters } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney } from "../lib/format";
import { EmptyState, ErrorState, LoadingRows, Pagination, StatusBadge, td, th } from "./ui";
import { PaymentDrawer } from "./PaymentDrawer";

/** Compact, paged list of payments for one customer or one agent; rows open the payment drawer. */
export default function PaymentList({ filters, emptyTitle, showCustomer = false, showCommission = false }: {
  filters: Pick<PaymentFilters, "user_id" | "agent_id">; emptyTitle: string; showCustomer?: boolean; showCommission?: boolean;
}) {
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const limit = 8;
  const { data, loading, error, reload } = useApi(
    () => api.payments({ ...filters, limit, offset }),
    [filters.user_id, filters.agent_id, offset],
  );
  return (
    <div className="rounded-xl border border-line">
      {loading && !data ? <LoadingRows rows={4} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !data?.items.length ? <EmptyState title={emptyTitle} /> : (
          <div className={`overflow-x-auto ${loading ? "opacity-60" : ""}`}>
            <table className="w-full">
              <thead><tr className="border-b border-line bg-mist/60">
                <th className={th}>ID</th>{showCustomer && <th className={th}>Customer</th>}<th className={th}>Service</th>
                <th className={`${th} text-right`}>Amount</th>{showCommission && <th className={`${th} text-right`}>Commission</th>}
                <th className={th}>Status</th><th className={th}>Date</th>
              </tr></thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.payment_id} tabIndex={0} onClick={() => setOpen(p.payment_id)}
                    onKeyDown={(e) => e.key === "Enter" && setOpen(p.payment_id)}
                    className="cursor-pointer border-b border-line last:border-0 hover:bg-mist/60">
                    <td className={`${td} num font-semibold`}>#{p.payment_id}</td>
                    {showCustomer && <td className={td}>{p.customer_name}</td>}
                    <td className={`${td} text-ink-soft`}>{p.service_name}</td>
                    <td className={`${td} num text-right font-semibold`}>{formatMoney(p.amount)}</td>
                    {showCommission && <td className={`${td} num text-right`}>{p.agent_commission ? formatMoney(p.agent_commission) : "–"}</td>}
                    <td className={td}><StatusBadge status={p.status} /></td>
                    <td className={`${td} text-ink-soft`}>{formatDateTime(p.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      {data && <Pagination total={data.total} limit={limit} offset={offset} onChange={setOffset} />}
      {open !== null && <PaymentDrawer id={open} onClose={() => setOpen(null)} />}
    </div>
  );
}
