import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDateTime, formatDay, formatMoney } from "../lib/format";
import type { DashboardSummary } from "../lib/types";
import {
  Card, CardHeader, EmptyState, ErrorState, LoadingRows, PageHeader, Skeleton, StatusBadge, td, th,
} from "../components/ui";

const COLORS = {
  completed: "#15803d",
  pending: "#d97706",
  failed: "#c2262e",
  rejected: "#8392a7",
  refunded: "#2f6fdb",
  commission: "#0b1f3a",
  platform: "#0e9f94",
};

function Stat({ label, value, sub, dot }: { label: string; value: string; sub?: string; dot?: string }) {
  return (
    <Card className="p-5">
      <div className="flex items-center gap-2 text-[13px] font-medium text-ink-soft">
        {dot && <span className="h-2 w-2 rounded-full" style={{ background: dot }} />}
        {label}
      </div>
      <div className="num mt-2 text-2xl sm:text-[28px] font-bold leading-none tracking-tight">{value}</div>
      {sub && <div className="mt-1.5 text-xs text-ink-mute">{sub}</div>}
    </Card>
  );
}

function FeeSplit({ s }: { s: DashboardSummary }) {
  const fees = Number(s.total_fees);
  const comm = Number(s.total_agent_commissions);
  const agentPct = fees > 0 ? (comm / fees) * 100 : 0;
  return (
    <Card className="p-6">
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr] lg:items-end">
        <div>
          <p className="text-sm font-medium text-ink-soft">Payment volume</p>
          <p className="num mt-1 text-4xl font-extrabold tracking-tight">{formatMoney(s.total_volume)}</p>
          <p className="mt-1 text-sm text-ink-mute">
            Across {s.completed_payments} completed payment{s.completed_payments === 1 ? "" : "s"}
          </p>
        </div>
        <div>
          <div className="mb-2 flex items-baseline justify-between">
            <p className="text-sm font-semibold">Where each fee goes</p>
            <p className="num text-sm text-ink-soft">{formatMoney(s.total_fees)} collected</p>
          </div>
          {fees > 0 ? (
            <div className="flex h-3.5 w-full gap-0.5" role="img"
              aria-label={`Of ${formatMoney(s.total_fees)} in fees, ${formatMoney(s.total_agent_commissions)} went to agents and ${formatMoney(s.platform_fee_revenue)} stayed with PayLink`}>
              <div className="rounded-l-full" style={{ width: `${agentPct}%`, background: COLORS.commission, minWidth: comm > 0 ? 6 : 0 }} />
              <div className="flex-1 rounded-r-full" style={{ background: COLORS.platform }} />
            </div>
          ) : (
            <div className="h-3.5 rounded-full bg-neutral-tint" />
          )}
          <div className="mt-3 grid grid-cols-3 gap-4">
            <div>
              <p className="flex items-center gap-2 text-[13px] text-ink-soft"><span className="h-2 w-2 rounded-full bg-neutral-tint" />Fees collected</p>
              <p className="num mt-0.5 text-lg font-bold">{formatMoney(s.total_fees)}</p>
            </div>
            <div>
              <p className="flex items-center gap-2 text-[13px] text-ink-soft"><span className="h-2 w-2 rounded-full" style={{ background: COLORS.commission }} />Agent commissions</p>
              <p className="num mt-0.5 text-lg font-bold">{formatMoney(s.total_agent_commissions)}</p>
            </div>
            <div>
              <p className="flex items-center gap-2 text-[13px] text-ink-soft"><span className="h-2 w-2 rounded-full" style={{ background: COLORS.platform }} />Platform revenue</p>
              <p className="num mt-0.5 text-lg font-bold">{formatMoney(s.platform_fee_revenue)}</p>
            </div>
          </div>
        </div>
      </div>
    </Card>
  );
}

function ChartTooltip({ active, payload, label }: { active?: boolean; payload?: { name: string; value: number; color: string }[]; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line bg-white px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-semibold">{label}</p>
      {payload.map((p) => (
        <p key={p.name} className="flex items-center gap-2 text-ink-soft">
          <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
          {p.name} <span className="num ml-auto pl-3 font-semibold text-ink">{p.value}</span>
        </p>
      ))}
    </div>
  );
}

