import { useState } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, UserPlus, Wallet } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney } from "../lib/format";
import {
  Button, DetailRow, Drawer, EmptyState, ErrorState, LoadingRows, PageHeader, Pill, Tabs,
} from "../components/ui";
import AccountTable from "../components/AccountTable";
import AccountActions from "../components/AccountActions";
import PaymentList from "../components/PaymentList";
import RegisterModal from "../components/RegisterModal";
import type { UserWithBalance } from "../lib/types";

const COMMISSION_PAGE = 10;

/** Commission credits exactly as the ledger recorded them (written by the existing commission code). */
function CommissionHistory({ agentId }: { agentId: number }) {
  const [offset, setOffset] = useState(0);
  // Ask for one extra row so we know whether a next page exists (the endpoint returns no total).
  const { data, loading, error, reload } = useApi(
    () => api.commissions({ agent_id: agentId, limit: COMMISSION_PAGE + 1, offset }),
    [agentId, offset],
  );
  const rows = (data ?? []).slice(0, COMMISSION_PAGE);
  const hasMore = (data?.length ?? 0) > COMMISSION_PAGE;
  return (
    <div className="rounded-xl border border-line">
      {loading && !data ? <LoadingRows rows={4} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !rows.length ? (
          <EmptyState title={offset ? "No more commissions" : "No commissions yet"}
            body={offset ? undefined : "A commission is credited when a payment made through this agent completes."} />
        ) : (
          <ul className={`divide-y divide-line ${loading ? "opacity-60" : ""}`}>
            {rows.map((c) => (
              <li key={c.ledger_entry_id} className="flex items-center justify-between gap-3 px-4 py-3">
                <div className="min-w-0">
                  <p className="text-sm font-semibold">{c.payment_id ? `Payment #${c.payment_id}` : "Commission"}</p>
                  <p className="truncate text-xs text-ink-soft">{c.reason}</p>
                  <p className="text-xs text-ink-mute">Entry #{c.ledger_entry_id} · {formatDateTime(c.created_at)}</p>
                </div>
                <p className="num text-sm font-bold text-teal-deep">+{formatMoney(c.amount)}</p>
              </li>
            ))}
          </ul>
        )}
      {(offset > 0 || hasMore) && (
        <div className="flex items-center justify-between border-t border-line px-4 py-2.5 text-sm text-ink-soft">
          <span className="num">{offset + 1}–{offset + rows.length}</span>
          <div className="flex gap-1">
            <button aria-label="Previous page" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - COMMISSION_PAGE))}
              className="rounded-lg border border-line p-1.5 enabled:hover:bg-mist disabled:opacity-40"><ChevronLeft size={16} /></button>
            <button aria-label="Next page" disabled={!hasMore} onClick={() => setOffset(offset + COMMISSION_PAGE)}
              className="rounded-lg border border-line p-1.5 enabled:hover:bg-mist disabled:opacity-40"><ChevronRight size={16} /></button>
          </div>
        </div>
      )}
    </div>
  );
}

type Tab = "commissions" | "payments";

function AgentDrawer({ summary, onClose, onChanged }: { summary: UserWithBalance; onClose: () => void; onChanged: () => void }) {
  const [tab, setTab] = useState<Tab>("commissions");
  const { data: a, loading, error, reload } = useApi(() => api.user(summary.user_id), [summary.user_id]);
  return (
    <Drawer title={summary.name} onClose={onClose}>
      {loading && !a ? <LoadingRows rows={8} /> : error ? <ErrorState message={error} onRetry={reload} /> : a && (
        <div className="space-y-6">
          <Pill tone={a.status === "Active" ? "ok" : "bad"}>{a.status}</Pill>
          <dl className="divide-y divide-line rounded-xl border border-line px-4">
            <DetailRow label="Agent ID" value={`#${a.user_id}`} />
            <DetailRow label="Email" value={<span className="break-all">{a.email}</span>} />
            <DetailRow label="Phone" value={a.phone} />
            <DetailRow label="Registered" value={formatDateTime(a.registered_at)} />
          </dl>
          <AccountActions user={a} onChanged={() => { reload(); onChanged(); }} />

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Wallet {a.wallet_id ? `#${a.wallet_id}` : ""}</h3>
              <Link to={`/wallets?user=${a.user_id}`} className="inline-flex items-center gap-1 text-sm font-semibold text-teal-deep hover:underline">
                <Wallet size={14} /> Open wallet
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">Available</p><p className="num mt-1 text-lg font-bold">{formatMoney(a.available_balance)}</p></div>
              <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">On hold</p><p className="num mt-1 text-lg font-bold">{formatMoney(a.held_balance)}</p></div>
            </div>
          </div>

          <div className="space-y-3">
            <Tabs value={tab} onChange={setTab} tabs={[
              { id: "commissions", label: "Commission history" },
              { id: "payments", label: "Payments processed" },
            ]} />
            {tab === "commissions"
              ? <CommissionHistory agentId={a.user_id} />
              : <PaymentList filters={{ agent_id: a.user_id }} emptyTitle="This agent has not processed any payments" showCustomer showCommission />}
          </div>
        </div>
      )}
    </Drawer>
  );
}

export default function Agents() {
  const [selected, setSelected] = useState<UserWithBalance | null>(null);
  const [registering, setRegistering] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const bump = () => setReloadKey((k) => k + 1);

  return (
    <>
      <PageHeader title="Agents" subtitle="Agents who take payments on behalf of customers and earn a share of the service fee."
        action={<Button icon={<UserPlus size={16} />} onClick={() => setRegistering(true)}>Register agent</Button>} />
      <AccountTable role="Agent" reloadKey={reloadKey} onSelect={setSelected}
        emptyBody="Register an agent to create their account and commission wallet." />
      {selected && <AgentDrawer summary={selected} onClose={() => setSelected(null)} onChanged={bump} />}
      {registering && (
        <RegisterModal role="Agent" onClose={() => setRegistering(false)}
          onCreated={() => { setRegistering(false); bump(); }} />
      )}
    </>
  );
}
