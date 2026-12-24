// vep_core.views çıktılarının tipleri (Python tarafı: src/vep_core/views.py)

export type Status = 'pass' | 'info' | 'warn' | 'fail' | 'not_applicable' | 'not_evaluated';
export type Basis = 'fs_rule' | 'design_target' | 'literature' | 'rule_of_thumb' | 'consistency';
export type Source = 'measured' | 'calculated' | 'estimated' | 'design_target' | 'imported' | 'placeholder';
export type Validation = 'unverified' | 'reference_verified' | 'independent_software_verified' | 'experimentally_verified';
export type Units = 'fs_engineering' | 'si';

export interface Summary {
  id: string;
  name: string;
  vehicle: Record<string, unknown>;
  revision: number;
  scenarios: { id: string; name: string }[];
  parameters: number;
  assets: string[];
  unmapped_raw: number;
}

export interface ParamRow {
  id: string;
  group: string;
  group_name: string;
  name: string;
  description: string;
  kind: 'scalar' | 'vector3' | 'choice' | 'asset';
  dimension: string;
  si_value: number | number[] | string | null;
  si_unit: string;
  /** Girilmemiş parametrede null (missing: true). */
  source: Source | null;
  validation: Validation | null;
  revision: number | null;
  note: string;
  choices: string[];
  missing?: boolean;
  /** Bu parametreyi girdi olarak kullanan modüller. */
  used_by?: string[];
  /** Parametrenin gate'i (ortam sabitleri ve test koşullarında null) ve kilitli olup olmadığı. */
  gate?: string | null;
  gate_locked?: boolean;
  display_value?: number | number[] | null;
  display_unit?: string;
  unit_label?: string;
  display_min?: number | null;
  display_max?: number | null;
  overridden?: boolean;
  base_display_value?: number | number[] | string | null;
}

export interface Diagnostic {
  code: string;
  severity: 'info' | 'warning' | 'error';
  message: string;
}

export interface OutputRow {
  id: string;
  description: string;
  si_value: number | null;
  display_value: number | null;
  display_unit: string;
  unit_label: string;
}

export interface ModuleView {
  module_id: string;
  version: string;
  title: string;
  description: string;
  method: string;
  status: 'success' | 'warning' | 'failed' | 'blocked';
  validation: Validation;
  evidence: string[];
  outputs: OutputRow[];
  diagnostics: Diagnostic[];
  assumptions: string[];
  equations: { id: string; latex: string; description: string; references: string[] }[];
  references: string[];
  input_sources: Record<string, number>;
  placeholder_inputs?: string[];
  duration_ms: number;
  error: string | null;
}

export interface AnalysisView {
  analysis_id: string;
  status: string;
  created_at: string;
  parameter_set_hash: string;
  modules: ModuleView[];
}

export interface BoundResult {
  op: string;
  limit: number | null;
  limit_source: string;
  severity: Status;
  holds: boolean;
  margin: number | null;
  display_limit: number | null;
  display_margin: number | null;
}

export interface RequirementResult {
  id: string;
  version: string;
  gate: string;
  department: string;
  title: string;
  basis: Basis;
  status: Status;
  value: number | null;
  dimension: string;
  display_value: number | null;
  unit_label: string;
  bounds: BoundResult[];
  message: string;
  levers: string[];
  related_gates: string[];
  references: string[];
  missing: string[];
  provisional?: string[];
}

export interface RequirementReport {
  analysis_id: string;
  project_revision: number;
  parameter_set_hash: string;
  counts: Record<Status, number>;
  results: RequirementResult[];
}

export interface RevisionChange {
  id: string;
  name: string;
  before: ParamRow | null;
  after: ParamRow | null;
}

export interface RevisionRow {
  number: number;
  timestamp: string;
  author: string;
  reason: string;
  scope: string;
  count: number;
  changes: RevisionChange[];
  lock_changes?: { gate: string; name: string; locked: boolean }[];
}

