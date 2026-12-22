import { Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import Payments from "./pages/Payments";
import Wallets from "./pages/Wallets";
import Billers from "./pages/Billers";
import Reconciliation from "./pages/Reconciliation";
import Customers from "./pages/Customers";
import Agents from "./pages/Agents";
import CreatePayment from "./pages/CreatePayment";
import { ToastProvider } from "./components/Toast";

export default function App() {
  return (
    <ToastProvider>
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="payments" element={<Payments />} />
        <Route path="payments/new" element={<CreatePayment />} />
        <Route path="customers" element={<Customers />} />
        <Route path="agents" element={<Agents />} />
        <Route path="wallets" element={<Wallets />} />
        <Route path="billers" element={<Billers />} />
        <Route path="reconciliation" element={<Reconciliation />} />
        <Route path="*" element={<p className="py-20 text-center text-ink-soft">Page not found.</p>} />
      </Route>
    </Routes>
    </ToastProvider>
  );
}
