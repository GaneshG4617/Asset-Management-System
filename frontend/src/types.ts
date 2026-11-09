export type ModuleKey =
  | 'dashboard'
  | 'employees'
  | 'vendors'
  | 'assets'
  | 'software'
  | 'assignments'
  | 'repairs'
  | 'returns'
  | 'reports';

export type AccessLevel = 'read' | 'write';

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  permissions: Partial<Record<ModuleKey, AccessLevel | 'none'>>;
}

export interface Employee {
  id: number;
  employee_code: string;
  name: string;
  email: string;
  department: string;
  designation: string;
  location: string;
  joining_date: string | null;
  status: string;
  has_assigned_assets?: boolean;
}

export interface EmployeeDetail extends Employee {
  assigned_assets: {
    asset_id: number;
    asset_code: string;
    asset_type_name: string;
    brand: string;
    model: string;
    assigned_date: string;
    status: string;
    team_department?: string | null;
  }[];
}

export interface Vendor {
  id: number;
  vendor_code: string;
  name: string;
  contact_person: string | null;
  email: string | null;
  phone: string | null;
  address: string | null;
  gst_number: string | null;
  status: string;
  has_supplied_assets?: boolean;
}

export interface VendorPurchasedAsset {
  asset_id: number;
  asset_code: string;
  asset_type_name: string;
  brand: string;
  model: string;
  purchase_date: string | null;
  status: string;
}

export interface VendorHistoryEvent {
  id: number;
  asset_id: number;
  asset_code: string;
  asset_type_name: string;
  brand: string;
  model: string;
  action: string;
  description: string;
  performed_by: string | null;
  timestamp: string;
}

export interface VendorDetail extends Vendor {
  assets: VendorPurchasedAsset[];
  history: VendorHistoryEvent[];
}

export interface AssetType {
  id: number;
  code: string;
  name: string;
  useful_life_years?: string | number | null;
  track_lifecycle?: boolean;
  asset_count?: number;
}

export interface AssetSpec {
  id?: number;
  asset_id?: number;
  processor?: string | null;
  generation?: string | null;
  ram?: string | null;
  ram_type?: string | null;
  storage?: string | null;
  storage_type?: string | null;
  gpu?: string | null;
  gpu_memory?: string | null;
  operating_system?: string | null;
  screen_size?: string | null;
  resolution?: string | null;
  panel_type?: string | null;
  ports?: string | null;
  connection_type?: string | null;
  storage_capacity?: string | null;
  interface?: string | null;
  cable_type?: string | null;
  length?: string | null;
  connector?: string | null;
  other_details?: Record<string, unknown> | null;
}

export type WarrantyStatus = 'NONE' | 'ACTIVE' | 'EXPIRING_SOON' | 'EXPIRED';
export type AssetHealthStatus = 'HEALTHY' | 'ATTENTION' | 'CRITICAL' | 'OUT_OF_SERVICE';

export interface AssetHealthIndicator {
  rule: string;
  level: 'ATTENTION' | 'CRITICAL';
  message: string;
}

export interface AssetHealth {
  asset_id: number;
  status: AssetHealthStatus;
  summary: string;
  reasons: string[];
  indicators: AssetHealthIndicator[];
  missing_data?: string[];
  repair_count: number;
  recent_repair_count?: number;
  repairs_without_cost?: number;
  repair_cost: string | number | null;
  purchase_cost: string | number | null;
  current_value?: string | number | null;
  open_repair_cost?: string | number | null;
  lifecycle_tracked?: boolean;
  asset_age_years?: string | number | null;
  age_source?: 'FIRST_ACTIVE_DATE' | 'IN_SERVICE_DATE' | 'PURCHASE_DATE' | null;
  age_date?: string | null;
  useful_life_years?: string | number | null;
}
export type AttachmentKind = 'BILL' | 'WARRANTY_CARD';

export interface AssetAttachment {
  id: number;
  kind: AttachmentKind;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_by: string | null;
  created_at: string;
}

export interface AssetListItem {
  id: number;
  asset_code: string;
  asset_type_code: string;
  asset_type_name: string;
  brand: string;
  model: string;
  /** null only for a stock-count asset whose serial has not been recorded yet. */
  serial_number: string | null;
  vendor_name: string | null;
  status: string;
  condition: string;
  location: string | null;
  purchase_date: string | null;
  warranty_expiry_date?: string | null;
  warranty_status?: WarrantyStatus;
  current_employee_name: string | null;
  current_employee_code: string | null;
  health_status?: AssetHealthStatus | null;
  health_reason?: string | null;
  /** Only a record that was never used may be deleted; a used asset is dumped instead. */
  can_delete?: boolean;
  issued_accessories?: Record<string, boolean> | null;
}