export interface Pose {
  z_mm: number;
  lower_ball_joint: number[];
  upper_ball_joint: number[];
  tie_rod_outer: number[];
  pushrod_outer: number[];
  wheel_center: number[];
  spin_axis: number[];
  toe: number;
  camber: number;
  /** Rocker varsa (K-021): rocker'la dönen noktalar, yay-damper boyu (m) ve hareket oranı. */
  pushrod_inner?: number[];
  damper_rocker?: number[];
  damper_length?: number;
  rocker_angle?: number;
  motion_ratio?: number | null;
}

export interface RockerInfo {
  points: Record<string, number[] | null>;
  param_ids: Record<string, string>;
  provisional: string[];
  error?: string;
  /** Statik: yay-damper kuvveti / pushrod kuvveti. */
  force_ratio?: number;
  damper_length_static?: number;
}

/** Bir köşe (sol): sert noktalar ve tekerlek yolunda mekanizma; taşıt koordinatları (x ileri, y sola, z yukarı), m. */
export interface AxlePoses {
  points: Record<string, number[] | null>;
  param_ids: Record<string, string>;
  provisional: string[];
  error?: string;
  poses: Pose[];
  wheel_radius?: number;
  track?: number;
  static_camber?: number;
  /** Statik konumda bağlantı yükleri (N; + çekme, − basma). Yoksa hesaplanamadı. */
  loads?: LinkLoads | null;
  rocker?: RockerInfo;
  /** K-022: pushrod dış ucunun bağlı olduğu parça; assumed ise girilmedi, upright kabul edildi. */
  pushrod_mount?: string;
  pushrod_mount_assumed?: boolean;
  loads_error?: string;
}

export interface LinkLoads {
  cases: { id: string; name: string }[];
  members: { id: string; name: string }[];
  forces: Record<string, Record<string, number>>;
  provisional: string[];
}

export interface Poses {
  z_mm: number[];
  wheelbase: number | null;
  front: AxlePoses;
  rear: AxlePoses;
  overrides: string[];
  loads_note?: string;
}

export interface GateRow {
  id: string;
  dept: string;
  name: string;
  full: string;
  why: string;
  req: string[];
  locked: boolean;
  available: boolean;
  can_lock: boolean;
  blocked_reason: string | null;
  warnings: number;
  counts: Record<Status, number>;
  blockers: string[];
  requirements: string[];
  params: string[];
  missing_params: string[];
  /** Kilitliyse: açılırsa onunla açılacak gate'ler. */
  cascade: string[];
  /** Kilitli ama kuralı şu an karşılamıyor. */
  stale: boolean;
}

export interface GatesView {
  scenario: string;
  departments: { id: string; name: string }[];
  locked: string[];
  gates: GateRow[];
  analysis_id: string;
}

export interface Evaluation {
  analysis: AnalysisView;
  requirements: RequirementReport;
}

export interface Snapshot extends Evaluation {
  schema: string;
  created_at: string;
  platform_version: string;
  units: Units;
  scenario: string;
  summary: Summary;
  parameters: ParamRow[];
  revisions: RevisionRow[];
  scenarios: ScenarioRow[];
  comparison: Comparison;
  advice?: Record<string, Advice>;
  sweeps?: Record<string, Sweep>;
  derived?: Derived;
  curves?: Curves;
  gates?: GatesView;
  poses?: Poses;
  /** Mekanizma görünümleri ve varsayılan tekerlek yolu süpürmesi (K-023). */
  mechanism?: Record<string, MechView>;
  mechanism_sweeps?: Record<string, MechSweep>;
  mechanism_loads?: Record<string, Record<string, MechLoads>>;
  /** Önizleme: yer tutucu sertlikli taslak ve yük durumlarında esneklik sonuçları (K-025). */
  mechanism_compliance?: Record<string, { mechanism: Mechanism; results: Record<string, MechCompliance> }>;
  /** Bknz dizini (K-026). */
  xref?: Xref;
}

export type XrefKind = 'param' | 'output' | 'module' | 'req' | 'gate' | 'mech';
export interface XrefNode {
  kind: XrefKind;
  key: string;
  title: string;
  sub: string;
  page: string;
  q: Record<string, string>;
  facts?: string[];
  rel: { label: string; ids: string[] }[];
}
export interface Xref {
  schema: string;
  kinds: Record<XrefKind, string>;
  nodes: Record<string, XrefNode>;
}

