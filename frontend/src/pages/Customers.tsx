import { useState } from "react";
import { Link } from "react-router-dom";
import { UserPlus, Wallet } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney } from "../lib/format";
import {
  Button, DetailRow, Drawer, ErrorState, LoadingRows, PageHeader, Pill,
} from "../components/ui";
import AccountTable from "../components/AccountTable";
import AccountActions from "../components/AccountActions";
import PaymentList from "../components/PaymentList";
import RegisterModal from "../components/RegisterModal";
import type { UserWithBalance } from "../lib/types";

function DailyLimitCard({ userId, refreshKey }: { userId: number; refreshKey: number }) {
  const { data, loading, error, reload } = useApi(() => api.dailyLimit(userId), [userId, refreshKey]);
  if (loading && !data) return <LoadingRows rows={3} />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return null;
  const limit = Number(data.daily_limit ?? 0);
  const pct = limit > 0 ? Math.min(100, (Number(data.used_today) / limit) * 100) : 0;
  return (
    <div className="rounded-xl border border-line p-4">
      <div className="flex items-baseline justify-between">
        <p className="text-sm font-semibold">Daily limit ({data.verification_level})</p>
        <p className="num text-sm font-bold">{formatMoney(data.daily_limit)}</p>
      </div>
      <div className="mt-3 h-2 rounded-full bg-neutral-tint" role="img"
        aria-label={`${formatMoney(data.used_today)} used of ${formatMoney(data.daily_limit)} today`}>
        <div className="h-2 rounded-full bg-teal-brand" style={{ width: `${pct}%` }} />
      </div>
      <dl className="mt-2 divide-y divide-line">
        <DetailRow label="Used today (completed payments)" value={formatMoney(data.used_today)} />
        <DetailRow label="Remaining today" value={formatMoney(data.remaining_today)} />
        <DetailRow label="Per-payment range" value={`${formatMoney(data.min_payment)} – ${formatMoney(data.max_payment)}`} />
      </dl>
      <p className="mt-1 text-xs text-ink-mute">The day runs on Cairo time. A service can set its own per-payment range.</p>
    </div>
  );
}

function CustomerDrawer({ summary, onClose, onChanged }: { summary: UserWithBalance; onClose: () => void; onChanged: () => void }) {
  const [tick, setTick] = useState(0);
  const { data: u, loading, error, reload } = useApi(() => api.user(summary.user_id), [summary.user_id, tick]);
  const refresh = () => { setTick((t) => t + 1); onChanged(); reload(); };
  return (
    <Drawer title={summary.name} onClose={onClose}>
      {loading && !u ? <LoadingRows rows={8} /> : error ? <ErrorState message={error} onRetry={reload} /> : u && (
        <div className="space-y-6">
          <div className="flex flex-wrap gap-2">
            <Pill tone={u.status === "Active" ? "ok" : "bad"}>{u.status}</Pill>
            <Pill tone={u.verification_level === "Verified" ? "ok" : "neutral"}>{u.verification_level}</Pill>
          </div>
          <dl className="divide-y divide-line rounded-xl border border-line px-4">
            <DetailRow label="Customer ID" value={`#${u.user_id}`} />
            <DetailRow label="Email" value={<span className="break-all">{u.email}</span>} />
            <DetailRow label="Phone" value={u.phone} />
            <DetailRow label="Registered" value={formatDateTime(u.registered_at)} />
          </dl>
          <AccountActions user={u} onChanged={refresh} />

          <div>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-sm font-semibold">Wallet {u.wallet_id ? `#${u.wallet_id}` : ""}</h3>
              <Link to={`/wallets?user=${u.user_id}`} className="inline-flex items-center gap-1 text-sm font-semibold text-teal-deep hover:underline">
                <Wallet size={14} /> Open wallet
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">Available</p><p className="num mt-1 text-lg font-bold">{formatMoney(u.available_balance)}</p></div>
              <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">On hold</p><p className="num mt-1 text-lg font-bold">{formatMoney(u.held_balance)}</p></div>
            </div>
          </div>

          <DailyLimitCard userId={u.user_id} refreshKey={tick} />

          <div>
            <h3 className="mb-2 text-sm font-semibold">Payment history</h3>
            <PaymentList filters={{ user_id: u.user_id }} emptyTitle="No payments yet" showCommission />
          </div>
        </div>
      )}
    </Drawer>
  );
}

export default function Customers() {
  const [selected, setSelected] = useState<UserWithBalance | null>(null);
  const [registering, setRegistering] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const bump = () => setReloadKey((k) => k + 1);

  return (
    <>
      <PageHeader title="Customers" subtitle="Register customers and review their verification, wallet, limits and payments."
        action={<Button icon={<UserPlus size={16} />} onClick={() => setRegistering(true)}>Register customer</Button>} />
      <AccountTable role="Customer" reloadKey={reloadKey} onSelect={setSelected}
        emptyBody="Register a customer to create their account and wallet." />
      {selected && <CustomerDrawer summary={selected} onClose={() => setSelected(null)} onChanged={bump} />}
      {registering && (
        <RegisterModal role="Customer" onClose={() => setRegistering(false)}
          onCreated={() => { setRegistering(false); bump(); }} />
      )}
    </>
  );
}
