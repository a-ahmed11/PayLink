import { useRef, useState } from "react";
import { FileUp } from "lucide-react";
import { api, errorMessage } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatDate, formatDateTime, formatMoney, splitWords } from "../lib/format";
import {
  Button, Card, CardHeader, DetailRow, Drawer, EmptyState, ErrorState, Field, LoadingRows, Notice,
  PageHeader, Pill, inputCls, selectCls, td, th,
} from "../components/ui";
import { useToast } from "../components/Toast";
import type { Discrepancy, ReconciliationReportDetail } from "../lib/types";

// Straight from app/reconciliation/service.py (REQUIRED_COLUMNS, COLUMN_ALIASES, status mapping).
const CSV_HELP = {
  required: ["payment_reference", "amount", "status"],
  aliases: "reference, payment_ref and payment_id also work for payment_reference; amount_egp and payment_amount for amount; payment_status for status. biller_reference is optional.",
  statuses: "success, paid, completed, failed, rejected, not_received, no_payment, pending, accepted, unknown",
};

const GROUPS: { type: string; title: string; hint: string }[] = [
  { type: "AMOUNT_MISMATCH", title: "Amount discrepancies", hint: "PayLink and the biller disagree on the amount." },
  { type: "PAYLINK_PAYMENT_MISSING_FROM_SETTLEMENT", title: "Unmatched PayLink payments", hint: "PayLink has the payment, the settlement file does not. Absence alone does not prove non-receipt." },
  { type: "UNMATCHED_SETTLEMENT_ENTRY", title: "Unmatched settlement records", hint: "The biller lists a payment PayLink does not know." },
  { type: "STATUS_MISMATCH", title: "Status mismatches", hint: "The two sides report different final outcomes; support review is needed." },
  { type: "DUPLICATE_SETTLEMENT_ENTRY", title: "Duplicate settlement rows", hint: "The same payment reference appears more than once in the file." },
];

function DiscrepancyList({ items }: { items: Discrepancy[] }) {
  return (
    <ul className="divide-y divide-line rounded-xl border border-line">
      {items.map((d) => (
        <li key={d.discrepancy_id} className="px-4 py-3 text-sm">
          <div className="flex items-center justify-between gap-3">
            <span className="font-semibold">Payment {d.payment_reference ?? "–"}</span>
            {d.reviewed && <Pill tone="ok">Reviewed</Pill>}
          </div>
          <p className="mt-1 text-xs text-ink-soft">
            PayLink: {d.paylink_status ?? "–"}{d.paylink_amount ? ` (${formatMoney(d.paylink_amount)})` : ""} · Biller: {d.biller_status ?? "–"}{d.biller_amount ? ` (${formatMoney(d.biller_amount)})` : ""}
          </p>
          {d.note && <p className="mt-1 text-xs text-ink-mute">{d.note}</p>}
        </li>
      ))}
    </ul>
  );
}