export interface PendingChange {
  id: string;
  name: string;
  value: number | number[] | string;
  unit: string;
  unit_label: string;
  source: Source;
  note: string;
  previous: number | number[] | string | null;
  remove?: boolean;
}

export interface DerivedRow {
  param_id: string;
  name: string;
  from_output: string;
  computed: number;
  current: number | null;
  unit: string;
  unit_label: string;
  differs: boolean;
  delta: number | null;
  source: Source | null;
  module_version?: string;
  provisional?: string[];
}

export interface Derived {
  available: boolean;
  note?: string;
  module_version?: string;
  analysis_id?: string;
  rows: DerivedRow[];
  notes?: string[];
}

export interface AxleCurves {
  toe?: (number | null)[];
  camber?: (number | null)[];
  roll_outer_camber?: (number | null)[];
  roll_inner_camber?: (number | null)[];
  /** Rocker geometrisinden hareket oranı (yay / teker), bump_z_mm üzerinde; rocker yoksa null. */
  motion_ratio?: (number | null)[] | null;
  motion_ratio_error?: string | null;
  motion_ratio_provisional?: string[];
  provisional?: string[];
  error?: string;
}

export interface Curves {
  bump_z_mm: number[];
  roll_deg: number[];
  front: AxleCurves;
  rear: AxleCurves;
}

export interface ScenarioRow {
  id: string;
  name: string;
  description: string;
  overrides: number;
  override_ids: string[];
}

export interface Comparison {
  scenarios: {
    id: string;
    name: string;
    overrides: number;
    analysis_status: string;
    analysis_id: string;
    parameter_set_hash: string;
    counts: Record<Status, number>;
  }[];
  parameters: {
    id: string;
    name: string;
    group_name: string;
    unit_label: string;
    values: { display_value: number | number[] | string | null; source: Source | null; overridden: boolean }[];
  }[];
  requirements: {
    id: string;
    gate: string;
    title: string;
    basis: Basis;
    unit_label: string;
    status_differs: boolean;
    value_differs: boolean;
    cells: { status: Status; display_value: number | null }[];
  }[];
  outputs: {
    id: string;
    module_id: string;
    description: string;
    unit_label: string;
    differs: boolean;
    values: (number | null)[];
  }[];
}

export interface SideEffect {
  id: string;
  gate: string;
  title: string;
  from: Status;
  to: Status;
}

export interface Suggestion {
  param_id: string;
  name: string;
  unit: string;
  unit_label: string;
  found: boolean;
  note?: string;
  current?: number;
  search_range?: [number, number];
  proposed?: number;
  requirement_value?: number | null;
  requirement_unit?: string;
  side_effects?: { worse: SideEffect[]; better: SideEffect[] };
  counts?: Record<Status, number>;
  source_hint?: Source;
}

export interface Advice {
  requirement: { id: string; title: string; gate: string; status: Status; message: string };
  scenario: string;
  suggestions: Suggestion[];
  note?: string;
  evaluations?: number;
}

export interface Sweep {
  param_id: string;
  name: string;
  unit_label: string;
  current: number;
  xs: number[];
  rows: {
    id: string;
    gate: string;
    title: string;
    basis: Basis;
    current: Status;
    statuses: Status[];
    values: (number | null)[];
    unit_label: string;
    varies: boolean;
  }[];
  no_fail: [number, number, number, number][];
  all_pass: [number, number, number, number][];
  counts: Record<Status, number>[];
  evaluations: number;
}

// ---------------------------------------------------------------- mekanizma (K-023)
export type JointType = 'spherical' | 'revolute' | 'universal' | 'cylindrical' | 'translational' | 'fixed' | 'link';