function OverTime() {
  const [days, setDays] = useState(14);
  const { data, loading, error, reload } = useApi(() => api.paymentsOverTime(days), [days]);
  const rows = (data ?? []).map((d) => ({
    day: formatDay(d.date), Completed: d.completed, Pending: d.pending, Failed: d.failed, total: d.total,
  }));
  const empty = data && data.every((d) => d.total === 0);
  return (
    <Card>
      <CardHeader title="Payments over time" hint="Payments created per day, by outcome"
        action={
          <div className="flex rounded-lg border border-line p-0.5" role="group" aria-label="Time range">
            {[7, 14, 30, 90].map((n) => (
              <button key={n} onClick={() => setDays(n)} aria-pressed={days === n}
                className={`rounded-md px-2.5 py-1 text-xs font-semibold ${days === n ? "bg-ink text-white" : "text-ink-soft hover:bg-mist"}`}>{n}d</button>
            ))}
          </div>
        } />
      <div className="px-3 pb-4">
        {loading && !data ? <LoadingRows rows={4} /> : error ? <ErrorState message={error} onRetry={reload} /> :
          empty ? <EmptyState title="No payments in this range" body="Payments created in the selected period will appear here." /> : (
            <div className="h-64" aria-label="Stacked bar chart of daily payments by status">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="#e8edf3" />
                  <XAxis dataKey="day" tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "#6b7c93" }} interval="preserveStartEnd" minTickGap={16} />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "#6b7c93" }} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: "#f5f7fa" }} />
                  <Bar dataKey="Completed" stackId="a" fill={COLORS.completed} stroke="#fff" strokeWidth={2} maxBarSize={28} />
                  <Bar dataKey="Pending" stackId="a" fill={COLORS.pending} stroke="#fff" strokeWidth={2} maxBarSize={28} />
                  <Bar dataKey="Failed" stackId="a" fill={COLORS.failed} stroke="#fff" strokeWidth={2} radius={[4, 4, 0, 0]} maxBarSize={28} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
      </div>
      <div className="flex gap-4 border-t border-line px-5 py-2.5 text-xs text-ink-soft">
        {[["Completed", COLORS.completed], ["Pending", COLORS.pending], ["Failed", COLORS.failed]].map(([l, c]) => (
          <span key={l} className="flex items-center gap-1.5"><span className="h-2 w-2 rounded-full" style={{ background: c }} />{l}</span>
        ))}
      </div>
    </Card>
  );
}

