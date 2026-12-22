import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney, splitWords } from "../lib/format";
import { DetailRow, Drawer, ErrorState, LoadingRows, Notice, StatusBadge } from "./ui";

/** Explains what an Unknown payment means. Deliberately offers no "retry" action. */
export function UnknownNotice() {
  return (
    <Notice tone="wait" title="Biller outcome not confirmed yet">
      The customer's funds stay on hold. PayLink asks the biller again automatically (about 1, 5 and 15 minutes
      after the payment became Unknown) and a reconciliation file can settle it. Do not submit this payment again.
    </Notice>
  );
}

export function PaymentDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: p, loading, error, reload } = useApi(() => api.payment(id), [id]);
  return (
    <Drawer title={`Payment #${id}`} onClose={onClose}>
      {loading && !p ? <LoadingRows rows={8} /> : error ? <ErrorState message={error} onRetry={reload} /> : p && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <StatusBadge status={p.status} />
            <span className="text-xs text-ink-mute">{formatDateTime(p.created_at)}</span>
          </div>
          {p.status === "Unknown" && <UnknownNotice />}
          <dl className="divide-y divide-line rounded-xl border border-line px-4">
            <DetailRow label="Customer" value={`${p.customer_name} (#${p.user_id})`} />
            <DetailRow label="Service" value={`${p.biller_name} · ${p.service_name}`} />
            <DetailRow label="Agent" value={p.agent_name ? `${p.agent_name} (#${p.agent_id})` : "No agent"} />
            <DetailRow label="Wallet" value={`#${p.wallet_id}`} />
            <DetailRow label="Idempotency key" value={<span className="break-all">{p.idempotency_key}</span>} />
          </dl>
          <div>
            <h3 className="mb-2 text-sm font-semibold">Amount and fee breakdown</h3>
            <dl className="divide-y divide-line rounded-xl border border-line px-4">
              <DetailRow label="Bill amount" value={formatMoney(p.amount)} />
              <DetailRow label="Service fee" value={formatMoney(p.fee)} />
              <DetailRow label="Total charged" value={formatMoney(p.total_amount)} />
              <DetailRow label="Agent commission" value={p.agent_commission ? formatMoney(p.agent_commission) : "None credited"} />
              <DetailRow label="Platform revenue" value={p.platform_revenue !== null ? formatMoney(p.platform_revenue) : "Earned on completion"} />
            </dl>
          </div>
          <div>
            <h3 className="mb-3 text-sm font-semibold">Status history</h3>
            <ol className="relative space-y-4 border-l border-line pl-5">
              {p.status_history.map((h) => (
                <li key={h.history_id} className="relative">
                  <span className="absolute -left-[26px] top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-teal-brand" />
                  <p className="text-sm font-semibold">
                    {h.old_status ? `${splitWords(h.old_status)} → ` : ""}{splitWords(h.new_status)}
                  </p>
                  <p className="text-xs text-ink-soft">{h.reason}</p>
                  <p className="text-xs text-ink-mute">{formatDateTime(h.changed_at)}</p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </Drawer>
  );
}
