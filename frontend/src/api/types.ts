/**
 * TypeScript interfaces matching docs/API.md and backend/app/schemas/api.py.
 */

export type Role = 'admin' | 'operator' | 'viewer';
export type InspectResult = 'PASS' | 'FAIL';
export type ModelFormat = 'builtin' | 'onnx' | 'pt';

export const DEFECT_CLASSES = [
  'surface_scratch',
  'crack',
  'deformation',
  'dimension_incorrect',
  'coating_defect',
  'missing_component',
  'incorrect_assembly',
  'contamination',
  'manufacturing_irregularity',
] as const;

export type DefectClass = (typeof DEFECT_CLASSES)[number];

// ---- auth ----
export interface TokenResponse {
  access_token: string;
  token_type: string;
  username: string;
  role: Role;
}

export interface UserOut {
  id: number;
  username: string;
  email: string;
  role: Role;
  is_active: boolean;
  created_at: string;
}

// ---- pagination ----
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

// ---- products ----
export interface ProductType {
  id: number;
  code: string;
  name: string;
  description: string;
  shape: 'circular' | 'rectangular';
  px_per_mm: number;
  expected_diameter_mm: number | null;
  expected_width_mm: number | null;
  expected_height_mm: number | null;
  diameter_tolerance_mm: number;
  width_tolerance_mm: number;
  height_tolerance_mm: number;
  expected_holes: number;
  painted: boolean;
  max_defects: number;
  min_confidence: number;
  critical_defect_classes: string[];
  created_at: string;
}

export interface ProductTypeInput {
  code: string;
  name: string;
  description: string;
  shape: 'circular' | 'rectangular';
  px_per_mm: number;
  expected_diameter_mm: number | null;
  expected_width_mm: number | null;
  expected_height_mm: number | null;
  diameter_tolerance_mm: number;
  width_tolerance_mm: number;
  height_tolerance_mm: number;
  expected_holes: number;
  painted: boolean;
  max_defects: number;
  min_confidence: number;
  critical_defect_classes: string[];
}

export interface Product {
  id: number;
  serial_number: string;
  batch_number: string;
  product_type_id: number;
  product_type_code: string;
  created_at: string;
}

export interface ProductInput {
  serial_number: string;
  batch_number: string;
  product_type_code: string;
}

// ---- inspections ----
export interface Defect {
  defect_class: string;
  confidence: number;
  severity: string;
  bbox: number[];
  engine: string;
  is_demo: boolean;
  detail: Record<string, unknown>;
}

export interface Detection {
  class_name: string;
  confidence: number;
  bbox: number[];
  severity: string;
  engine: string;
  is_demo: boolean;
  metadata: Record<string, unknown>;
}

export interface Timings {
  validate_ms: number;
  preprocess_ms: number;
  localize_ms: number;
  inference_ms: number;
}

export interface Measurements {
  width_mm?: number;
  height_mm?: number;
  rotation_deg?: number;
  px_per_mm?: number;
  within_tolerance?: boolean;
  expected?: {
    expected_diameter_mm?: number | null;
    expected_width_mm?: number | null;
    expected_height_mm?: number | null;
  };
}

export interface DecisionInfo {
  result?: string;
  reasons?: string[];
  failed_rules?: string[];
  detections_kept?: Detection[];
  detections_dropped?: number;
  stats?: Record<string, unknown>;
}

