import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { ArrowRightLeft, Briefcase, Building2, FileCheck2, LayoutDashboard, Menu, Users, Wallet, X } from "lucide-react";
import { API_BASE_URL } from "../lib/api";
import { useApi } from "../hooks/useApi";
import axios from "axios";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/payments", label: "Payments", icon: ArrowRightLeft },
  { to: "/customers", label: "Customers", icon: Users },
  { to: "/agents", label: "Agents", icon: Briefcase },
  { to: "/wallets", label: "Wallets", icon: Wallet },
  { to: "/billers", label: "Billers", icon: Building2 },
  { to: "/reconciliation", label: "Reconciliation", icon: FileCheck2 },
];

function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <span className="grid h-8 w-8 place-items-center rounded-lg bg-ink">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#2dd4bf" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M4 12h16M14 6l6 6-6 6" />
        </svg>
      </span>
      <span className="text-lg font-extrabold tracking-tight">PayLink</span>
    </div>
  );
}

function Nav({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="mt-8 flex flex-col gap-1">
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink key={to} to={to} end={end} onClick={onNavigate}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors ${
              isActive ? "bg-teal-tint text-teal-deep" : "text-ink-soft hover:bg-mist"}`}>
          <Icon size={18} aria-hidden /> {label}
        </NavLink>
      ))}
    </nav>
  );
}

function ApiStatus() {
  const { data, error, loading } = useApi(() => axios.get(`${API_BASE_URL}/health`).then((r) => r.data), []);
  const ok = !loading && !error && data?.status === "ok";
  return (
    <span className="flex items-center gap-2 text-xs font-semibold text-ink-soft" title={API_BASE_URL}>
      <span className={`h-2 w-2 rounded-full ${loading ? "bg-line" : ok ? "bg-teal-brand" : "bg-bad"}`} />
      {loading ? "Checking API" : ok ? "API connected" : "API unreachable"}
    </span>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const current = NAV.find((n) => (n.end ? pathname === n.to : pathname.startsWith(n.to)));

  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-white p-5 lg:flex">
        <Logo />
        <Nav />
        <p className="mt-auto text-xs text-ink-mute">Bill payments, wallets and agent commissions.</p>
      </aside>

      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button aria-label="Close menu" className="absolute inset-0 bg-ink/40" onClick={() => setOpen(false)} />
          <aside className="drawer-in relative h-full w-64 bg-white p-5">
            <div className="flex items-center justify-between">
              <Logo />
              <button aria-label="Close menu" onClick={() => setOpen(false)} className="rounded-lg p-1.5 hover:bg-mist"><X size={18} /></button>
            </div>
            <Nav onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-white/90 px-4 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <button aria-label="Open menu" onClick={() => setOpen(true)} className="rounded-lg p-1.5 hover:bg-mist lg:hidden"><Menu size={20} /></button>
            <span className="text-sm font-semibold text-ink-soft">{current?.label ?? "PayLink"}</span>
          </div>
          <ApiStatus />
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-8 sm:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
