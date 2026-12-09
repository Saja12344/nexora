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
  answer: string;
  evidence: Evidence[];
  grounding: Grounding;
}
