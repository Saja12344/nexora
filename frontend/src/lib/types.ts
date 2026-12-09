export type Role = "admin" | "manager" | "executive";
export type Status = "Exceeded" | "Achieved" | "On Track" | "At Risk" | "Below Target";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  department_id: number | null;
  department: string | null;
}

export interface Meta {
  periods: string[];
  latest_period: string | null;
  departments: { id: number; code: string; name: string; name_ar: string | null }[];
  statuses: Status[];
  thresholds: Record<string, number>;
  scope: string;
  ai: { mode: "live" | "demo"; model: string | null };
}

export interface Summary {
  period: string;
  previous_period: string | null;
  periods: string[];
  empty: boolean;
  total_goals: number;
  goals_by_level: Record<string, number>;
  employees_measured: number;
  overall_achievement: number | null;
  overall_achievement_previous: number | null;
  overall_change_pp: number | null;
  employees_achieved: number;
  employees_exceeded: number;
  employees_below_target: number;
  status_distribution: Record<Status, number>;
  goals_at_risk_count: number;
}

export interface DeptGoal {
  goal_id: number;
  code: string;
  title: string;
  title_ar: string | null;
  achievement: number | null;
  status: Status | null;
  unit: string;
  target: number | null;
  actual: number | null;
}

export interface DepartmentRow {
  department_id: number;
  code: string;
  name: string;
  name_ar: string | null;
  period: string;
  compare_period: string | null;
  score: number | null;
  compare_score: number | null;
  change_pp: number | null;
  status: Status | null;
  employees: number;
  employees_achieved: number;
  achievement_rate: number | null;
  employees_at_risk: number;
  gap_to_target_pp: number | null;
  department_goals: DeptGoal[];
  rank: number;
}

export interface EmployeeRow {
  employee_id: number;
  code: string;
  name: string;
  job_title: string | null;
  department_id: number;
  department: string;
  period: string;
  score: number | null;
  previous_score: number | null;
  change_pp: number | null;
  status: Status | null;
  goals: number;
  goals_met: number;
}

export interface EmployeeGoal {
  goal_id: number;
  code: string;
  title: string;
  title_ar: string | null;
  unit: string;
  weight: number;
  direction: "higher" | "lower";
  target: number | null;
  actual: number | null;
  achievement: number | null;
  status: Status | null;
  gap: number | null;
  parent_goal: string | null;
  history: { period: string; target: number | null; actual: number | null; achievement: number | null }[];
}

export interface EmployeeDetail {
  employee_id: number;
  code: string;
  name: string;
  job_title: string | null;
  department: string;
  period: string;
  score: number | null;
  status: Status | null;
  history: { period: string; score: number | null; status: Status | null }[];
  goals: EmployeeGoal[];
}

export interface RiskGoal {
  goal_id: number;
  code: string;
  title: string;
  title_ar: string | null;
  level: "organization" | "department" | "individual";
  achievement: number | null;
  previous_achievement: number | null;
  status: Status | null;
  reasons: string[];
  employee: string | null;
  employee_id?: number | null;
  department: string | null;
  department_id?: number | null;
  unit?: string;
}

export interface Mover {
  employee_id: number;
  name: string;
  department: string;
  score: number | null;
  previous_score: number | null;
  change_pp: number | null;
  status: Status | null;
}

export interface Anomaly {
  employee_id: number;
  name: string;
  department: string;
  score: number;
  previous_score: number;
  change_pp: number;
  z_score: number;
  direction: "spike" | "drop";
}

export interface Trends {
  periods: string[];
  departments: string[];
  series: Record<string, number | string | null>[];
}

export interface Dashboard {
  empty: boolean;
  summary: Summary;
  departments: DepartmentRow[];
  trends: Trends;
  at_risk_goals: RiskGoal[];
  at_risk_total: number;
  movers: { period: string; previous_period: string | null; improved: Mover[]; declined: Mover[] };
  anomalies: Anomaly[];
}

