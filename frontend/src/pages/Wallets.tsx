import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Wallet as WalletIcon } from "lucide-react";
import { api, errorMessage } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney } from "../lib/format";
import {
  Button, ConfirmDialog, DetailRow, Drawer, EmptyState, ErrorState, Field, LoadingRows, PageHeader,
  Pill, Tabs, inputCls, selectCls, td, th,
} from "../components/ui";
import { useToast } from "../components/Toast";
import AccountTable from "../components/AccountTable";
import LedgerView from "../components/LedgerView";
import RegisterModal from "../components/RegisterModal";

const METHOD_LABEL: Record<string, string> = { SimulatedCard: "Simulated card", AgentCash: "Agent cash" };

/** Matches the backend schema: > 0, at most 2 decimals, at most 10 digits in total. */
function validateAmount(text: string): string | null {
  const t = text.trim();
  if (!t) return "Enter an amount.";
  if (!/^\d+(\.\d{1,2})?$/.test(t)) return "Use a positive number with at most 2 decimals.";
  const n = Number(t);
  if (!(n > 0)) return "Amount must be greater than zero.";
  if (t.replace(".", "").replace(/^0+/, "").length > 10) return "Amount is too large.";
  return null;
}

function TopUpForm({ userId, name, blocked, onDone }: { userId: number; name: string; blocked: boolean; onDone: () => void }) {
  const toast = useToast();
  const [amount, setAmount] = useState("");
  const [method, setMethod] = useState("SimulatedCard");
  const [simulateFailure, setSimulateFailure] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  function review(e: React.FormEvent) {
    e.preventDefault();
    const problem = validateAmount(amount);
    setError(problem);
    if (!problem) setConfirming(true);
  }

  async function confirm() {
    try {
      const t = await api.topUp(userId, { amount: amount.trim(), method, simulate_success: !simulateFailure });
      if (t.status === "Completed") toast.success(`Added ${formatMoney(t.amount)} to ${name}'s wallet.`);
      else toast.error(`Top-up of ${formatMoney(t.amount)} was recorded as ${t.status.toLowerCase()}; no funds were added.`);
      setAmount(""); setSimulateFailure(false);
      onDone();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setConfirming(false);
    }
  }

  return (
    <form onSubmit={review} noValidate className="rounded-xl border border-line p-4">
      <h3 className="mb-3 text-sm font-semibold">Top up wallet</h3>
      {blocked && <p className="mb-3 rounded-lg bg-wait-tint px-3 py-2 text-sm text-wait">This account is blocked, so the backend will refuse a top-up.</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Amount (EGP)" error={error}>
          <input className={`${inputCls} num`} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="0.00" />
        </Field>
        <Field label="Method">
          <select className={selectCls} value={method} onChange={(e) => setMethod(e.target.value)}>
            {Object.entries(METHOD_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
      </div>
      <label className="mt-3 flex items-center gap-2 text-sm text-ink-soft">
        <input type="checkbox" checked={simulateFailure} onChange={(e) => setSimulateFailure(e.target.checked)} />
        Simulate a failed top-up (testing only; no money is added)
      </label>
      <Button type="submit" className="mt-3">Review top-up</Button>
      {confirming && (
        <ConfirmDialog title="Confirm top-up" confirmLabel={simulateFailure ? "Record failed top-up" : "Add funds"} danger={simulateFailure}
          onCancel={() => setConfirming(false)} onConfirm={confirm}
          body={simulateFailure
            ? <>Record a <strong>failed</strong> {formatMoney(amount)} top-up for <strong>{name}</strong>. The wallet balance will not change.</>
            : <>Add <strong>{formatMoney(amount)}</strong> to <strong>{name}</strong>'s wallet via {METHOD_LABEL[method]}.</>} />
      )}
    </form>
  );
}

function TopUpHistory({ userId, refreshKey }: { userId: number; refreshKey: number }) {
  const { data, loading, error, reload } = useApi(() => api.topUps(userId), [userId, refreshKey]);
  return (
    <div className="rounded-xl border border-line">
      {loading && !data ? <LoadingRows rows={4} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !data?.length ? <EmptyState title="No top-ups yet" /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr className="border-b border-line bg-mist/60">
                <th className={th}>ID</th><th className={`${th} text-right`}>Amount</th><th className={th}>Method</th>
                <th className={th}>Status</th><th className={th}>Created</th>
              </tr></thead>
              <tbody>
                {data.map((t) => (
                  <tr key={t.topup_id} className="border-b border-line last:border-0">
                    <td className={`${td} num text-ink-soft`}>#{t.topup_id}</td>
                    <td className={`${td} num text-right font-semibold`}>{formatMoney(t.amount)}</td>
                    <td className={td}>{METHOD_LABEL[t.method] ?? t.method}</td>
                    <td className={td}><Pill tone={t.status === "Completed" ? "ok" : "bad"}>{t.status}</Pill></td>
                    <td className={`${td} text-ink-soft`}>{formatDateTime(t.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </div>
  );
}

type DrawerTab = "overview" | "topups" | "ledger";

function WalletDrawer({ userId, onClose, onChanged }: { userId: number; onClose: () => void; onChanged: () => void }) {
  const [tab, setTab] = useState<DrawerTab>("overview");
  const [tick, setTick] = useState(0);
  const { data: u, loading, error, reload } = useApi(() => api.user(userId), [userId, tick]);
  const changed = () => { setTick((t) => t + 1); onChanged(); };
  return (
    <Drawer title={u ? `${u.name}'s wallet` : "Wallet"} onClose={onClose}>
      {loading && !u ? <LoadingRows rows={6} /> : error ? <ErrorState message={error} onRetry={reload} /> : u && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2">
            <Pill tone={u.role === "Agent" ? "ok" : "neutral"}>{u.role}</Pill>
            <Pill tone={u.status === "Active" ? "ok" : "bad"}>{u.status}</Pill>
            <span className="text-xs text-ink-mute">Wallet #{u.wallet_id} · owner #{u.user_id}</span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">Available balance</p><p className="num mt-1 text-xl font-bold">{formatMoney(u.available_balance)}</p></div>
            <div className="rounded-xl bg-mist p-4"><p className="text-xs text-ink-soft">Held balance</p><p className="num mt-1 text-xl font-bold">{formatMoney(u.held_balance)}</p></div>
          </div>
          <Tabs value={tab} onChange={setTab} tabs={[
            { id: "overview", label: "Top up" }, { id: "topups", label: "Top-up history" }, { id: "ledger", label: "Ledger" },
          ]} />
          {tab === "overview" && (
            <>
              <TopUpForm userId={u.user_id} name={u.name} blocked={u.status !== "Active"} onDone={changed} />
              <dl className="divide-y divide-line rounded-xl border border-line px-4 text-sm">
                <DetailRow label="Available" value="Can be spent or held for a payment" />
                <DetailRow label="Held" value="Reserved for payments still in progress" />
              </dl>
            </>
          )}
          {tab === "topups" && <TopUpHistory userId={u.user_id} refreshKey={tick} />}
          {tab === "ledger" && <LedgerView userId={u.user_id} pageSize={10} refreshKey={tick} />}
        </div>
      )}
    </Drawer>
  );
}

type PageTab = "wallets" | "ledger";

export default function Wallets() {
  const [params, setParams] = useSearchParams();
  const initial = Number(params.get("user"));
  const [selectedId, setSelectedId] = useState<number | null>(Number.isInteger(initial) && initial > 0 ? initial : null);
  const [tab, setTab] = useState<PageTab>("wallets");
  const [registering, setRegistering] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);
  const bump = () => setReloadKey((k) => k + 1);

  function close() {
    setSelectedId(null);
    if (params.has("user")) { params.delete("user"); setParams(params, { replace: true }); }
  }

  return (
    <>
      <PageHeader title="Wallets" subtitle="Every wallet, its available and held balance, top-ups and the full ledger. Balances are derived from the ledger."
        action={<Button icon={<WalletIcon size={16} />} onClick={() => setRegistering(true)}>New account and wallet</Button>} />
      <div className="mb-4">
        <Tabs value={tab} onChange={setTab} tabs={[{ id: "wallets", label: "Wallets" }, { id: "ledger", label: "Ledger" }]} />
      </div>
      {tab === "wallets"
        ? <AccountTable reloadKey={reloadKey} onSelect={(u) => setSelectedId(u.user_id)}
            emptyBody="Wallets are created together with an account. Use “New account and wallet” to add one." />
        : <LedgerView pageSize={25} refreshKey={reloadKey} />}
      {selectedId !== null && <WalletDrawer userId={selectedId} onClose={close} onChanged={bump} />}
      {registering && (
        <RegisterModal role="Customer" chooseRole onClose={() => setRegistering(false)}
          onCreated={() => { setRegistering(false); bump(); }} />
      )}
    </>
  );
}
