export type MeResponse = {
  user_id: string;
  email: string | null;
  profile: {
    id: string;
    email: string | null;
    full_name: string | null;
    status: "pending" | "active" | "suspended";
    org_id: string | null;
    team_id: string | null;
    role_id: string | null;
    manager_id: string | null;
  } | null;
  role: {
    id: string;
    name: string;
    description: string | null;
    is_system: boolean;
  } | null;
  permissions: string[];
  manager_chain: Array<{
    id: string;
    email: string | null;
    full_name: string | null;
    role_name: string | null;
  }>;
};

export type Decision = {
  id: string;
  org_id: string;
  team_id: string | null;
  title: string;
  description: string | null;
  owner_id: string;
  made_on: string | null;
  status: "active" | "at_risk" | "needs_review" | "reversed";
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

export type Assumption = {
  id: string;
  org_id: string;
  team_id: string | null;
  statement: string;
  owner_id: string;
  evidence_text: string | null;
  evidence_url: string | null;
  confidence: number | null;
  status: "unchecked" | "valid" | "weak" | "failed";
  last_checked_at: string | null;
  next_check_on: string;
  failed_at: string | null;
  failed_reason: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string;
};

export type Task = {
  id: string;
  org_id: string;
  title: string;
  description: string | null;
  type: "check_assumption" | "review_decision" | "replan" | "custom";
  assignee_id: string;
  assigned_by: string | null;
  related_assumption_id: string | null;
  related_decision_id: string | null;
  priority: "low" | "medium" | "high" | "critical";
  status: "todo" | "in_progress" | "done" | "dismissed";
  due_on: string | null;
  created_at: string;
  completed_at: string | null;
};

export type NotificationItem = {
  id: string;
  user_id: string;
  title: string;
  body: string;
  link: string | null;
  read: boolean;
  created_at: string;
};

export type ImpactPayload = {
  assumption: Assumption;
  nodes: Array<{
    id: string;
    type: "assumption" | "decision";
    title: string;
    status: string;
    depth: number;
    owner: string | null;
  }>;
  edges: Array<{
    source: string;
    target: string;
    kind: "supports" | "depends_on";
  }>;
  summary: {
    decisions_affected: number;
    owners_to_notify: number;
    max_depth: number;
  };
};