export interface AlignNode {
  goal_id: number;
  code: string;
  title: string;
  title_ar: string | null;
  level: string;
  unit: string;
  weight: number;
  department: string | null;
  owner: string | null;
  achievement: number | null;
  status: Status | null;
  children: AlignNode[];
}

export interface Dependency {
  goal_id: number;
  goal: string;
  goal_code: string;
  goal_department: string | null;
  depends_on_goal_id: number;
  depends_on: string;
  depends_on_code: string;
  depends_on_department: string | null;
  note: string | null;
  upstream_achievement: number | null;
  upstream_status: Status | null;
  goal_achievement: number | null;
  risk: boolean;
}

export interface Alignment {
  period: string;
  tree: AlignNode[];
  unaligned_goals: { goal_id: number; code: string; title: string; level: string; department: string | null; owner: string | null; achievement: number | null; status: Status | null }[];
  department_goals_without_contributors: { goal_id: number; code: string; title: string; department: string | null }[];
  department_goals_behind: { goal_id: number; code: string; title: string; department: string | null; achievement: number | null; status: Status | null }[];
  dependencies: Dependency[];
  alignment_rate: number | null;
}

export interface Grounding {
  numbers_checked: number;
  numbers_verified: number;
  unverified: string[];
  grounded: boolean;
}

export interface Evidence {
  tool: string;
  input: Record<string, unknown>;
  error: boolean;
  result: unknown;
}

export interface AiAnswer {
  mode: "live" | "demo";
  model: string | null;
  notice?: string;
  answer: string;
  evidence: Evidence[];
  grounding: Grounding;
}

export interface Insight {
  title: string;
  detail: string;
  evidence: string;
  severity: "positive" | "neutral" | "attention" | "critical";
}

export interface Recommendation {
  action: string;
  rationale: string;
  owner: string;
  priority: "high" | "medium" | "low";
}

export interface ReportPayload {
  id: number;
  created_at: string;
  period: string;
  lang: "en" | "ar";
  scope: string;
  ai_mode: "live" | "demo";
  metrics: {
    scope: string;
    period: string;
    summary: Summary;
    departments: DepartmentRow[];
    achievers: { name: string; department: string; score: number; status: Status }[];
    movers: Dashboard["movers"];
    at_risk_goals: RiskGoal[];
    anomalies: Anomaly[];
    gaps: { goals: { title: string; title_ar?: string | null; employee: string; department: string; target: number; actual: number; unit: string; achievement: number; shortfall: number }[]; departments: { name: string; score: number; gap_to_target_pp: number }[] };
    alignment: { alignment_rate: number | null; unaligned_count: number; dependencies: Dependency[] };
  };
  ai: {
    mode: "live" | "demo";
    model: string | null;
    notice?: string;
    executive_summary: string;
    insights: Insight[];
    recommendations: Recommendation[];
    data_limitations: string[];
    grounding: Grounding;
  };
}

export interface ReportListItem {
  id: number;
  created_at: string;
  period: string;
  lang: string;
  scope: string;
  ai_mode: string;
}

export interface ImportIssue {
  row: number | null;
  field: string;
  column?: string | null;
  severity: "error" | "warning";
  code: string;
  message: string;
}

export interface ImportPreview {
  token: string;
  filename: string;
  columns: string[];
  mapping: Record<string, string | null>;
  fields: { key: string; label: string; required: boolean }[];
  raw_preview: Record<string, string>[];
  preview: (Record<string, unknown> & { row: number; valid: boolean; action: string })[];
  issues: ImportIssue[];
  issues_truncated: boolean;
  summary: {
    total_rows: number;
    valid_rows: number;
    invalid_rows: number;
    errors: number;
    warnings: number;
    will_create: number;
    will_update: number;
    periods: string[];
    employees: number;
    duplicates: number;
    missing_values: number;
  };
}
