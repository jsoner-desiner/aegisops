/** Alert entity */
export interface Alert {
  id: number;
  alert_id: string;
  source: string;
  instance_id: string;
  project_space?: string;
  severity: 'P0' | 'P1' | 'P2' | 'P3';
  status: 'open' | 'diagnosing' | 'resolved' | 'escalated';
  raw_payload?: Record<string, unknown>;
  created_at: string;
  resolved_at?: string;
}

/** Diagnosis entity */
export interface Diagnosis {
  id: number;
  alert_id: string;
  error_pattern?: string;
  error_category?: string;
  confidence?: number;
  severity: string;
  root_cause_summary?: string;
  evidence?: unknown[];
  context?: Record<string, unknown>;
  conclusion_json?: Record<string, unknown>;
  report_markdown?: string;
  created_at: string;
}

/** Decision entity */
export interface Decision {
  id: number;
  diagnosis_id: number;
  action: 'rerun' | 'rerun_with_approval' | 'fix_code' | 'investigate' | 'escalate';
  parameters?: Record<string, unknown>;
  adjusted_confidence?: number;
  matched_rule?: string;
  rule_level?: number;
  executed_at?: string;
  executed_by?: string;
  result?: 'success' | 'failed' | 'cancelled' | 'pending' | 'approved' | 'executed';
  result_detail?: Record<string, unknown>;
  created_at: string;
}

/** Dashboard metrics */
export interface DashboardMetrics {
  today: {
    total_alerts: number;
    open_alerts: number;
    resolved_alerts: number;
    auto_rerun_count: number;
    auto_rerun_success: number;
    auto_rerun_rate: number;
  };
  timestamp: string;
}

/** WebSocket alert push */
export interface WebSocketAlert {
  type: 'alert' | 'diagnosis_update' | 'decision_update';
  payload: Alert | Diagnosis | Decision;
  timestamp: string;
}

/** Pagination response */
export interface PaginatedResponse<T> {
  total: number;
  limit: number;
  offset: number;
  items: T[];
}

/** Alias for Alert (used in UI components) */
export type AlertItem = Alert;
