export type Role = "admin" | "controller" | "analyst";
export type RiskBand = "low" | "medium" | "high" | "critical";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Leg {
  from: string;
  to: string;
  mode: "air" | "road" | "rail" | "ocean";
  carrier: string;
  distance_km: number;
  planned_hours: number;
  cost_per_kg: number;
  reliability: number;
  planned_departure: string;
  planned_arrival: string;
}

export interface RiskFactor {
  factor: string;
  label: string;
  impact: number;
}

export interface ShipmentListItem {
  id: number;
  tracking_no: string;
  customer: string;
  origin_code: string;
  dest_code: string;
  service_level: "express" | "standard" | "economy";
  commodity: string;
  status: string;
  weight_kg: number;
  value_usd: number;
  promised_eta: string;
  predicted_eta: string | null;
  risk_score: number;
  risk_band: RiskBand;
  mitigated: boolean;
  is_historical: boolean;
  delay_hours: number | null;
}

export interface TrackingEvent {
  id: number;
  ts: string;
  event_type: string;
  hub_code: string | null;
  description: string;
}

export interface ShipmentDetail extends ShipmentListItem {
  cross_border: boolean;
  docs_complete: boolean;
  legs: Leg[];
  current_leg: number;
  planned_departure: string;
  actual_arrival: string | null;
  delay_cause: string | null;
  risk_factors: RiskFactor[];
  cost_usd: number;
  co2e_kg: number;
  created_at: string;
  last_scored_at: string | null;
  events: TrackingEvent[];
  open_case_id: number | null;
  data_label: string;
}

export interface MitigationOption {
  id: string;
  kind: "keep" | "reroute" | "customs_preclear";
  title: string;
  description: string;
  route: string[];
  risk: number;
  eta_hours: number;
  cost_delta_usd: number;
  co2e_delta_kg: number;
  score: number;
  pareto: boolean;
  recommended?: boolean;
}

export interface Case {
  id: number;
  shipment_id: number;
  tracking_no: string;
  lane: string;
  service_level: string;
  status: "open" | "acknowledged" | "mitigating" | "resolved" | "dismissed";
  severity: "low" | "medium" | "high" | "critical";
  root_cause: string;
  risk_score_at_open: number;
  current_risk: number;
  summary: string;
  assignee_id: number | null;
  assignee_name: string | null;
  opened_at: string;
  sla_due_at: string;
  sla_breached: boolean;
  acknowledged_at: string | null;
  resolved_at: string | null;
  resolution_code: string | null;
  resolution_note: string | null;
}

export interface CaseDetail extends Case {
  notes: { id: number; body: string; created_at: string; author_name: string | null }[];
  actions: { id: number; kind: string; title: string; risk_before: number; risk_after: number; applied_at: string }[];
}

export interface Hub {
  code: string;
  name: string;
  city: string;
  country: string;
  region: string;
  kind: "air" | "sea";
  lat: number;
  lon: number;
  congestion: number;
  disruption_severity: number;
}

export interface Lane {
  id: number;
  origin_code: string;
  dest_code: string;
  mode: string;
  distance_km: number;
  transit_hours: number;
  cost_per_kg: number;
  carrier: string;
  reliability: number;
}

export interface Disruption {
  id: number;
  kind: string;
  title: string;
  description: string;
  hub_code: string;
  lat: number;
  lon: number;
  radius_km: number;
  severity: number;
  starts_at: string;
  ends_at: string;
  active: boolean;
  source: "simulated" | "manual";
  affected_hubs: string[];
  affected_shipments: number;
}

export interface Overview {
  sim_now: string;
  active_shipments: number;
  at_risk: number;
  value_at_risk_usd: number;
  open_exceptions: number;
  sla_breached: number;
  on_time_rate_30d: number | null;
  delivered_30d: number;
  co2e_tonnes_30d: number;
  co2e_kg_per_shipment_30d: number | null;
  mitigations_applied: number;
  expected_late_shipments_avoided: number;
  by_status: Record<string, number>;
  by_risk_band: Record<string, number>;
  risk_threshold: number;
  data_label: string;
}

export interface ModelVersion {
  id: number;
  version: string;
  algorithm: string;
  n_train: number;
  n_test: number;
  metrics: Record<string, number>;
  feature_importance: { feature: string; importance: number }[];
  calibration: { bin: string; predicted: number; observed: number; count: number }[];
  is_active: boolean;
  trained_by: string;
  created_at: string;
}

export interface Notification {
  id: number;
  level: "info" | "warning" | "critical";
  title: string;
  body: string;
  link: string | null;
  read: boolean;
  created_at: string;
}

export interface AuditEntry {
  id: number;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  detail: Record<string, unknown>;
  ip: string | null;
  created_at: string;
}

export interface StreamMessage {
  type: string;
  data: Record<string, unknown>;
  emitted_at?: string;
}
