import { useState } from "react";
import { ShieldCheck, ShieldOff, ShieldPlus } from "lucide-react";
import { api, errorMessage } from "../lib/api";
import { Button, ConfirmDialog } from "./ui";
import { useToast } from "./Toast";
import type { UserWithBalance } from "../lib/types";

type Pending = "verify" | "block" | "unblock" | null;

/** Verification and block/unblock actions; every one asks for confirmation first. */
export default function AccountActions({ user, onChanged }: { user: UserWithBalance; onChanged: () => void }) {
  const toast = useToast();
  const [pending, setPending] = useState<Pending>(null);
  const isAgent = user.role === "Agent";

  async function run(action: Exclude<Pending, null>) {
    try {
      if (action === "verify") await api.approveVerification(user.user_id);
      else if (action === "block") await api.blockUser(user.user_id);
      else await api.unblockUser(user.user_id);
      toast.success(
        action === "verify" ? `${user.name} is now Verified.`
          : action === "block" ? `${user.name} was blocked.` : `${user.name} is active again.`,
      );
      setPending(null);
      onChanged();
    } catch (err) {
      toast.error(errorMessage(err));
      setPending(null);
    }
  }

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {!isAgent && user.verification_level !== "Verified" && (
          <Button variant="secondary" icon={<ShieldPlus size={15} />} onClick={() => setPending("verify")}>Approve verification</Button>
        )}
        {user.status === "Active"
          ? <Button variant="secondary" icon={<ShieldOff size={15} />} onClick={() => setPending("block")}>Block account</Button>
          : <Button variant="secondary" icon={<ShieldCheck size={15} />} onClick={() => setPending("unblock")}>Unblock account</Button>}
      </div>

      {pending === "verify" && (
        <ConfirmDialog title="Approve verification" confirmLabel="Approve" onCancel={() => setPending(null)} onConfirm={() => run("verify")}
          body={<>Upgrade <strong>{user.name}</strong> from Basic to Verified. This raises their daily payment limit.</>} />
      )}
      {pending === "block" && (
        <ConfirmDialog title="Block account" confirmLabel="Block" danger onCancel={() => setPending(null)} onConfirm={() => run("block")}
          body={isAgent
            ? <>Payments can no longer be created through <strong>{user.name}</strong> until the account is unblocked.</>
            : <><strong>{user.name}</strong> will not be able to pay bills or top up until the account is unblocked.</>} />
      )}
      {pending === "unblock" && (
        <ConfirmDialog title="Unblock account" confirmLabel="Unblock" onCancel={() => setPending(null)} onConfirm={() => run("unblock")}
          body={<>Restore <strong>{user.name}</strong> to Active.</>} />
      )}
    </>
  );
}
