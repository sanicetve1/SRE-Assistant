export type RcaKubeReason =
  | "oom_killed"
  | "crash"
  | "probe_kill"
  | "evicted"
  | "rollout"
  | "deleted"
  | "unknown";

export type RcaEvidenceLine = {
  ts: string;
  pod?: string | null;
  message: string;
  matched_span?: string | null;
  source?: string | null;
  pattern_id?: string | null;
};

export type RcaMatch = {
  id: string;
  title: string;
  severity: "critical" | "high" | "medium" | "low";
  count: number;
  first_ts?: string | null;
  last_ts?: string | null;
  evidence: RcaEvidenceLine[];
};

export type RcaStep = {
  tool: string;
  observation: string;
};

export type RcaReport = {
  report_id?: string;
  incident_id?: string | null;
  verdict: string;
  conclusion?: {
    status?: "supported" | "suspected" | "inconclusive";
    kube_failure?: string | null;
    primary_finding?: string | null;
    summary?: string;
    limitations?: string[];
  };
  kube_reason?: RcaKubeReason | null;
  kube_facts?: {
    app?: string;
    namespace?: string;
    old_pod?: string | null;
    new_pod?: string | null;
    occurred_at?: string | null;
    classification?: string | null;
  } | null;
  window?: { from: string; to: string };
  elk?: { index: string; hit_count: number; error?: string | null };
  matches: RcaMatch[];
  other_errors: RcaEvidenceLine[];
  steps: RcaStep[];
  kibana_url?: string | null;
};

export type RcaIncident = {
  event_key: string;
  namespace: string;
  app: string;
  classification: string;
  kube_reason: string;
  rca_worthy: number;
  old_pod?: string | null;
  new_pod?: string | null;
  occurred_at: string;
};

export type RcaRunRequest = {
  incident_id?: string;
  app?: string;
  namespace?: string;
  index?: string;
  from?: string;
  to?: string;
  pod?: string;
};
