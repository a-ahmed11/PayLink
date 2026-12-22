import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { api, errorMessage, isAmbiguousFailure } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { useDebounced } from "../hooks/useDebounced";
import { formatDateTime, formatMoney, splitWords } from "../lib/format";
import {
  Button, Card, CardHeader, ConfirmDialog, DetailRow, Field, LoadingRows, Notice, PageHeader, StatusBadge,
  inputCls, selectCls,
} from "../components/ui";
import AccountSelect from "../components/AccountSelect";
import { PaymentDrawer, UnknownNotice } from "../components/PaymentDrawer";
import { useToast } from "../components/Toast";
import type { FeeQuote, PaymentCreated, PaymentDetail, RequiredField, UserWithBalance } from "../lib/types";

const MONEY = /^\d+(\.\d{1,2})?$/;
// randomUUID needs a secure context (https or localhost); fall back for plain-http LAN use.
const newKey = () =>
  `web-${typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`}`;

/** Format-only check driven by the field's data_type from the backend; the backend decides validity. */
function checkField(f: RequiredField, raw: string): string | null {
  const v = raw.trim();
  if (!v) return f.is_required ? `${f.label} is required.` : null;
  if (f.data_type === "number" && !/^\d+(\.\d+)?$/.test(v)) return `${f.label} must be a number.`;
  return null;
}

function FieldInput({ f, value, error, disabled, onChange }: {
  f: RequiredField; value: string; error?: string | null; disabled: boolean; onChange: (v: string) => void;
}) {
  return (
    <Field label={`${f.label}${f.is_required ? "" : " (optional)"}`} error={error} hint={f.help_text ?? undefined}>
      <input className={inputCls} disabled={disabled} value={value} onChange={(e) => onChange(e.target.value)}
        type={f.data_type === "date" ? "date" : "text"} inputMode={f.data_type === "number" ? "decimal" : undefined}
        autoComplete="off" />
    </Field>
  );
}

function CustomerSummary({ customerId }: { customerId: number }) {
  const user = useApi(() => api.user(customerId), [customerId]);
  const limit = useApi(() => api.dailyLimit(customerId), [customerId]);
  if ((user.loading && !user.data) || (limit.loading && !limit.data)) return <LoadingRows rows={3} />;
  return (
    <dl className="divide-y divide-line px-5 pb-3">
      {user.data && <>
        <DetailRow label="Available balance" value={formatMoney(user.data.available_balance)} />
        <DetailRow label="Held balance" value={formatMoney(user.data.held_balance)} />
        <DetailRow label="Verification" value={user.data.verification_level} />
      </>}
      {limit.data?.applies && <>
        <DetailRow label="Daily limit" value={formatMoney(limit.data.daily_limit)} />
        <DetailRow label="Remaining today" value={formatMoney(limit.data.remaining_today)} />
      </>}
      {(user.error || limit.error) && <p className="py-2 text-xs text-bad">{user.error ?? limit.error}</p>}
    </dl>
  );
}

export default function CreatePayment() {
  const toast = useToast();
  const billers = useApi(() => api.billers(), []);
  const integration = useApi(api.integrationStatus, []);

  const [customer, setCustomer] = useState<UserWithBalance | null>(null);
  const [agent, setAgent] = useState<UserWithBalance | null>(null);
  const [billerId, setBillerId] = useState<number | null>(null);
  const [serviceId, setServiceId] = useState<number | null>(null);
  const [amount, setAmount] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [key, setKey] = useState(newKey);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [confirming, setConfirming] = useState(false);
  const [submitError, setSubmitError] = useState<{ text: string; uncertain: boolean } | null>(null);
  const [result, setResult] = useState<{ payment: PaymentCreated; detail: PaymentDetail | null } | null>(null);
  const [drawerId, setDrawerId] = useState<number | null>(null);

  const biller = billers.data?.find((b) => b.biller_id === billerId) ?? null;
  const services = useMemo(() => (biller?.services ?? []).filter((s) => s.is_active), [biller]);
  const service = services.find((s) => s.service_id === serviceId) ?? null;
  const adapterOk = !biller || (integration.data?.registered.includes(biller.name.trim().toLowerCase()) ?? false);

  const locked = result !== null;           // after any result, the form is read-only
  const uncertain = submitError?.uncertain ?? false;

  // Fee estimate from the backend fee engine. The final fee (incl. any promotion) is set on submit.
  const debouncedAmount = useDebounced(amount.trim(), 400);
  const amountFormatOk = MONEY.test(debouncedAmount) && Number(debouncedAmount) > 0;
  const quote = useApi<FeeQuote | null>(
    () => (service && amountFormatOk
      ? api.feeQuote(debouncedAmount, service.service_type)
      : Promise.resolve<FeeQuote | null>(null)),
    [service?.service_id, service?.service_type, debouncedAmount, amountFormatOk],
  );

  // Reset service and field values when the biller / service changes.
  useEffect(() => { setServiceId(null); }, [billerId]);
  useEffect(() => { setValues({}); setErrors({}); }, [serviceId]);

  function validate(): Record<string, string> {
    const e: Record<string, string> = {};
    if (!customer) e.customer = "Choose a customer.";
    else if (customer.status !== "Active") e.customer = "This customer's account is blocked.";
    if (!biller) e.biller = "Choose a biller.";
    else if (!adapterOk) e.biller = "This biller has no adapter configured, so it cannot be paid.";
    if (biller && !service) e.service = "Choose a service.";
    const a = amount.trim();
    if (!a) e.amount = "Enter the payment amount.";
    else if (!MONEY.test(a)) e.amount = "Use a positive number with at most 2 decimals.";
    else if (!(Number(a) > 0)) e.amount = "Amount must be greater than zero.";
    else if (service && Number(a) < Number(service.min_amount)) e.amount = `Minimum for this service is ${formatMoney(service.min_amount)}.`;
    else if (service && Number(a) > Number(service.max_amount)) e.amount = `Maximum for this service is ${formatMoney(service.max_amount)}.`;
    service?.required_fields.forEach((f) => {
      const msg = checkField(f, values[f.name] ?? "");
      if (msg) e[`field:${f.name}`] = msg;
    });
    if (!key.trim()) e.key = "An idempotency key is required.";
    else if (key.length > 100) e.key = "Use at most 100 characters.";
    return e;
  }

  function review(ev: React.FormEvent) {
    ev.preventDefault();
    const e = validate();
    setErrors(e);
    setSubmitError(null);
    if (!Object.keys(e).length) setConfirming(true);
  }

  async function send() {
    if (!customer || !service) return;
    // Optional fields left blank are omitted so adapters never receive empty strings.
    const customer_fields: Record<string, string> = {};
    service.required_fields.forEach((f) => {
      const v = (values[f.name] ?? "").trim();
      if (v) customer_fields[f.name] = v;
    });
    try {
      const payment = await api.createPayment({
        user_id: customer.user_id, agent_id: agent?.user_id ?? null, service_id: service.service_id,
        amount: amount.trim(), customer_fields, idempotency_key: key.trim(),
      });
      setConfirming(false);
      let detail: PaymentDetail | null = null;
      try { detail = await api.payment(payment.payment_id); } catch { /* the response itself is still shown */ }
      setResult({ payment, detail });
      if (payment.status === "Completed") toast.success(`Payment #${payment.payment_id} completed.`);
      else if (payment.status === "Unknown") toast.error(`Payment #${payment.payment_id} is Unknown: the biller has not confirmed it yet.`);
      else if (payment.status === "Rejected") toast.error(`Payment #${payment.payment_id} was rejected.`);
      else toast.success(`Payment #${payment.payment_id} created (${splitWords(payment.status)}).`);
    } catch (err) {
      setConfirming(false);
      setSubmitError({ text: errorMessage(err), uncertain: isAmbiguousFailure(err) });
    }
  }

  function startOver() {
    setCustomer(null); setAgent(null); setBillerId(null); setServiceId(null); setAmount("");
    setValues({}); setErrors({}); setSubmitError(null); setResult(null); setKey(newKey());
  }

  const lastReason = result?.detail?.status_history.at(-1)?.reason;

  return (
    <>
      <div className="mb-3">
        <Link to="/payments" className="inline-flex items-center gap-1 text-sm font-semibold text-teal-deep hover:underline">
          <ArrowLeft size={14} /> All payments
        </Link>
      </div>
      <PageHeader title="New payment" subtitle="Pay a customer's bill from their wallet. PayLink applies fees, limits and fraud checks when you submit." />

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <form onSubmit={review} noValidate className="space-y-4">
          <Card className="space-y-4 p-5">
            <h2 className="text-[15px] font-semibold">Who is paying</h2>
            <Field label="Customer" error={errors.customer}>
              <AccountSelect role="Customer" label="Customer" value={customer?.user_id ?? null} disabled={locked}
                onChange={setCustomer} />
            </Field>
            <Field label="Agent (optional)" hint="Choose an agent if the payment is taken on their behalf. They earn a share of the fee.">
              <AccountSelect role="Agent" label="Agent" noneLabel="No agent" compact value={agent?.user_id ?? null} disabled={locked}
                onChange={setAgent} />
            </Field>
          </Card>

          <Card className="space-y-4 p-5">
            <h2 className="text-[15px] font-semibold">What is being paid</h2>
            {billers.error && <p role="alert" className="text-sm text-bad">{billers.error}</p>}
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Biller" error={errors.biller}>
                <select className={selectCls} disabled={locked || billers.loading} value={billerId ?? ""}
                  onChange={(e) => setBillerId(e.target.value ? Number(e.target.value) : null)}>
                  <option value="">{billers.loading ? "Loading…" : "Select biller"}</option>
                  {(billers.data ?? []).map((b) => <option key={b.biller_id} value={b.biller_id}>{b.name}</option>)}
                </select>
              </Field>
              <Field label="Service" error={errors.service}>
                <select className={selectCls} disabled={locked || !biller} value={serviceId ?? ""}
                  onChange={(e) => setServiceId(e.target.value ? Number(e.target.value) : null)}>
                  <option value="">{biller ? (services.length ? "Select service" : "No active services") : "Choose a biller first"}</option>
                  {services.map((s) => <option key={s.service_id} value={s.service_id}>{s.name}</option>)}
                </select>
              </Field>
            </div>
            {biller && !adapterOk && !integration.loading && (
              <Notice tone="wait" title="This biller cannot be paid yet">
                No adapter named “{biller.name}” is configured, so a payment would stall after funds are held. Ask an administrator to register it in <code>config/billers.json</code>.
              </Notice>
            )}

            {service && (
              <>
                <Field label="Amount (EGP)" error={errors.amount}
                  hint={`Allowed for this service: ${formatMoney(service.min_amount)} – ${formatMoney(service.max_amount)}`}>
                  <input className={`${inputCls} num`} disabled={locked} inputMode="decimal" placeholder="0.00"
                    value={amount} onChange={(e) => setAmount(e.target.value)} />
                </Field>
                {service.required_fields.length > 0 && (
                  <div className="space-y-4 rounded-xl border border-line p-4">
                    <h3 className="text-sm font-semibold">Customer details for {service.name}</h3>
                    <div className="grid gap-4 sm:grid-cols-2">
                      {service.required_fields.map((f) => (
                        <FieldInput key={f.required_field_id} f={f} value={values[f.name] ?? ""} disabled={locked}
                          error={errors[`field:${f.name}`]}
                          onChange={(v) => setValues((cur) => ({ ...cur, [f.name]: v }))} />
                      ))}
                    </div>
                  </div>
                )}
              </>
            )}
          </Card>

          <Card className="p-5">
            <Field label="Idempotency key" error={errors.key}
              hint="Re-submitting with the same key and the same details returns the original payment instead of paying twice.">
              <div className="flex gap-2">
                <input className={`${inputCls} num`} value={key} disabled={locked} maxLength={120} onChange={(e) => setKey(e.target.value)} />
                <Button type="button" variant="secondary" icon={<RefreshCw size={14} />} disabled={locked || uncertain}
                  title={uncertain ? "Keep this key until you have checked whether the payment went through" : "Generate a new key"}
                  onClick={() => setKey(newKey())}>New key</Button>
              </div>
            </Field>
          </Card>

          {submitError && (
            <Notice tone="bad" title={submitError.uncertain ? "PayLink did not confirm the result" : "The payment was not created"}>
              <p>{submitError.text}</p>
              {submitError.uncertain && (
                <p className="mt-2">
                  The request may still have reached PayLink. Check <Link to="/payments" className="font-semibold underline">Payments</Link> for
                  this customer before trying again. If you retry, keep the same idempotency key: it returns the original payment instead of creating a duplicate.
                </p>
              )}
              {submitError.text.toLowerCase().includes("idempotency key was already used") && (
                <p className="mt-2">That key belongs to a payment with different details. Generate a new key if this is a new payment.</p>
              )}
            </Notice>
          )}

          {!locked && (
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={startOver}>Reset form</Button>
              <Button type="submit" disabled={!adapterOk}>Review payment</Button>
            </div>
          )}
        </form>

        <div className="space-y-4">
          {result ? (
            <Card>
              <CardHeader title={`Payment #${result.payment.payment_id}`} hint="Exactly what PayLink returned" action={<StatusBadge status={result.payment.status} />} />
              <div className="space-y-4 px-5 pb-5">
                {result.payment.status === "Unknown" && <UnknownNotice />}
                {result.payment.status === "Completed" && <Notice tone="ok" title="The biller confirmed this payment." />}
                {result.payment.status === "Rejected" && (
                  <Notice tone="bad" title="PayLink rejected this payment before sending it">
                    {lastReason ?? "See the payment's status history for the reason."} No money was taken.
                  </Notice>
                )}
                {(result.payment.status === "Failed" || result.payment.status === "Refunded") && (
                  <Notice tone="bad" title="The biller declined this payment">{lastReason ?? "Held funds are released back to the customer."}</Notice>
                )}
                <dl className="divide-y divide-line rounded-xl border border-line px-4">
                  <DetailRow label="Customer" value={`#${result.payment.user_id}`} />
                  <DetailRow label="Agent" value={result.payment.agent_id ? `#${result.payment.agent_id}` : "None"} />
                  <DetailRow label="Service" value={`#${result.payment.service_id}`} />
                  <DetailRow label="Amount" value={formatMoney(result.payment.amount)} />
                  <DetailRow label="Fee" value={formatMoney(result.payment.fee)} />
                  <DetailRow label="Total" value={formatMoney(result.payment.total_amount)} />
                  {result.detail && <DetailRow label="Agent commission" value={result.detail.agent_commission ? formatMoney(result.detail.agent_commission) : "None credited"} />}
                </dl>
                {result.detail && (
                  <ol className="relative space-y-3 border-l border-line pl-5">
                    {result.detail.status_history.map((h) => (
                      <li key={h.history_id} className="relative">
                        <span className="absolute -left-[26px] top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-teal-brand" />
                        <p className="text-sm font-semibold">{splitWords(h.new_status)}</p>
                        <p className="text-xs text-ink-soft">{h.reason}</p>
                        <p className="text-xs text-ink-mute">{formatDateTime(h.changed_at)}</p>
                      </li>
                    ))}
                  </ol>
                )}
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" onClick={() => setDrawerId(result.payment.payment_id)}>Open payment</Button>
                  <Button onClick={startOver}>Start a new payment</Button>
                </div>
              </div>
            </Card>
          ) : (
            <>
              <Card>
                <CardHeader title="Customer wallet" hint="Funds must be available before PayLink can hold them." />
                {customer ? <CustomerSummary customerId={customer.user_id} /> : <p className="px-5 pb-5 text-sm text-ink-mute">Choose a customer to see their balance and daily limit.</p>}
              </Card>
              <Card>
                <CardHeader title="Fee estimate" hint="Calculated by PayLink's fee engine" />
                <div className="px-5 pb-5">
                  {!service || !amountFormatOk ? <p className="text-sm text-ink-mute">Choose a service and enter an amount.</p> :
                    quote.loading && !quote.data ? <LoadingRows rows={2} /> :
                    quote.error ? <p className="text-sm text-ink-soft">The fee will be calculated when you submit.</p> :
                    quote.data && (
                      <dl className="divide-y divide-line">
                        <DetailRow label="Amount" value={formatMoney(quote.data.amount)} />
                        <DetailRow label="Estimated fee" value={formatMoney(quote.data.fee)} />
                        <DetailRow label="Estimated total" value={formatMoney(quote.data.total)} />
                      </dl>
                    )}
                  <p className="mt-2 text-xs text-ink-mute">An active biller promotion is applied at submission and can lower the fee.</p>
                </div>
              </Card>
            </>
          )}
        </div>
      </div>

      {confirming && customer && service && (
        <ConfirmDialog title="Confirm payment" confirmLabel="Pay now" onCancel={() => setConfirming(false)} onConfirm={send}
          body={
            <div className="space-y-3">
              <p>PayLink will hold funds from <strong>{customer.name}</strong>'s wallet and send the payment to <strong>{biller?.name}</strong>.</p>
              <dl className="divide-y divide-line rounded-xl border border-line px-4">
                <DetailRow label="Service" value={service.name} />
                <DetailRow label="Amount" value={formatMoney(amount)} />
                {quote.data && <DetailRow label="Estimated fee" value={formatMoney(quote.data.fee)} />}
                {quote.data && <DetailRow label="Estimated total" value={formatMoney(quote.data.total)} />}
                <DetailRow label="Agent" value={agent?.name ?? "None"} />
              </dl>
            </div>
          } />
      )}
      {drawerId !== null && <PaymentDrawer id={drawerId} onClose={() => setDrawerId(null)} />}
    </>
  );
}