export interface AssignmentMember {
  id: number;
  employee_code: string;
  name: string;
}

export interface AssetDetail {
  id: number;
  asset_code: string;
  asset_type: AssetType;
  vendor_id: number | null;
  vendor_name: string | null;
  brand: string;
  model: string;
  serial_number: string | null;
  purchase_date: string | null;
  purchase_cost: string | number | null;
  received_date: string | null;
  first_active_date?: string | null;
  in_service_date?: string | null;
  manufacturing_date?: string | null;
  location: string | null;
  status: string;
  condition: string;
  notes: string | null;
  warranty_months: number | null;
  warranty_expiry_date: string | null;
  warranty_status: WarrantyStatus;
  warranty_days_remaining?: number | null;
  dumped_at?: string | null;
  dump_reason?: string | null;
  lost_at?: string | null;
  lost_reason?: string | null;
  repair_summary?: {
    count: number;
    total_cost: string | number | null;
  } | null;
  attachments: AssetAttachment[];
  specifications: AssetSpec | null;
  current_assignment: {
    id: number;
    assignment_code: string;
    assignment_kind?: string;
    team_department?: string | null;
    employee_id: number | null;
    employee_code: string | null;
    employee_name: string | null;
    assigned_date: string;
    condition: string | null;
    remarks: string | null;
    accessories?: Record<string, boolean> | null;
    members?: AssignmentMember[];
  } | null;
  history: {
    id: number;
    action: string;
    description: string;
    performed_by: string | null;
    performed_by_email?: string | null;
    timestamp: string;
    from_employee_name: string | null;
    to_employee_name: string | null;
  }[];
}

export interface Assignment {
  id: number;
  assignment_code: string;
  asset_id: number;
  asset_code: string;
  asset_type_name?: string | null;
  brand: string;
  model: string;
  assignment_kind?: string;
  team_department?: string | null;
  employee_id: number | null;
  employee_code: string | null;
  employee_name: string | null;
  members?: AssignmentMember[];
  assigned_date: string;
  returned_date: string | null;
  assigned_by: string | null;
  condition: string | null;
  remarks: string | null;
  accessories?: Record<string, boolean> | null;
  is_current: boolean;
}

export interface Repair {
  id: number;
  asset_id: number;
  asset_code: string;
  brand: string;
  model: string;
  repair_date: string;
  problem: string;
  repair_vendor: string | null;
  repair_cost: string | number | null;
  returned_date: string | null;
  status: string;
  previous_status?: string | null;
  remarks: string | null;
  issued_accessories?: Record<string, boolean> | null;
}

export interface AssetReturn {
  id: number;
  asset_id: number;
  asset_code: string;
  employee_id: number | null;
  employee_name: string;
  team_department?: string | null;
  return_date: string;
  condition: string | null;
  accessories: Record<string, boolean> | null;
  missing_accessories?: string[];
  unexpected_accessories?: string[];
  remarks: string | null;
}

export interface DashboardTypeCount {
  type_code: string;
  type_name: string;
  count: number;
  available: number;
  assigned: number;
  under_repair: number;
  dumped: number;
  lost: number;
}

export interface DashboardData {
  total_assets: number;
  by_status: { status: string; count: number }[];
  by_type: DashboardTypeCount[];
  recent_activity: {
    id: number;
    asset_id: number;
    asset_code: string;
    brand: string;
    model: string;
    action: string;
    description: string;
    timestamp: string;
  }[];
  health_counts?: DashboardHealthCounts;
  needs_attention?: DashboardNeedsAttention[];
}

export interface DashboardHealthCounts {
  healthy: number;
  attention: number;
  critical: number;
  out_of_service: number;
}

export interface DashboardNeedsAttention {
  asset_id: number;
  asset_code: string;
  brand: string;
  model: string;
  status: string;
  health_status: 'ATTENTION' | 'CRITICAL';
  reason: string | null;
}

// ---------------------------------------------------------------------------- software
// Money arrives as strings (Decimal). Stored status, effective status, renewal state, and every
// derived cost are computed by the server; the UI renders them and never recomputes expiry.

