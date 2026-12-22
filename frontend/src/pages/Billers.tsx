import { useState } from "react";
import { Building2, Pencil, Plus, Power, Trash2 } from "lucide-react";
import { api, errorMessage } from "../lib/api";
import { useApi } from "../hooks/useApi";
import { formatMoney } from "../lib/format";
import {
  Button, Card, ConfirmDialog, Drawer, EmptyState, ErrorState, Field, LoadingRows, Modal, Notice, PageHeader,
  Pill, SearchBox, inputCls, selectCls, td, th,
} from "../components/ui";
import { useToast } from "../components/Toast";
import type { Biller, BillerService, RequiredFieldInput } from "../lib/types";

// The fee engine (and so payment creation) understands exactly these service types.
const SERVICE_TYPES = ["electricity", "water", "mobile", "internet"];
const DATA_TYPES = ["string", "number", "date"];
const MONEY = /^\d+(\.\d{1,2})?$/;

const hasAdapter = (name: string, registered: string[] | undefined) =>
  registered?.includes(name.trim().toLowerCase()) ?? false;

/* ------------------------------------------------------------------ */
/* Biller form                                                          */
/* ------------------------------------------------------------------ */
function BillerForm({ biller, onClose, onSaved }: { biller?: Biller; onClose: () => void; onSaved: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(biller?.name ?? "");
  const [integration, setIntegration] = useState(biller?.integration_type ?? "REST_JSON");
  const [errors, setErrors] = useState<{ name?: string; integration?: string }>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: typeof errors = {};
    if (!name.trim()) next.name = "Enter the biller name.";
    if (!integration.trim()) next.integration = "Enter the integration type.";
    setErrors(next); setServerError(null);
    if (Object.keys(next).length) return;
    setBusy(true);
    try {
      if (biller) {
        const body: { name?: string; integration_type?: string } = {};
        if (name.trim() !== biller.name) body.name = name.trim();
        if (integration.trim() !== biller.integration_type) body.integration_type = integration.trim();
        if (Object.keys(body).length) await api.updateBiller(biller.biller_id, body);
        toast.success(`Biller “${name.trim()}” updated.`);
      } else {
        await api.createBiller({ name: name.trim(), integration_type: integration.trim() });
        toast.success(`Biller “${name.trim()}” added.`);
      }
      onSaved();
    } catch (err) {
      setServerError(errorMessage(err));
    } finally { setBusy(false); }
  }

  return (
    <Modal title={biller ? `Edit ${biller.name}` : "Add biller"} onClose={onClose}
      footer={<>
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" form="biller-form" busy={busy}>{biller ? "Save changes" : "Add biller"}</Button>
      </>}>
      <form id="biller-form" onSubmit={submit} noValidate className="space-y-4">
        <Field label="Biller name" error={errors.name}>
          <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} maxLength={120} autoFocus />
        </Field>
        <Field label="Integration type" error={errors.integration} hint="How PayLink talks to the biller, e.g. REST_JSON.">
          <input className={inputCls} value={integration} onChange={(e) => setIntegration(e.target.value)} maxLength={30} />
        </Field>
        <Notice tone="info" title="Payments need a configured adapter">
          A biller can only be paid when an adapter with the same name is registered in <code>config/billers.json</code>.
          {biller && " Renaming this biller can break that match."}
        </Notice>
        {serverError && <p role="alert" className="rounded-lg bg-bad-tint px-3 py-2 text-sm text-bad">{serverError}</p>}
      </form>
    </Modal>
  );
}

/* ------------------------------------------------------------------ */
/* Service form (with required customer fields)                         */
/* ------------------------------------------------------------------ */
interface FieldRow extends RequiredFieldInput { key: number }
let rowKey = 1;
const blankField = (): FieldRow => ({ key: rowKey++, name: "", label: "", data_type: "string", is_required: true, help_text: null });

