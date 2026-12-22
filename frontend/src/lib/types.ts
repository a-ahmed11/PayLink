// Types mirror the FastAPI response models exactly (Decimals arrive as strings).
export type Money = string;

export type PaymentStatus =
  | "Initiated" | "FundsHeld" | "SentToBiller" | "Completed"
  | "Failed" | "Unknown" | "Rejected" | "Refunded";

export interface PaymentListItem {
  payment_id: number;
  user_id: number;
  customer_name: string | null;
  agent_id: number | null;
  agent_name: string | null;
  service_id: number;
  service_name: string | null;
  biller_name: string | null;
  amount: Money;
  fee: Money;
  total_amount: Money;
  agent_commission: Money | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface PaymentListResponse {
  items: PaymentListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface StatusHistoryItem {
  history_id: number;
  old_status: string | null;
  new_status: string;
  reason: string;
  changed_at: string;
}

export interface PaymentDetail extends PaymentListItem {
  idempotency_key: string;
  wallet_id: number;
  /** fee - agent commission; null until the payment has Completed. */
  platform_revenue: Money | null;
  status_history: StatusHistoryItem[];
}

/** Response of POST /payments/ (the backend's PaymentResponse). */
export interface PaymentCreated {
  payment_id: number;
  user_id: number;
  agent_id: number | null;
  service_id: number;
  amount: Money;
  fee: Money;
  total_amount: Money;
  status: string;
}

export interface PaymentCreateBody {
  user_id: number;
  agent_id: number | null;
  service_id: number;
  amount: string;
  customer_fields: Record<string, string>;
  idempotency_key: string;
}

export interface FeeQuote {
  amount: Money;
  service_type: string;
  fee: Money;
  total: Money;
}

export interface UserOut {
  user_id: number;
  name: string;
  email: string;
  phone: string;
  role: string;
  verification_level: string;
  status: string;
  registered_at: string;
}

export interface DailyLimitInfo {
  user_id: number;
  role: string;
  verification_level: string;
  applies: boolean;
  daily_limit: Money | null;
  used_today: Money;
  remaining_today: Money | null;
  min_payment: Money;
  max_payment: Money;
}

export interface LedgerListItem {
  ledger_entry_id: number;
  wallet_id: number;
  owner_user_id: number;
  owner_name: string;
  owner_role: string;
  entry_type: string;
  bucket: string;
  direction: string;
  amount: Money;
  reason: string;
  reference: string | null;
  created_at: string;
}

export interface LedgerListResponse {
  items: LedgerListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface RequiredFieldInput {
  name: string;
  label: string;
  data_type: string;
  is_required: boolean;
  help_text: string | null;
}

export interface IntegrationStatus {
  registered: string[];
}

export interface DashboardSummary {
  total_payments: number;
  completed_payments: number;
  failed_payments: number;
  unknown_pending_payments: number;
  rejected_payments: number;
  refunded_payments: number;
  total_volume: Money;
  total_fees: Money;
  total_agent_commissions: Money;
  platform_fee_revenue: Money;
  status_counts: Record<string, number>;
}

export interface PaymentsOverTimePoint {
  date: string;
  total: number;
  completed: number;
  failed: number;
  pending: number;
  volume: Money;
}

export interface RecentCommission {
  ledger_entry_id: number;
  agent_id: number;
  agent_name: string;
  payment_id: number | null;
  amount: Money;
  reason: string;
  created_at: string;
}

export interface UserWithBalance {
  user_id: number;
  name: string;
  email: string;
  phone: string;
  role: string;
  verification_level: string;
  status: string;
  registered_at: string;
  wallet_id: number | null;
  available_balance: Money;
  held_balance: Money;
}

export interface LedgerEntry {
  ledger_entry_id: number;
  entry_type: string;
  bucket: string;
  direction: string;
  amount: Money;
  reason: string;
  reference: string | null;
  created_at: string;
}

export interface WalletOut {
  wallet_id: number;
  user_id: number;
  available_balance: Money;
  held_balance: Money;
  history: LedgerEntry[];
}

export interface TopUpOut {
  topup_id: number;
  wallet_id: number;
  amount: Money;
  method: string;
  simulate_success: boolean;
  status: string;
  created_at: string;
  completed_at: string | null;
}

export interface RequiredField {
  required_field_id: number;
  name: string;
  label: string;
  data_type: string;
  is_required: boolean;
  help_text: string | null;
}

export interface BillerService {
  service_id: number;
  biller_id: number;
  name: string;
  service_type: string;
  min_amount: Money;
  max_amount: Money;
  is_active: boolean;
  required_fields: RequiredField[];
}

export interface Biller {
  biller_id: number;
  name: string;
  integration_type: string;
  is_active: boolean;
  services: BillerService[];
}

export interface ReconciliationReportItem {
  report_id: number;
  biller_name: string;
  settlement_date: string;
  total_entries: number;
  matched_count: number;
  mismatch_count: number;
  unmatched_count: number;
  created_at: string;
}

export interface Discrepancy {
  discrepancy_id: number;
  payment_reference: string;
  discrepancy_type: string;
  paylink_status: string | null;
  biller_status: string | null;
  paylink_amount: string | null;
  biller_amount: string | null;
  note: string | null;
  reviewed: boolean;
}

export interface ResolutionCandidate {
  resolution_id: number;
  payment_reference: string;
  target_status: string;
  reason: string;
  requires_wallet_release: boolean;
  applied: boolean;
}

export type DiscrepancyType =
  | "AMOUNT_MISMATCH"
  | "STATUS_MISMATCH"
  | "UNMATCHED_SETTLEMENT_ENTRY"
  | "PAYLINK_PAYMENT_MISSING_FROM_SETTLEMENT"
  | "DUPLICATE_SETTLEMENT_ENTRY";

export interface ReconciliationReportDetail {
  report_id: number;
  biller_name: string;
  settlement_date: string;
  total_entries: number;
  matched_count: number;
  mismatch_count: number;
  unmatched_count: number;
  discrepancies: Discrepancy[];
  resolution_candidates: ResolutionCandidate[];
}
