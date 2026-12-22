
import axios, { AxiosError } from "axios";
import type {
  Biller, BillerService, DailyLimitInfo, DashboardSummary, FeeQuote, IntegrationStatus,
  LedgerListResponse, PaymentCreateBody, PaymentCreated, PaymentDetail, PaymentListResponse,
  PaymentsOverTimePoint, ReconciliationReportDetail, ReconciliationReportItem,
  RecentCommission, RequiredFieldInput, TopUpOut, UserOut, UserWithBalance, WalletOut,
} from "./types";

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

const http = axios.create({ baseURL: API_BASE_URL, timeout: 15000 });

/** Turn any failure into a message that says what went wrong. */
export function errorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const e = err as AxiosError<{ detail?: unknown }>;
    if (!e.response) {
      return `Can't reach the PayLink API at ${API_BASE_URL}. Check that the backend is running.`;
    }
    const detail = e.response.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join("; ");
    }
    return `Request failed with status ${e.response.status}.`;
  }
  return err instanceof Error ? err.message : "Something went wrong.";
}

/**
 * True when we cannot tell whether the backend processed the request: no response at all
 * (network error or client timeout) or a 5xx. Payments must never be re-sent with a new
 * idempotency key in that situation.
 */
export function isAmbiguousFailure(err: unknown): boolean {
  if (!axios.isAxiosError(err)) return false;
  return !err.response || err.response.status >= 500;
}

export interface PaymentFilters {
  status?: string;
  payment_id?: number;
  user_id?: number;
  agent_id?: number;
  biller_id?: number;
  service_id?: number;
  date_from?: string;
  date_to?: string;
  limit?: number;
  offset?: number;
}

export interface LedgerFilters {
  user_id?: number;
  entry_type?: string;
  bucket?: string;
  direction?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
  offset?: number;
}

export interface ServiceBody {
  name?: string;
  service_type?: string;
  min_amount?: string | null;
  max_amount?: string | null;
  is_active?: boolean;
}

export const api = {
  summary: () => http.get<DashboardSummary>("/dashboard/summary").then((r) => r.data),
  paymentsOverTime: (days: number) =>
    http.get<PaymentsOverTimePoint[]>("/dashboard/payments-over-time", { params: { days } }).then((r) => r.data),
  recentCommissions: (limit = 6) =>
    http.get<RecentCommission[]>("/dashboard/recent-commissions", { params: { limit } }).then((r) => r.data),
  payments: (params: PaymentFilters) =>
    http.get<PaymentListResponse>("/payments/", { params }).then((r) => r.data),
  payment: (id: number) => http.get<PaymentDetail>(`/payments/${id}`).then((r) => r.data),
  users: (role?: "Customer" | "Agent", search?: string) =>
    http.get<UserWithBalance[]>("/dashboard/users", { params: { role, search: search || undefined } }).then((r) => r.data),
  user: (id: number) => http.get<UserWithBalance>(`/dashboard/users/${id}`).then((r) => r.data),
  dailyLimit: (id: number) => http.get<DailyLimitInfo>(`/dashboard/users/${id}/daily-limit`).then((r) => r.data),
  register: (body: { name: string; email: string; phone: string; role: "Customer" | "Agent" }) =>
    http.post<UserOut>("/accounts/register", body).then((r) => r.data),
  approveVerification: (id: number) =>
    http.post<UserOut>(`/accounts/${id}/verification`, { approved: true }).then((r) => r.data),
  blockUser: (id: number) => http.post<UserOut>(`/accounts/${id}/block`).then((r) => r.data),
  unblockUser: (id: number) => http.post<UserOut>(`/accounts/${id}/unblock`).then((r) => r.data),
  commissions: (params: { agent_id?: number; limit?: number; offset?: number }) =>
    http.get<RecentCommission[]>("/dashboard/recent-commissions", { params }).then((r) => r.data),
  ledger: (params: LedgerFilters) =>
    http.get<LedgerListResponse>("/dashboard/ledger", { params }).then((r) => r.data),
  topUps: (userId: number) => http.get<TopUpOut[]>(`/wallets/${userId}/topups`).then((r) => r.data),
  wallet: (userId: number) => http.get<WalletOut>(`/wallets/${userId}`).then((r) => r.data),
  topUp: (userId: number, body: { amount: string; method: string; simulate_success: boolean }) =>
    http.post<TopUpOut>(`/wallets/${userId}/topups`, body).then((r) => r.data),
  billers: (includeInactive = false) =>
    http.get<Biller[]>("/billers", { params: { include_inactive: includeInactive || undefined } }).then((r) => r.data),
  integrationStatus: () => http.get<IntegrationStatus>("/billers/integration-status").then((r) => r.data),
  createBiller: (body: { name: string; integration_type: string }) =>
    http.post<Biller>("/billers", body).then((r) => r.data),
  updateBiller: (id: number, body: { name?: string; integration_type?: string; is_active?: boolean }) =>
    http.patch<Biller>(`/billers/${id}`, body).then((r) => r.data),
  createService: (billerId: number, body: ServiceBody & { name: string; service_type: string; required_fields: RequiredFieldInput[] }) =>
    http.post<BillerService>(`/billers/${billerId}/services`, body).then((r) => r.data),
  updateService: (id: number, body: ServiceBody) =>
    http.patch<BillerService>(`/billers/services/${id}`, body).then((r) => r.data),
  replaceRequiredFields: (serviceId: number, fields: RequiredFieldInput[]) =>
    http.put<BillerService>(`/billers/services/${serviceId}/required-fields`, fields).then((r) => r.data),
  feeQuote: (amount: string, serviceType: string) =>
    http.get<FeeQuote>("/fees/calculateFee", { params: { amount, service_type: serviceType.toLowerCase() } }).then((r) => r.data),
  createPayment: (body: PaymentCreateBody) =>
    // Longer timeout than other calls: the backend waits on the biller before answering.
    http.post<PaymentCreated>("/payments/", body, { timeout: 45000 }).then((r) => r.data),
  /** The backend takes the raw CSV text as the request body (not multipart). */
  uploadSettlement: (biller: string, settlementDate: string, csvText: string) =>
    http
      .post<{ report_id: number }>(`/reconciliation/${encodeURIComponent(biller)}`, csvText, {
        params: { settlement_date: settlementDate },
        headers: { "Content-Type": "text/csv" },
        timeout: 60000,
      })
      .then((r) => r.data),
  reconciliationReports: () =>
    http.get<ReconciliationReportItem[]>("/dashboard/reconciliation-reports").then((r) => r.data),
  reconciliationReport: (id: number) =>
    http.get<ReconciliationReportDetail>(`/reconciliation/reports/${id}`).then((r) => r.data),
};
