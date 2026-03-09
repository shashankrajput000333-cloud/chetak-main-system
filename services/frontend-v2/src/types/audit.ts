export interface AuditEntry {
  id: number;
  timestamp: string;
  action: string;
  username: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, unknown>;
  ip_address: string;
}

export interface AuditQuery {
  page?: number;
  page_size?: number;
  action?: string;
  username?: string;
  resource_type?: string;
  search?: string;
  start_date?: string;
  end_date?: string;
}

export interface AuditPage {
  entries: AuditEntry[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ComplianceReport {
  report_id: string;
  generated_at: string;
  period_start: string;
  period_end: string;
  total_orders: number;
  algo_id_coverage: number;
  otr_violations: number;
  kill_switch_events: number;
  summary: string;
}