function ServiceForm({ biller, service, onClose, onSaved }: {
  biller: Biller; service?: BillerService; onClose: () => void; onSaved: () => void;
}) {
  const toast = useToast();
  const [name, setName] = useState(service?.name ?? "");
  const [type, setType] = useState((service?.service_type ?? "electricity").toLowerCase());
  const [min, setMin] = useState(service ? String(Number(service.min_amount)) : "");
  const [max, setMax] = useState(service ? String(Number(service.max_amount)) : "");
  const [fields, setFields] = useState<FieldRow[]>(
    (service?.required_fields ?? []).map((f) => ({
      key: rowKey++, name: f.name, label: f.label, data_type: f.data_type, is_required: f.is_required, help_text: f.help_text,
    })),
  );
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const setField = (key: number, patch: Partial<FieldRow>) =>
    setFields((rows) => rows.map((r) => (r.key === key ? { ...r, ...patch } : r)));

  function validate() {
    const e: Record<string, string> = {};
    if (!name.trim()) e.name = "Enter the service name.";
    if (min && !MONEY.test(min.trim())) e.min = "Use a number with at most 2 decimals.";
    else if (min && !(Number(min) > 0)) e.min = "Must be greater than zero.";
    if (max && !MONEY.test(max.trim())) e.max = "Use a number with at most 2 decimals.";
    else if (max && !(Number(max) > 0)) e.max = "Must be greater than zero.";
    if (!e.min && !e.max && min && max && Number(min) > Number(max)) e.min = "Minimum cannot exceed the maximum.";
    const seen = new Set<string>();
    fields.forEach((f) => {
      const n = f.name.trim().toLowerCase();
      if (!n) e[`f${f.key}n`] = "Name required";
      else if (seen.has(n)) e[`f${f.key}n`] = "Duplicate name";
      seen.add(n);
      if (!f.label.trim()) e[`f${f.key}l`] = "Label required";
    });
    return e;
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    const e = validate();
    setErrors(e); setServerError(null);
    if (Object.keys(e).length) return;
    const payloadFields: RequiredFieldInput[] = fields.map((f) => ({
      name: f.name.trim(), label: f.label.trim(), data_type: f.data_type, is_required: f.is_required,
      help_text: f.help_text?.trim() ? f.help_text.trim() : null,
    }));
    setBusy(true);
    try {
      if (!service) {
        await api.createService(biller.biller_id, {
          name: name.trim(), service_type: type,
          min_amount: min.trim() || null, max_amount: max.trim() || null,
          required_fields: payloadFields,
        });
        toast.success(`Service “${name.trim()}” added to ${biller.name}.`);
      } else {
        await api.updateService(service.service_id, {
          name: name.trim(), service_type: type,
          ...(min.trim() ? { min_amount: min.trim() } : {}), ...(max.trim() ? { max_amount: max.trim() } : {}),
        });
        try {
          await api.replaceRequiredFields(service.service_id, payloadFields);
        } catch (err) {
          toast.error(`Service details were saved, but the customer fields were not: ${errorMessage(err)}`);
          onSaved();
          return;
        }
        toast.success(`Service “${name.trim()}” updated.`);
      }
      onSaved();
    } catch (err) {
      setServerError(errorMessage(err));
    } finally { setBusy(false); }
  }

  return (
    <Modal wide title={service ? `Edit ${service.name}` : `Add service to ${biller.name}`} onClose={onClose}
      footer={<>
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" form="service-form" busy={busy}>{service ? "Save changes" : "Add service"}</Button>
      </>}>
      <form id="service-form" onSubmit={submit} noValidate className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Service name" error={errors.name} className="sm:col-span-2">
            <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} maxLength={120} autoFocus />
          </Field>
          <Field label="Service type" hint="Decides how the fee is calculated.">
            <select className={selectCls} value={type} onChange={(e) => setType(e.target.value)}>
              {!SERVICE_TYPES.includes(type) && <option value={type}>{type} (unsupported)</option>}
              {SERVICE_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Min amount (EGP)" error={errors.min} hint={service ? undefined : "Blank = system default"}>
              <input className={`${inputCls} num`} inputMode="decimal" value={min} onChange={(e) => setMin(e.target.value)} />
            </Field>
            <Field label="Max amount (EGP)" error={errors.max} hint={service ? undefined : "Blank = system default"}>
              <input className={`${inputCls} num`} inputMode="decimal" value={max} onChange={(e) => setMax(e.target.value)} />
            </Field>
          </div>
        </div>

        <div>
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold">Customer fields</h3>
              <p className="text-xs text-ink-mute">The payment form is built from these. Names must match what the biller adapter expects (e.g. meter_number).</p>
            </div>
            <Button type="button" variant="secondary" icon={<Plus size={14} />} onClick={() => setFields((r) => [...r, blankField()])}>Add field</Button>
          </div>
          {!fields.length ? (
            <p className="rounded-lg border border-dashed border-line px-3 py-4 text-center text-sm text-ink-mute">This service asks the customer for no extra details.</p>
          ) : (
            <ul className="space-y-3">
              {fields.map((f) => (
                <li key={f.key} className="rounded-xl border border-line p-3">
                  <div className="grid gap-3 sm:grid-cols-[1fr_1fr_8rem]">
                    <Field label="Field name" error={errors[`f${f.key}n`]}>
                      <input className={inputCls} value={f.name} onChange={(e) => setField(f.key, { name: e.target.value })} maxLength={80} />
                    </Field>
                    <Field label="Label shown to staff" error={errors[`f${f.key}l`]}>
                      <input className={inputCls} value={f.label} onChange={(e) => setField(f.key, { label: e.target.value })} maxLength={120} />
                    </Field>
                    <Field label="Type">
                      <select className={selectCls} value={f.data_type} onChange={(e) => setField(f.key, { data_type: e.target.value })}>
                        {!DATA_TYPES.includes(f.data_type) && <option value={f.data_type}>{f.data_type}</option>}
                        {DATA_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                      </select>
                    </Field>
                  </div>
                  <div className="mt-3 flex flex-wrap items-end gap-3">
                    <Field label="Help text (optional)" className="min-w-0 flex-1">
                      <input className={inputCls} value={f.help_text ?? ""} onChange={(e) => setField(f.key, { help_text: e.target.value })} />
                    </Field>
                    <label className="flex items-center gap-2 pb-2 text-sm text-ink-soft">
                      <input type="checkbox" checked={f.is_required} onChange={(e) => setField(f.key, { is_required: e.target.checked })} /> Required
                    </label>
                    <button type="button" aria-label={`Remove field ${f.name || ""}`} onClick={() => setFields((r) => r.filter((x) => x.key !== f.key))}
                      className="mb-1 rounded-lg p-2 text-bad hover:bg-bad-tint"><Trash2 size={16} /></button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
        {serverError && <p role="alert" className="rounded-lg bg-bad-tint px-3 py-2 text-sm text-bad">{serverError}</p>}
      </form>
    </Modal>
  );
}

/* ------------------------------------------------------------------ */
/* Detail drawer                                                        */
/* ------------------------------------------------------------------ */
function BillerDrawer({ biller, registered, onClose, onChanged }: {
  biller: Biller; registered: string[] | undefined; onClose: () => void; onChanged: () => void;
}) {
  const toast = useToast();
  const [editing, setEditing] = useState<BillerService | "new" | null>(null);
  const [toggling, setToggling] = useState<BillerService | null>(null);
  const adapter = hasAdapter(biller.name, registered);

  async function toggleService(s: BillerService) {
    try {
      await api.updateService(s.service_id, { is_active: !s.is_active });
      toast.success(`${s.name} is now ${s.is_active ? "inactive" : "active"}.`);
      onChanged();
    } catch (err) { toast.error(errorMessage(err)); }
    finally { setToggling(null); }
  }

  return (
    <Drawer title={biller.name} onClose={onClose}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-2">
          <Pill tone={biller.is_active ? "ok" : "bad"}>{biller.is_active ? "Active" : "Inactive"}</Pill>
          <Pill tone={adapter ? "ok" : "wait"}>{adapter ? "Adapter configured" : "No adapter configured"}</Pill>
          <span className="text-xs text-ink-mute">{biller.integration_type} · ID #{biller.biller_id}</span>
        </div>
        {!adapter && (
          <Notice tone="wait" title="Payments to this biller will not work yet">
            No adapter named “{biller.name}” is registered, so PayLink cannot send it payments. Register one in <code>config/billers.json</code>.
          </Notice>
        )}
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold">Services ({biller.services.length})</h3>
          <Button icon={<Plus size={14} />} disabled={!biller.is_active} onClick={() => setEditing("new")}
            title={biller.is_active ? undefined : "Activate the biller to add services"}>Add service</Button>
        </div>
        {!biller.services.length ? <EmptyState title="No services yet" body="Add a service so customers can pay this biller." /> : (
          <ul className="space-y-3">
            {biller.services.map((s) => (
              <li key={s.service_id} className="rounded-xl border border-line p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-semibold">{s.name}</p>
                    <p className="text-xs text-ink-mute">{s.service_type} · ID #{s.service_id}</p>
                  </div>
                  <Pill tone={s.is_active ? "ok" : "bad"}>{s.is_active ? "Active" : "Inactive"}</Pill>
                </div>
                <p className="num mt-2 text-sm text-ink-soft">Pays {formatMoney(s.min_amount)} to {formatMoney(s.max_amount)}</p>
                <div className="mt-2">
                  <p className="text-xs font-medium text-ink-mute">Customer fields</p>
                  {!s.required_fields.length ? <p className="text-sm text-ink-soft">None</p> : (
                    <ul className="mt-1 flex flex-wrap gap-1.5">
                      {s.required_fields.map((f) => (
                        <li key={f.required_field_id} title={f.help_text ?? undefined}
                          className="rounded-full bg-mist px-2.5 py-0.5 text-xs text-ink-soft">
                          {f.label} <span className="text-ink-mute">({f.name}{f.is_required ? "" : ", optional"})</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="mt-3 flex gap-2">
                  <Button variant="secondary" icon={<Pencil size={14} />} onClick={() => setEditing(s)}>Edit</Button>
                  <Button variant="secondary" icon={<Power size={14} />} onClick={() => setToggling(s)}>{s.is_active ? "Deactivate" : "Activate"}</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
      {editing && (
        <ServiceForm biller={biller} service={editing === "new" ? undefined : editing}
          onClose={() => setEditing(null)} onSaved={() => { setEditing(null); onChanged(); }} />
      )}
      {toggling && (
        <ConfirmDialog title={`${toggling.is_active ? "Deactivate" : "Activate"} service`} danger={toggling.is_active}
          confirmLabel={toggling.is_active ? "Deactivate" : "Activate"} onCancel={() => setToggling(null)} onConfirm={() => toggleService(toggling)}
          body={toggling.is_active
            ? <>Customers will no longer be able to pay <strong>{toggling.name}</strong>. Existing payments are not affected.</>
            : <><strong>{toggling.name}</strong> will become available for payments again.</>} />
      )}
    </Drawer>
  );
}

/* ------------------------------------------------------------------ */
/* Page                                                                 */
/* ------------------------------------------------------------------ */
export default function Billers() {
  const toast = useToast();
  const { data, loading, error, reload } = useApi(() => api.billers(true), []);
  const status = useApi(api.integrationStatus, []);
  const [search, setSearch] = useState("");
  const [detailId, setDetailId] = useState<number | null>(null);
  const [form, setForm] = useState<Biller | "new" | null>(null);
  const [toggling, setToggling] = useState<Biller | null>(null);

  const registered = status.data?.registered;
  const q = search.trim().toLowerCase();
  const rows = (data ?? []).filter((b) => !q || b.name.toLowerCase().includes(q));
  const detail = data?.find((b) => b.biller_id === detailId) ?? null;

  async function toggleBiller(b: Biller) {
    try {
      await api.updateBiller(b.biller_id, { is_active: !b.is_active });
      toast.success(`${b.name} is now ${b.is_active ? "inactive" : "active"}.`);
      reload();
    } catch (err) { toast.error(errorMessage(err)); }
    finally { setToggling(null); }
  }

  return (
    <>
      <PageHeader title="Billers" subtitle="Billers, their services, payment limits and the customer details each service asks for."
        action={<Button icon={<Plus size={16} />} onClick={() => setForm("new")}>Add biller</Button>} />
      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-line p-4">
          <SearchBox className="w-full sm:w-72" value={search} onChange={setSearch} placeholder="Search billers" />
        </div>
        {loading && !data ? <LoadingRows /> : error ? <ErrorState message={error} onRetry={reload} /> :
          !rows.length ? (
            <EmptyState title={q ? "No billers match your search" : "No billers configured"}
              body={q ? undefined : "Add a biller, then add the services customers can pay."} />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead><tr className="border-b border-line bg-mist/60">
                  <th className={th}>Biller</th><th className={th}>Integration</th><th className={th}>Adapter</th>
                  <th className={th}>Status</th><th className={`${th} text-right`}>Services</th>
                  <th className={`${th} text-right`}>Actions</th>
                </tr></thead>
                <tbody>
                  {rows.map((b) => {
                    const adapter = hasAdapter(b.name, registered);
                    return (
                      <tr key={b.biller_id} tabIndex={0} onClick={() => setDetailId(b.biller_id)}
                        onKeyDown={(e) => e.key === "Enter" && setDetailId(b.biller_id)}
                        className="cursor-pointer border-b border-line last:border-0 hover:bg-mist/60">
                        <td className={td}><span className="inline-flex items-center gap-2 font-semibold"><Building2 size={16} className="text-ink-mute" />{b.name}</span></td>
                        <td className={`${td} text-ink-soft`}>{b.integration_type}</td>
                        <td className={td}>
                          {status.loading && !status.data ? "…" : status.error ? <Pill>Unknown</Pill>
                            : <Pill tone={adapter ? "ok" : "wait"}>{adapter ? "Configured" : "Missing"}</Pill>}
                        </td>
                        <td className={td}><Pill tone={b.is_active ? "ok" : "bad"}>{b.is_active ? "Active" : "Inactive"}</Pill></td>
                        <td className={`${td} num text-right`}>{b.services.length}</td>
                        <td className={`${td} text-right`} onClick={(e) => e.stopPropagation()}>
                          <div className="inline-flex gap-1.5">
                            <Button variant="secondary" icon={<Pencil size={14} />} onClick={() => setForm(b)} aria-label={`Edit ${b.name}`}>Edit</Button>
                            <Button variant="secondary" icon={<Power size={14} />} onClick={() => setToggling(b)}>{b.is_active ? "Deactivate" : "Activate"}</Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
      </Card>

      {detail && <BillerDrawer biller={detail} registered={registered} onClose={() => setDetailId(null)} onChanged={reload} />}
      {form && <BillerForm biller={form === "new" ? undefined : form} onClose={() => setForm(null)} onSaved={() => { setForm(null); reload(); }} />}
      {toggling && (
        <ConfirmDialog title={`${toggling.is_active ? "Deactivate" : "Activate"} biller`} danger={toggling.is_active}
          confirmLabel={toggling.is_active ? "Deactivate" : "Activate"} onCancel={() => setToggling(null)} onConfirm={() => toggleBiller(toggling)}
          body={toggling.is_active
            ? <>Payments to every service of <strong>{toggling.name}</strong> will be refused until it is activated again. Existing payments are not affected.</>
            : <><strong>{toggling.name}</strong> will accept payments again.</>} />
      )}
    </>
  );
}