export function ReportView({ r }: { r: ReconciliationReportDetail }) {
  const clean = r.mismatch_count === 0 && r.unmatched_count === 0;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        <Pill tone={clean ? "ok" : "wait"}>{clean ? "Fully reconciled" : "Needs review"}</Pill>
        <span className="text-sm text-ink-soft">{r.biller_name} · settlement {formatDate(r.settlement_date)}</span>
      </div>
      <dl className="divide-y divide-line rounded-xl border border-line px-4">
        <DetailRow label="Settlement rows" value={r.total_entries} />
        <DetailRow label="Matched" value={r.matched_count} />
        <DetailRow label="Mismatched" value={r.mismatch_count} />
        <DetailRow label="Unmatched" value={r.unmatched_count} />
      </dl>
      <p className="text-xs text-ink-mute">
        The backend reports how many records matched but does not return the matched rows themselves, so only the count is shown.
        Reconciliation never changes a payment.
      </p>
      {!r.discrepancies.length ? (
        <EmptyState title="No discrepancies" body="Every settlement row matched a PayLink payment." />
      ) : (
        GROUPS.map((g) => {
          const items = r.discrepancies.filter((d) => d.discrepancy_type === g.type);
          if (!items.length) return null;
          return (
            <div key={g.type}>
              <h3 className="text-sm font-semibold">{g.title} <span className="num text-ink-mute">({items.length})</span></h3>
              <p className="mb-2 text-xs text-ink-mute">{g.hint}</p>
              <DiscrepancyList items={items} />
            </div>
          );
        })
      )}
      {r.discrepancies.some((d) => !GROUPS.some((g) => g.type === d.discrepancy_type)) && (
        <div>
          <h3 className="mb-2 text-sm font-semibold">Other</h3>
          <DiscrepancyList items={r.discrepancies.filter((d) => !GROUPS.some((g) => g.type === d.discrepancy_type))} />
        </div>
      )}
      {r.resolution_candidates.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold">Suggested resolutions for Unknown payments</h3>
          <p className="mb-2 text-xs text-ink-mute">Suggestions only: PayLink has no action to apply them from here.</p>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {r.resolution_candidates.map((c) => (
              <li key={c.resolution_id} className="px-4 py-3 text-sm">
                <div className="flex items-center justify-between gap-3">
                  <span className="font-semibold">Payment {c.payment_reference} → {splitWords(c.target_status)}</span>
                  <Pill tone={c.applied ? "ok" : "neutral"}>{c.applied ? "Applied" : "Not applied"}</Pill>
                </div>
                <p className="mt-1 text-xs text-ink-soft">{c.reason}</p>
                {c.requires_wallet_release && <p className="mt-1 text-xs text-ink-mute">Would also release the held funds.</p>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function ReportDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const { data: r, loading, error, reload } = useApi(() => api.reconciliationReport(id), [id]);
  return (
    <Drawer title={`Report #${id}`} onClose={onClose}>
      {loading && !r ? <LoadingRows rows={6} /> : error ? <ErrorState message={error} onRetry={reload} /> : r && <ReportView r={r} />}
    </Drawer>
  );
}

function UploadForm({ onUploaded }: { onUploaded: (reportId: number) => void }) {
  const toast = useToast();
  const billers = useApi(() => api.billers(), []);
  const fileRef = useRef<HTMLInputElement>(null);
  const [biller, setBiller] = useState("");
  const [date, setDate] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: Record<string, string> = {};
    if (!biller) next.biller = "Choose a biller.";
    if (!date) next.date = "Choose the settlement date.";
    if (!file) next.file = "Choose a CSV file.";
    else if (file.size === 0) next.file = "The file is empty.";
    setErrors(next); setServerError(null);
    if (Object.keys(next).length || !file) return;
    setBusy(true);
    try {
      const text = await file.text();
      const res = await api.uploadSettlement(biller, date, text);
      toast.success(`Reconciliation report #${res.report_id} created.`);
      setFile(null); if (fileRef.current) fileRef.current.value = "";
      onUploaded(res.report_id);
    } catch (err) {
      setServerError(errorMessage(err));
    } finally { setBusy(false); }
  }

  return (
    <Card>
      <CardHeader title="Upload a settlement file" hint="Compare a biller's CSV for one settlement date with PayLink's payments." />
      <form onSubmit={submit} noValidate className="space-y-4 px-5 pb-5">
        <div className="grid gap-4 md:grid-cols-3">
          <Field label="Biller" error={errors.biller}>
            <select className={selectCls} value={biller} onChange={(e) => setBiller(e.target.value)} disabled={billers.loading}>
              <option value="">{billers.loading ? "Loading…" : "Select biller"}</option>
              {(billers.data ?? []).map((b) => <option key={b.biller_id} value={b.name}>{b.name}</option>)}
            </select>
          </Field>
          <Field label="Settlement date" error={errors.date}>
            <input type="date" className={inputCls} value={date} onChange={(e) => setDate(e.target.value)} />
          </Field>
          <Field label="CSV file" error={errors.file}>
            <input ref={fileRef} type="file" accept=".csv,text/csv" className={inputCls}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </Field>
        </div>
        <Notice tone="info" title="Expected CSV format">
          <p>Header row with: <code>{CSV_HELP.required.join(", ")}</code>. {CSV_HELP.aliases}</p>
          <p className="mt-1">Amounts are non-negative with at most 2 decimals. Statuses: {CSV_HELP.statuses}.</p>
        </Notice>
        {serverError && <p role="alert" className="rounded-lg bg-bad-tint px-3 py-2 text-sm text-bad">{serverError}</p>}
        <Button type="submit" busy={busy} icon={<FileUp size={15} />}>Upload and reconcile</Button>
      </form>
    </Card>
  );
}

export default function Reconciliation() {
  const { data, loading, error, reload } = useApi(api.reconciliationReports, []);
  const [selected, setSelected] = useState<number | null>(null);
  const [billerFilter, setBillerFilter] = useState("");
  const names = Array.from(new Set((data ?? []).map((r) => r.biller_name)));
  const rows = (data ?? []).filter((r) => !billerFilter || r.biller_name === billerFilter);

  return (
    <>
      <PageHeader title="Reconciliation" subtitle="Settlement reports comparing biller files with PayLink payments." />
      <div className="space-y-4">
        <UploadForm onUploaded={(id) => { reload(); setSelected(id); }} />
        <Card>
          <CardHeader title="Reports" action={names.length > 1 ? (
            <select aria-label="Filter by biller" className={`${selectCls} w-auto`} value={billerFilter} onChange={(e) => setBillerFilter(e.target.value)}>
              <option value="">All billers</option>
              {names.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          ) : undefined} />
          {loading && !data ? <LoadingRows /> : error ? <ErrorState message={error} onRetry={reload} /> :
            !rows.length ? <EmptyState title="No reconciliation reports yet" body="Upload a biller settlement CSV above to create one." /> : (
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead><tr className="border-y border-line bg-mist/60">
                    <th className={th}>Report</th><th className={th}>Biller</th><th className={th}>Settlement date</th>
                    <th className={`${th} text-right`}>Entries</th><th className={`${th} text-right`}>Matched</th>
                    <th className={`${th} text-right`}>Mismatched</th><th className={`${th} text-right`}>Unmatched</th>
                    <th className={th}>Status</th><th className={th}>Created</th>
                  </tr></thead>
                  <tbody>
                    {rows.map((r) => (
                      <tr key={r.report_id} tabIndex={0} onClick={() => setSelected(r.report_id)}
                        onKeyDown={(e) => e.key === "Enter" && setSelected(r.report_id)}
                        className="cursor-pointer border-b border-line last:border-0 hover:bg-mist/60">
                        <td className={`${td} num font-semibold`}>#{r.report_id}</td>
                        <td className={td}>{r.biller_name}</td>
                        <td className={td}>{formatDate(r.settlement_date)}</td>
                        <td className={`${td} num text-right`}>{r.total_entries}</td>
                        <td className={`${td} num text-right`}>{r.matched_count}</td>
                        <td className={`${td} num text-right ${r.mismatch_count ? "font-semibold text-wait" : ""}`}>{r.mismatch_count}</td>
                        <td className={`${td} num text-right ${r.unmatched_count ? "font-semibold text-bad" : ""}`}>{r.unmatched_count}</td>
                        <td className={td}><Pill tone={r.mismatch_count || r.unmatched_count ? "wait" : "ok"}>{r.mismatch_count || r.unmatched_count ? "Needs review" : "Reconciled"}</Pill></td>
                        <td className={`${td} text-ink-soft`}>{formatDateTime(r.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
        </Card>
      </div>
      {selected !== null && <ReportDrawer id={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