export type SoftwareProductStatus = 'ACTIVE' | 'INACTIVE' | 'ARCHIVED';
export type SoftwareSubscriptionStatus =
  | 'ACTIVE'
  | 'TRIAL'
  | 'PENDING'
  | 'SUSPENDED'
  | 'EXPIRED'
  | 'CANCELLED'
  | 'RENEWING'
  | 'ARCHIVED';
export type SoftwareRenewalState =
  | 'AWAITING_CONFIRMATION'
  | 'DUE'
  | 'OVERDUE'
  | 'MISSING'
  | 'UPCOMING'
  | 'NOT_APPLICABLE'
  | '';
export type SoftwareSpendBasis = 'ACTUAL' | 'BUDGET' | 'NONE';
export type SoftwareAllocationTarget = 'EMPLOYEE' | 'DEPARTMENT' | 'ORGANIZATION' | 'SERVICE_ACCOUNT';
export type SoftwareAttachmentKind = 'INVOICE' | 'CONTRACT' | 'PURCHASE_ORDER' | 'LICENSE_AGREEMENT';
export type SoftwareLicenseModel =
  | 'PER_USER'
  | 'PER_SEAT'
  | 'ORGANIZATION'
  | 'CONCURRENT'
  | 'DEVICE'
  | 'VOLUME'
  | 'USAGE'
  | 'CONSUMPTION'
  | 'PERPETUAL';
export type SoftwareBillingCycle =
  | 'MONTHLY'
  | 'QUARTERLY'
  | 'HALF_YEARLY'
  | 'ANNUAL'
  | 'ONE_TIME'
  | 'USAGE'
  | 'CUSTOM';

type Money = string | number | null;

export interface SoftwareSubscription {
  id: number;
  product_id: number;
  plan_name: string;
  license_model: SoftwareLicenseModel | string;
  billing_cycle: SoftwareBillingCycle | string;
  custom_cycle_months: number | null;
  currency: string;
  unit_price: Money;
  period_cost: Money;
  seat_count: number | null;
  current_period_spend: Money;
  budget_amount: Money;
  start_date: string;
  renewal_date: string | null;
  trial_end_date: string | null;
  cancellation_effective_date: string | null;
  auto_renew: boolean;
  /** Stored status as an admin set it. */
  status: SoftwareSubscriptionStatus | string;
  contract_reference: string | null;
  purchase_order_reference: string | null;
  notes: string | null;
  created_at?: string | null;
  updated_at?: string | null;

  stored_status: SoftwareSubscriptionStatus | string;
  effective_status: SoftwareSubscriptionStatus | string;
  renewal_state: SoftwareRenewalState | string;
  days_until_renewal: number | null;
  health_level: string | null;
  health_reasons: string[];

  months_in_cycle: number | null;
  monthly_recurring: Money;
  annualized_recurring: Money;
  cost_per_seat_per_period: Money;
  one_time_expenditure: Money;
  committed_period_cost: Money;
  actual_usage_spend: Money;
  /** The budget, an estimate. Never actual spend. */
  estimated_usage_spend: Money;
  spend_basis: SoftwareSpendBasis | string;
  open_allocated_quantity: number;
  unused_seats: number | null;
  unused_monthly_cost: Money;
}

export interface SoftwareAllocation {
  id: number;
  subscription_id: number;
  product_id: number | null;
  product_name: string | null;
  plan_name: string | null;
  target_type: SoftwareAllocationTarget | string;
  employee_id: number | null;
  employee_name: string | null;
  department: string | null;
  label: string | null;
  quantity: number;
  allocated_at: string;
  revoked_at: string | null;
  notes: string | null;
  is_open: boolean;
}

export interface SoftwareRenewalTerm {
  id: number;
  subscription_id: number;
  renewed_at: string;
  actor_email: string | null;
  performed_by: string | null;
  previous_plan_name: string;
  new_plan_name: string;
  previous_start_date: string;
  new_start_date: string;
  previous_renewal_date: string | null;
  new_renewal_date: string | null;
  previous_billing_cycle: string;
  new_billing_cycle: string;
  previous_custom_cycle_months: number | null;
  new_custom_cycle_months: number | null;
  license_model: string;
  currency: string;
  previous_unit_price: Money;
  new_unit_price: Money;
  previous_period_cost: Money;
  new_period_cost: Money;
  previous_seat_count: number | null;
  new_seat_count: number | null;
  auto_renew: boolean;
  contract_reference: string | null;
  purchase_order_reference: string | null;
}