export interface MechPoint {
  id: string;
  name: string;
  param?: string | null;
  xyz?: number[] | null;
  offset_from?: string | null;
  offset?: number[] | null;
  wheel?: string | null;
  note?: string;
}
export interface MechPart {
  id: string;
  name: string;
  ground?: boolean;
}
export interface MechJoint {
  id: string;
  name: string;
  type: JointType;
  part_i: string;
  part_j: string;
  point: string;
  point_j?: string | null;
  axis?: [string, string] | null;
  axis_j?: [string, string] | null;
  stiffness?: Stiffness | null;
}
export interface MechDriver {
  id: string;
  name: string;
  kind: 'point_coord' | 'joint_slide';
  part?: string | null;
  point?: string | null;
  axis?: 'x' | 'y' | 'z';
  joint?: string | null;
  start: number;
  stop: number;
  step: number;
}
export interface MechMeasure {
  id: string;
  name: string;
  kind: 'distance' | 'position';
  part_i: string;
  point_i: string;
  part_j?: string | null;
  point_j?: string | null;
}
export interface Mechanism {
  schema: string;
  id: string;
  name: string;
  description: string;
  points: MechPoint[];
  parts: MechPart[];
  joints: MechJoint[];
  drivers: MechDriver[];
  wheel: { part: string; center: string; spin_axis_point: string } | null;
  measures: MechMeasure[];
  springs?: { id: string; name: string; part_i: string; point_i: string; part_j: string; point_j: string; stiffness?: Stiffness | null }[];
}
export interface MechAnalysis {
  bodies: number;
  equations: number;
  gruebler: number;
  rank: number;
  dof: number;
  redundant: number;
  drivers: number;
  messages: string[];
}
export interface MechState {
  points: Record<string, Record<string, number[]>>;
  measures: Record<string, number | number[]>;
  wheel?: { center: number[]; spin_axis: number[]; toe: number; camber: number };
}
export interface MechView {
  axle: 'front' | 'rear';
  mechanism: Mechanism;
  stored: boolean;
  draft: boolean;
  template: Mechanism;
  joint_types: { id: JointType; name: string; equations: number }[];
  hardpoint_params: string[];
  errors: string[];
  /** Kayıtlı tanımın güncel şablondan farkları (K-026). */
  drift?: string[];
  analysis: MechAnalysis | null;
  coords: Record<string, number[]>;
  point_info: Record<string, { source: string; param?: string; missing?: boolean; provisional?: boolean }>;
  static: MechState | null;
}
export interface MechPose extends MechState {
  value: number;
  rates: Record<string, number | null>;
}
export interface MechSweep {
  driver: string;
  values: number[];
  fixed: Record<string, number>;
  poses: (MechPose | null)[];
  reference: {
    toe: (number | null)[];
    camber: (number | null)[];
    damper_length: (number | null)[];
    max_diff: Record<string, number | null>;
  } | null;
}

export interface MechLoads {
  case: string;
  case_name: string;
  contact_force: number[];
  wheel_travel: number;
  joints: {
    id: string;
    name: string;
    type: JointType;
    part_i: string;
    part_j: string;
    force: number[];
    moment: number[];
    force_magnitude: number;
    axial?: number;
  }[];
  springs: { id: string; name: string; axial: number; length: number }[];
  drivers: { id: string; name: string; force: number }[];
  residual: number;
  redundant: number;
  messages: string[];
  reference: { name: string; mechanism: number | null; builtin: number | null; diff: number | null }[] | null;
}

export interface Stiffness {
  radial?: number | null;
  axial?: number | null;
  conical?: number | null;
  torsional?: number | null;
  source: Source;
  note?: string;
  /** Eksenel sertliğin her analizde alındığı VEP çıktısı (K-026). */
  axial_ref?: string | null;
}

export interface MechCompliance {
  case: string;
  case_name: string;
  contact_force: number[];
  stiffness: ({ id: string; name: string; kind: 'joint' | 'spring'; type: string } & Stiffness)[];
  placeholder: boolean;
  wheel_delta: { toe?: number; camber?: number; center?: number[] };
  elements: {
    id: string;
    name: string;
    kind: 'bushing' | 'link' | 'spring';
    axial?: number;
    deflection: number | number[];
    deflection_magnitude?: number;
    force_magnitude?: number;
    moment_magnitude?: number;
    rotation?: number[];
  }[];
  reactions: { id: string; name: string; force_magnitude: number }[];
  drivers: { id: string; name: string; force: number }[];
  iterations: number;
  residual: number;
  messages: string[];
}
