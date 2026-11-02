export type ModuleKey =
  | 'dashboard'
  | 'employees'
  | 'vendors'
  | 'assets'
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
