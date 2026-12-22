import { useState } from "react";
import { api, errorMessage } from "../lib/api";
import { Button, Field, Modal, inputCls } from "./ui";
import { useToast } from "./Toast";
import type { UserOut } from "../lib/types";

// Only format checks here; uniqueness and everything else is decided by the backend.
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

interface Errors { name?: string; email?: string; phone?: string }

/** Registers a customer or an agent. The backend creates the wallet in the same step. */
export default function RegisterModal({ role: initialRole, chooseRole = false, onClose, onCreated }: {
  role: "Customer" | "Agent"; chooseRole?: boolean; onClose: () => void; onCreated: (u: UserOut) => void;
}) {
  const toast = useToast();
  const [role, setRole] = useState(initialRole);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function validate(): Errors {
    const e: Errors = {};
    if (name.trim().length < 2) e.name = "Enter at least 2 characters.";
    if (!EMAIL.test(email.trim())) e.email = "Enter a valid email address.";
    if (phone.trim().length < 7) e.phone = "Enter at least 7 characters.";
    return e;
  }

  async function submit(ev: React.FormEvent) {
    ev.preventDefault();
    const e = validate();
    setErrors(e);
    setServerError(null);
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      const user = await api.register({ name: name.trim(), email: email.trim(), phone: phone.trim(), role });
      toast.success(`${role} “${user.name}” registered with a new wallet.`);
      onCreated(user);
    } catch (err) {
      setServerError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={chooseRole ? "New account and wallet" : `Register ${role.toLowerCase()}`} onClose={onClose}
      footer={<>
        <Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button type="submit" form="register-form" busy={busy}>Register {role.toLowerCase()}</Button>
      </>}>
      <form id="register-form" onSubmit={submit} noValidate className="space-y-4">
        <p className="text-sm text-ink-soft">
          A new {role.toLowerCase()} starts as <strong>Basic</strong> and <strong>Active</strong> with an empty wallet.
        </p>
        {chooseRole && (
          <Field label="Account type" hint="Every account gets its own wallet when it is created.">
            <select className={inputCls} value={role} onChange={(e) => setRole(e.target.value as "Customer" | "Agent")}>
              <option value="Customer">Customer</option>
              <option value="Agent">Agent</option>
            </select>
          </Field>
        )}
        <Field label="Full name" error={errors.name}>
          <input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} autoFocus maxLength={120} />
        </Field>
        <Field label="Email" error={errors.email}>
          <input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Phone" error={errors.phone}>
          <input className={inputCls} type="tel" value={phone} onChange={(e) => setPhone(e.target.value)} maxLength={30} />
        </Field>
        {serverError && <p role="alert" className="rounded-lg bg-bad-tint px-3 py-2 text-sm text-bad">{serverError}</p>}
      </form>
    </Modal>
  );
}
