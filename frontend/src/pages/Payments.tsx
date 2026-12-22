import { useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search } from "lucide-react";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatMoney, splitWords } from "../lib/format";
import {
  Button, Card, EmptyState, ErrorState, LoadingRows, PageHeader, PAGE_SIZE, Pagination, StatusBadge,
  inputCls, selectCls, td, th,
} from "../components/ui";
import AccountSelect from "../components/AccountSelect";
import { PaymentDrawer } from "../components/PaymentDrawer";

const STATUSES = ["Initiated", "FundsHeld", "SentToBiller", "Completed", "Failed", "Unknown", "Rejected", "Refunded"];

export default function Payments() {
  const [status, setStatus] = useState("");
  const [idText, setIdText] = useState("");
  const [customer, setCustomer] = useState<number | null>(null);
  const [agent, setAgent] = useState<number | null>(null);
  const [service, setService] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);

  const billers = useApi(() => api.billers(true), []);
  const paymentId = /^\d+$/.test(idText.trim()) ? Number(idText.trim()) : undefined;
  const idInvalid = idText.trim() !== "" && paymentId === undefined;

  const { data, loading, error, reload } = useApi(
    () => api.payments({
      status: status || undefined, payment_id: paymentId, user_id: customer ?? undefined, agent_id: agent ?? undefined,
      service_id: service ? Number(service) : undefined,
      date_from: from || undefined, date_to: to || undefined, limit: PAGE_SIZE, offset,
    }),
    [status, paymentId, customer, agent, service, from, to, offset],
  );
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setOffset(0); };
  const filtered = Boolean(status || idText || customer || agent || service || from || to);
  const clear = () => { setStatus(""); setIdText(""); setCustomer(null); setAgent(null); setService(""); setFrom(""); setTo(""); setOffset(0); };

  return (
    <>
      <PageHeader title="Payments" subtitle="Every bill payment with its status, fee and any agent commission."
        action={<Link to="/payments/new"><Button icon={<Plus size={16} />}>New payment</Button></Link>} />
      <Card>
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-4">
          <label className="relative block text-xs font-medium text-ink-soft">
            <span className="mb-1 block">Payment ID</span>
            <Search size={15} className="pointer-events-none absolute left-3 top-[2.05rem] text-ink-mute" aria-hidden />
            <input className={`${inputCls} pl-9`} placeholder="e.g. 42" inputMode="numeric" value={idText}
              onChange={(e) => reset(setIdText)(e.target.value)} aria-invalid={idInvalid} />
            {idInvalid && <span role="alert" className="mt-1 block text-bad">Payment IDs are whole numbers.</span>}
          </label>
          <label className="block text-xs font-medium text-ink-soft"><span className="mb-1 block">Status</span>
            <select className={selectCls} value={status} onChange={(e) => reset(setStatus)(e.target.value)}>
              <option value="">All statuses</option>
              {STATUSES.map((s) => <option key={s} value={s}>{splitWords(s)}</option>)}
            </select>
          </label>
          <div className="text-xs font-medium text-ink-soft"><span className="mb-1 block">Customer</span>
            <AccountSelect compact role="Customer" label="Filter by customer" noneLabel="All customers" value={customer}
              onChange={(u) => reset(setCustomer)(u?.user_id ?? null)} />
          </div>
          <div className="text-xs font-medium text-ink-soft"><span className="mb-1 block">Agent</span>
            <AccountSelect compact role="Agent" label="Filter by agent" noneLabel="All agents" value={agent}
              onChange={(u) => reset(setAgent)(u?.user_id ?? null)} />
          </div>
          <label className="block text-xs font-medium text-ink-soft sm:col-span-2 lg:col-span-1"><span className="mb-1 block">Service</span>
            <select className={selectCls} value={service} onChange={(e) => reset(setService)(e.target.value)} disabled={billers.loading && !billers.data}>
              <option value="">All services</option>
              {(billers.data ?? []).map((b) => (
                <optgroup key={b.biller_id} label={b.name}>
                  {b.services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
                </optgroup>
              ))}
            </select>
          </label>
          <label className="block text-xs font-medium text-ink-soft"><span className="mb-1 block">From</span>
            <input type="date" className={inputCls} value={from} max={to || undefined} onChange={(e) => reset(setFrom)(e.target.value)} />
          </label>
          <label className="block text-xs font-medium text-ink-soft"><span className="mb-1 block">To</span>
            <input type="date" className={inputCls} value={to} min={from || undefined} onChange={(e) => reset(setTo)(e.target.value)} />
          </label>
          {filtered && (
            <div className="flex items-end"><button className="pb-2 text-sm font-semibold text-teal-deep hover:underline" onClick={clear}>Clear filters</button></div>
          )}
        </div>

        {loading && !data ? <LoadingRows rows={8} /> : error ? <ErrorState message={error} onRetry={reload} /> :
          !data?.items.length ? (
            <EmptyState title={filtered ? "No payments match these filters" : "No payments yet"}
              body={filtered ? "Try a different status, customer or date range." : "Create a payment to see it here."} />
          ) : (
            <div className={`overflow-x-auto ${loading ? "opacity-60" : ""}`}>
              <table className="w-full">
                <thead><tr className="border-b border-line bg-mist/60">
                  <th className={th}>ID</th><th className={th}>Customer</th><th className={th}>Service</th><th className={th}>Agent</th>
                  <th className={`${th} text-right`}>Amount</th><th className={`${th} text-right`}>Fee</th>
                  <th className={`${th} text-right`}>Total</th><th className={`${th} text-right`}>Commission</th>
                  <th className={th}>Status</th><th className={th}>Date</th>
                </tr></thead>
                <tbody>
                  {data.items.map((p) => (
                    <tr key={p.payment_id} tabIndex={0} onClick={() => setSelected(p.payment_id)}
                      onKeyDown={(e) => e.key === "Enter" && setSelected(p.payment_id)}
                      className="cursor-pointer border-b border-line last:border-0 hover:bg-mist/60">
                      <td className={`${td} num font-semibold`}>#{p.payment_id}</td>
                      <td className={td}>{p.customer_name}</td>
                      <td className={`${td} text-ink-soft`}>{p.biller_name} · {p.service_name}</td>
                      <td className={`${td} text-ink-soft`}>{p.agent_name ?? "–"}</td>
                      <td className={`${td} num text-right font-semibold`}>{formatMoney(p.amount)}</td>
                      <td className={`${td} num text-right`}>{formatMoney(p.fee)}</td>
                      <td className={`${td} num text-right`}>{formatMoney(p.total_amount)}</td>
                      <td className={`${td} num text-right`}>{p.agent_commission ? formatMoney(p.agent_commission) : "–"}</td>
                      <td className={td}><StatusBadge status={p.status} /></td>
                      <td className={`${td} text-ink-soft`}>{formatDateTime(p.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        {data && <Pagination total={data.total} limit={PAGE_SIZE} offset={offset} onChange={setOffset} />}
      </Card>
      {selected !== null && <PaymentDrawer id={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
