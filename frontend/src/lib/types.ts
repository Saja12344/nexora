export type Role = "lead" | "member";
export type TaskStatus = "todo" | "doing" | "done";
export type Category = "identity" | "research" | "writing" | "development" | "testing" | "other";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
  title: string | null;
}

export interface Member {
  id: number;
  name: string;
  email: string;
  title: string | null;
  role: Role;
}

export interface Meta {
  categories: Category[];
  statuses: TaskStatus[];
  members: Member[];
  milestones: { id: number; title: string; due_date: string }[];
  ai: { mode: "live" | "demo"; model: string | null };
}

export interface Task {
  id: number;
  title: string;
  description: string | null;
  category: Category;
  status: TaskStatus;
  assignee_id: number | null;
  assignee: string | null;
  due_date: string | null;
  milestone_id: number | null;
  overdue: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  created_by: string | null;
}

export interface ActivityItem {
  id: number;
  task_id: number;
  task: string | null;
  category: Category | null;
  user: string | null;
  user_id: number | null;
  action: "created" | "assigned" | "status" | "edited";
  from: string | null;
  to: string | null;
  at: string;
}

export interface TaskDetail extends Task {
  activity: ActivityItem[];
}

export interface Counts {
  total: number;
  todo: number;
  doing: number;
  done: number;
  overdue: number;
  done_pct: number;
}

export interface MemberStats extends Counts {
  id: number;
  name: string;
  title: string | null;
  role: Role;
  categories: Category[];
  doing_tasks: Task[];
  done_tasks: Task[];
  todo_tasks: Task[];
}

export interface TeamSummary {
  today: string;
  totals: Counts;
  unassigned: number;
  done_last_7_days: number;
  categories: (Counts & { category: Category })[];
  members: MemberStats[];
  overdue_tasks: Task[];
  unassigned_tasks: Task[];
  activity: ActivityItem[];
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
  limited?: boolean;
  answer: string;
  evidence: Evidence[];
  grounding: Grounding;
  follow_ups?: string[];
}

export type MilestoneStatus = "done" | "on_track" | "at_risk" | "late" | "upcoming";

export interface MilestoneRow {
  id: number;
  title: string;
  description: string | null;
  start_date: string;
  due_date: string;
  days_left: number;
  total: number;
  done: number;
  doing: number;
  remaining: number;
  overdue: number;
  done_pct: number;
  time_pct: number;
  status: MilestoneStatus;
}

export interface Timeline {
  today: string;
  project: {
    name: string;
    goal: string | null;
    start_date: string;
    end_date: string;
    days_total: number;
    days_elapsed: number;
    days_left: number;
    time_pct: number;
    needed_per_week: number;
    on_track: boolean;
    forecast_gap_days: number | null;
  } | null;
  progress: { total: number; done: number; remaining: number; done_pct: number };
  velocity: { window_days: number; done_in_window: number; per_week: number };
  forecast_date: string | null;
  milestones: MilestoneRow[];
  burnup: { date: string; scope: number; done: number }[];
}

export interface Insight {
  id: string;
  kind: string;
  severity: "high" | "medium" | "low";
  href: string | null;
  title: string;
  advice: string;
  facts: Record<string, unknown>;
  fallback?: boolean;
}

export interface InsightsResponse {
  mode: "live" | "demo";
  model: string | null;
  notice: string | null;
  limited?: boolean;
  insights: Insight[];
}

export interface TaskPlan {
  summary: string;
  steps: { title: string; detail: string }[];
  subtasks: { title: string; category: Category }[];
  risks: string[];
  done_when: string[];
  suggested_owner: string | null;
  suggested_owner_id: number | null;
  owner_reason: string;
}

export interface PlanResponse {
  mode: "live" | "demo";
  model: string | null;
  notice: string | null;
  plan: TaskPlan;
}

export interface TaskSuggestion {
  mode: "live" | "demo";
  model: string | null;
  category: Category;
  assignee_id: number | null;
  milestone_id: number | null;
  reason: string;
  notice?: string;
  limited?: boolean;
}

export interface AiStatus {
  mode: "live" | "demo";
  provider: string | null;
  model: string | null;
  reason: string | null;
  usage: {
    user_daily_limit: number | null;
    user_used_today: number;
    user_remaining_today: number | null;
  };
}