export interface InspectionMetadata {
  timings_ms?: Timings;
  measurements?: Measurements;
  decision?: DecisionInfo;
  localization?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface InspectionEvent {
  inspection_uid: string;
  product_type_code: string;
  frame_id: string;
  inspected_at: string;
  result: InspectResult;
  processing_duration_ms: number;
  inference_ms: number;
  defect_count: number;
  model_name: string;
  model_version: string;
  engine: string;
  is_demo: boolean;
  image_path: string;
  annotated_path: string;
  metadata_json?: InspectionMetadata;
  defects: Defect[];
  /* present on live / decision-augmented events */
  reasons?: string[];
  failed_rules?: string[];
  measurements?: Measurements;
  timings_ms?: Timings;
  detections?: Detection[];
  simulated?: boolean;
}

export interface InspectionsQuery {
  page?: number;
  page_size?: number;
  result?: 'PASS' | 'FAIL' | 'all';
  product_type?: string;
  defect_class?: string;
  line_code?: string;
  hours?: number;
}

export interface InspectionImageResult {
  inspection: InspectionEvent;
  decision: DecisionInfo;
}

export interface VideoInspectionSummary {
  total_frames_in_video: number;
  inspected: number;
  passed: number;
  failed: number;
  inspections: InspectionEvent[];
}

// ---- dashboard ----
export interface LineSummary {
  code: string;
  name: string;
  status: string;
  total: number;
  pass_rate: number | null;
}

export interface RecentInspection {
  inspection_uid: string;
  result: InspectResult;
  product_type_code: string;
  defect_count: number;
  inspected_at: string;
  annotated_path: string;
  engine: string;
}

export interface DashboardOverview {
  total_inspections: number;
  passed: number;
  failed: number;
  defect_rate: number;
  pass_rate: number;
  live_fps: number | null;
  avg_inference_ms: number | null;
  avg_processing_ms: number | null;
  system_uptime_s: number;
  lines: LineSummary[];
  recent: RecentInspection[];
}

// ---- analytics ----
export interface DefectDistItem {
  defect_class: string;
  count: number;
  severity_counts: Record<string, number>;
}

export interface ByLineItem {
  line: string;
  defects: Record<string, number>;
}

export interface VolumeItem {
  date: string;
  total: number;
  passed: number;
}

export interface HourlyItem {
  hour: string;
  total: number;
  failed: number;
  avg_inference_ms: number;
}

export interface AnalyticsDefects {
  distribution: DefectDistItem[];
  by_line: ByLineItem[];
  volume: VolumeItem[];
  hourly: HourlyItem[];
}

export interface AnalyticsSummary {
  days: number;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  avg_processing_ms: number;
  avg_inference_ms: number;
  defect_distribution: DefectDistItem[];
  by_line: ByLineItem[];
}

// ---- AI models ----
export interface AIModel {
  id: number;
  name: string;
  version: string;
  format: ModelFormat;
  path: string;
  input_size: number;
  class_names: string[];
  confidence_threshold: number;
  iou_threshold: number;
  notes: string;
  status: string;
  is_demo: boolean;
  metrics: Record<string, unknown>;
  created_at: string;
  availability: { available: boolean; reason?: string };
}

export interface BackendAvailability {
  available: boolean;
  reason?: string;
  cpp_core?: boolean;
  note?: string;
  providers?: string[];
  cuda?: boolean;
  format?: string;
  engine?: string;
}

export interface ModelsResponse {
  models: AIModel[];
  backends: Record<string, BackendAvailability>;
}

export interface AIModelInput {
  name: string;
  version: string;
  format: ModelFormat;
  path: string;
  input_size: number;
  class_names: string[];
  confidence_threshold: number;
  iou_threshold: number;
  notes: string;
}

// ---- settings ----
export interface SettingItem {
  key: string;
  value: unknown;
  category: string;
  description: string;
  updated_at?: string;
}

export interface SettingsResponse {
  groups: Record<string, SettingItem[]>;
}

// ---- lines / industrial integration ----
export interface BeltSlot {
  slot: number;
  product_uid: string | null;
  type: string | null;
  result: string | null;
  rejected: boolean;
}

export interface PlcCounters {
  passed: number;
  failed: number;
  rejected: number;
  invalid_events: number;
  cycles: number;
}

export interface PlcRejector {
  armed: boolean;
  actuations: number;
  last: unknown;
}

export interface PlcTags {
  belt_running: boolean;
  rejector_armed: boolean;
  estop: boolean;
}

export interface PlcState {
  embedded?: boolean;
  running?: boolean;
  line_id?: string;
  mode?: string;
  counters?: Partial<PlcCounters>;
  rejector?: Partial<PlcRejector>;
  belt?: BeltSlot[];
  tags?: Partial<PlcTags>;
  last_events?: Record<string, unknown>[];
}

export interface MqttState {
  mode: string;
  connected: boolean;
  host: string | null;
  port: number | null;
  prefix: string;
}

export interface LineStatus {
  code: string;
  name: string;
  location?: string;
  status: string;
  camera_code: string;
  camera_online: boolean;
  throughput_last_hour: number;
  pass_rate_last_hour: number | null;
  plc: PlcState;
  mqtt: MqttState;
}

export interface SimulatorStatus {
  camera: {
    type: string;
    product_type_code: string;
    scenario_count: number;
    frames_served: number;
  };
  worker: {
    processed: number;
    dropped: number;
    queued: number;
  };
  mqtt: MqttState;
  plc: PlcState;
}

// ---- camera ----
export interface CameraStatus {
  type: string;
  product_type_code: string;
  scenario_count: number;
  frames_served: number;
}

export interface InspectFrameAck {
  frame_id: string;
  queued: boolean;
  frame_number: number;
  defect_plan: string[];
}

// ---- misc ----
export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  uptime_s: number;
  worker?: { processed: number; dropped: number; queued: number };
  plc?: PlcState;
  mqtt?: MqttState | null;
}

export interface SystemInfo {
  boot_time: number;
  detector_backends: Record<string, BackendAvailability>;
  worker?: { processed: number; dropped: number; queued: number };
}

export type ReportFormat = 'pdf' | 'csv';