function StatusMix({ s }: { s: DashboardSummary }) {
  const slices = [
    { name: "Completed", value: s.completed_payments, color: COLORS.completed },
    { name: "Pending or unknown", value: s.unknown_pending_payments, color: COLORS.pending },
    { name: "Failed", value: s.failed_payments, color: COLORS.failed },
    { name: "Rejected", value: s.rejected_payments, color: COLORS.rejected },
    { name: "Refunded", value: s.refunded_payments, color: COLORS.refunded },
  ];
  const visible = slices.filter((x) => x.value > 0);
  return (
    <Card>
      <CardHeader title="Status distribution" hint={`${s.total_payments} payments in total`} />
      {s.total_payments === 0 ? <EmptyState title="No payments yet" /> : (
        <div className="px-5 pb-5">
          <div className="mx-auto h-44 w-44" role="img" aria-label="Donut chart of payments by status">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={visible} dataKey="value" nameKey="name" innerRadius={52} outerRadius={80} stroke="#fff" strokeWidth={2} paddingAngle={0}>
                  {visible.map((x) => <Cell key={x.name} fill={x.color} />)}
                </Pie>
                <Tooltip formatter={(v, n) => [String(v), String(n)]} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="mt-4 space-y-2">
            {slices.map((x) => (
              <li key={x.name} className="flex items-center gap-2 text-sm">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: x.color }} />
                <span className="text-ink-soft">{x.name}</span>
                <span className="num ml-auto font-semibold">{x.value}</span>
                <span className="num w-12 text-right text-xs text-ink-mute">{Math.round((x.value / s.total_payments) * 100)}%</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

function RecentTransactions() {
  const { data, loading, error, reload } = useApi(() => api.payments({ limit: 8 }), []);
  return (
    <Card className="min-w-0">
      <CardHeader title="Recent transactions" action={<Link to="/payments" className="text-sm font-semibold text-teal-deep hover:underline">View all</Link>} />
      {loading && !data ? <LoadingRows /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !data?.items.length ? <EmptyState title="No transactions yet" body="Payments appear here as soon as customers pay a bill." /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr className="border-y border-line bg-mist/60">
                <th className={th}>ID</th><th className={th}>Customer</th><th className={th}>Service</th>
                <th className={`${th} text-right`}>Amount</th><th className={th}>Status</th><th className={th}>Date</th>
              </tr></thead>
              <tbody>
                {data.items.map((p) => (
                  <tr key={p.payment_id} className="border-b border-line last:border-0 hover:bg-mist/50">
                    <td className={`${td} num font-semibold`}>#{p.payment_id}</td>
                    <td className={td}>{p.customer_name}</td>
                    <td className={`${td} text-ink-soft`}>{p.service_name}</td>
                    <td className={`${td} num text-right font-semibold`}>{formatMoney(p.amount)}</td>
                    <td className={td}><StatusBadge status={p.status} /></td>
                    <td className={`${td} text-ink-soft`}>{formatDateTime(p.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
    </Card>
  );
}

function RecentCommissions() {
  const { data, loading, error, reload } = useApi(() => api.recentCommissions(6), []);
  return (
    <Card>
      <CardHeader title="Recent agent commissions" hint="Credited when an agent's payment completes" />
      {loading && !data ? <LoadingRows rows={4} /> : error ? <ErrorState message={error} onRetry={reload} /> :
        !data?.length ? <EmptyState title="No commissions yet" body="Complete a payment made through an agent to see commissions here." /> : (
          <ul className="divide-y divide-line">
            {data.map((c) => (
              <li key={c.ledger_entry_id} className="flex items-center justify-between gap-3 px-5 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold">{c.agent_name}</p>
                  <p className="text-xs text-ink-mute">
                    {c.payment_id ? `Payment #${c.payment_id}` : "Commission"} · {formatDateTime(c.created_at)}
                  </p>
                </div>
                <p className="num text-sm font-bold text-teal-deep">+{formatMoney(c.amount)}</p>
              </li>
            ))}
          </ul>
        )}
    </Card>
  );
}

export default function Dashboard() {
  const { data: s, loading, error, reload } = useApi(api.summary, []);

  return (
    <>
      <PageHeader title="Overview" subtitle="Live figures from the PayLink ledger. Volume and fees count completed payments only." />
      {error ? (
        <Card><ErrorState message={error} onRetry={reload} /></Card>
      ) : loading || !s ? (
        <div className="space-y-4">
          <Skeleton className="h-40 w-full" />
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
        </div>
      ) : (
        <div className="space-y-4">
          <FeeSplit s={s} />
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-6">
            <Stat label="Total payments" value={String(s.total_payments)} />
            <Stat label="Completed" value={String(s.completed_payments)} dot={COLORS.completed} />
            <Stat label="Failed" value={String(s.failed_payments)} dot={COLORS.failed} sub="Biller declines move on to Refunded" />
            <Stat label="Refunded" value={String(s.refunded_payments)} dot={COLORS.refunded} sub="Held funds returned" />
            <Stat label="Pending or unknown" value={String(s.unknown_pending_payments)} dot={COLORS.pending} sub="In flight or awaiting a biller" />
            <Stat label="Rejected" value={String(s.rejected_payments)} dot={COLORS.rejected} sub="Stopped before the biller" />
          </div>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <OverTime />
            <StatusMix s={s} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
            <RecentTransactions />
            <RecentCommissions />
          </div>
        </div>
      )}
    </>
  );
}