export interface SoftwareCostChange {
  id: number;
  subscription_id: number;
  source: 'EDIT' | 'RENEWAL' | string;
  renewal_term_id: number | null;
  previous_unit_price: Money;
  new_unit_price: Money;
  previous_period_cost: Money;
  new_period_cost: Money;
  previous_seat_count: number | null;
  new_seat_count: number | null;
  previous_currency: string | null;
  new_currency: string | null;
  previous_billing_cycle: string | null;
  new_billing_cycle: string | null;
  previous_custom_cycle_months: number | null;
  new_custom_cycle_months: number | null;
  actor_email: string | null;
  created_at: string | null;
}

export interface SoftwareHistoryEvent {
  id: number;
  product_id: number;
  subscription_id: number | null;
  action: string;
  description: string;
  performed_by: string | null;
  actor_email: string | null;
  event_date: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string | null;
}

export interface SoftwareAttachment {
  id: number;
  product_id: number;
  kind: SoftwareAttachmentKind | string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  uploaded_by: string | null;
  created_at: string;
}

export interface SoftwareSubscriptionDetail extends SoftwareSubscription {
  product_name: string | null;
  allocations: SoftwareAllocation[];
  renewal_terms: SoftwareRenewalTerm[];
  cost_changes: SoftwareCostChange[];
}

export interface SoftwareProduct {
  id: number;
  name: string;
  vendor_id: number | null;
  vendor_name: string | null;
  category: string | null;
  software_type: string | null;
  description: string | null;
  website: string | null;
  product_url: string | null;
  status: SoftwareProductStatus | string;
  owner_employee_id: number | null;
  owner_name: string | null;
  department: string | null;
  notes: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface SoftwareProductListItem extends SoftwareProduct {
  subscription_count: number;
  open_allocated_quantity: number;
  purchased_seats: number | null;
  utilization_percent: Money;
  next_renewal_date: string | null;
  worst_renewal_state: SoftwareRenewalState | string | null;
  monthly_recurring_by_currency: Record<string, string | number>;
  subscriptions: SoftwareSubscription[];
}

export interface SoftwareProductDetail extends SoftwareProduct {
  subscriptions: SoftwareSubscriptionDetail[];
  history: SoftwareHistoryEvent[];
  attachments: SoftwareAttachment[];
  health_level: string | null;
  health_reasons: string[];
}

export interface SoftwareCurrencyTotals {
  currency: string;
  monthly_recurring: string | number;
  annualized_recurring: string | number;
  one_time: string | number;
  /** Actual usage spend only. Budget is separate and is never added to it. */
  actual_usage: string | number;
  budget: string | number;
  spend_basis: SoftwareSpendBasis | string;
  unused_monthly: string | number;
  omitted_unknown_price_count: number;
  subscription_count: number;
}

export interface SoftwareSummary {
  product_count: number;
  active_product_count: number;
  subscription_count: number;
  open_allocation_count: number;
  by_effective_status: Record<string, number>;
  by_renewal_state: Record<string, number>;
  renewals_due_30_days: number;
  awaiting_confirmation_count: number;
  overdue_count: number;
  critical_count: number;
  warning_count: number;
  by_currency: SoftwareCurrencyTotals[];
}

export interface SoftwareRenewalRow {
  subscription_id: number;
  product_id: number;
  product_name: string;
  vendor_name: string | null;
  plan_name: string;
  currency: string;
  period_cost: Money;
  renewal_date: string | null;
  days_until_renewal: number | null;
  auto_renew: boolean;
  stored_status: string;
  effective_status: string;
  renewal_state: SoftwareRenewalState | string;
}

export interface SoftwareBreakdownRow {
  key: string;
  label: string;
  subscription_count: number;
  monthly_recurring: string | number;
  annualized_recurring: string | number;
  one_time: string | number;
  actual_usage: string | number;
  budget: string | number;
}

export interface SoftwareRenewalExposure {
  window_days: number;
  subscription_count: number;
  committed_period_cost: string | number;
}

export interface SoftwareCurrencyAnalytics {
  currency: string;
  by_vendor: SoftwareBreakdownRow[];
  by_category: SoftwareBreakdownRow[];
  renewal_exposure: SoftwareRenewalExposure[];
}

export interface SoftwareAnalytics {
  by_currency: SoftwareCurrencyAnalytics[];
  monthly_series: { month: string; monthly_recurring: Record<string, string | number> }[];
}
