export type AppFilter = "all" | "failing" | "routes" | "demo";

export type AppListItem = {
  app: string;
  namespace: string;
  workload_kind?: string | null;
  has_route?: boolean;
  is_demo?: boolean;
  overall_status: string;
  failing_hop?: string | null;
  top_reason?: string | null;
  http_degraded?: boolean;
  agentic_job_status?: string | null;
  recent_change?: boolean;
  rca_pending_count?: number;
  rca_latest_reason?: string | null;
  rca_latest_at?: string | null;
};

export type NamespaceCapacity = {
  node_count?: number;
  allocatable_cpu_cores?: number | null;
  allocatable_mem_bytes?: number | null;
  requested_cpu_cores?: number | null;
  requested_mem_bytes?: number | null;
  cpu_headroom_pct?: number | null;
  mem_headroom_pct?: number | null;
  unschedulable_pods?: number;
  state?: string;
};

export type NamespacePlatform = {
  namespace: string;
  pod_count?: number;
  network_policy_count?: number;
  capacity?: NamespaceCapacity | null;
};

export type AppMetrics = {
  metrics_state?: string;
  pod_count?: number;
  cpu_usage?: string | null;
  cpu_limit?: string | null;
  cpu_pct?: number | null;
  mem_usage?: string | null;
  mem_limit?: string | null;
  mem_pct?: number | null;
};

export type ContainerResources = {
  name: string;
  cpu_usage?: string | null;
  cpu_limit?: string | null;
  cpu_pct?: number | null;
  mem_usage?: string | null;
  mem_limit?: string | null;
  mem_pct?: number | null;
  restarts?: number;
  last_terminated?: string | null;
};

export type PodMetrics = {
  name: string;
  phase?: string;
  ready?: boolean;
  node?: string | null;
  containers?: ContainerResources[];
  metrics_state?: string;
};

export type ResourceRef = {
  kind: string;
  name: string;
  detail?: string | null;
};

export type ResourceGroup = {
  kind: string;
  state?: string;
  items?: ResourceRef[];
  note?: string | null;
};

export type TrafficPosture = {
  state?: string;
  ingress_mode?: string;
  egress_mode?: string;
  note?: string | null;
};

export type EventEntry = {
  reason: string;
  message: string;
  type?: string;
  involved?: string | null;
  timestamp?: string | null;
};

export type AppEnrichment = {
  app_metrics?: AppMetrics | null;
  quota_share?: {
    state?: string;
    quota_name?: string | null;
    cpu_pct?: number | null;
    mem_pct?: number | null;
    cpu_request?: string | null;
    cpu_quota?: string | null;
    mem_request?: string | null;
    mem_quota?: string | null;
    note?: string | null;
  } | null;
  traffic_posture?: TrafficPosture | null;
  pods?: PodMetrics[];
  rollout?: { kind?: string | null; detail?: string | null } | null;
  resources?: ResourceGroup[];
  nodes?: Array<{ name: string; ready?: boolean; issues?: string[] }>;
  nodes_state?: string;
  events?: EventEntry[];
};

export type IngressPlatform = {
  status: string;
  controllers?: number;
  controllers_available?: number;
  router_pods?: number;
  router_pods_ready?: number;
  admitted_routes?: number;
  evidence?: string[];
  likely_cause?: string | null;
  recommended_actions?: string[];
  affected_apps?: number;
  affected_namespaces?: number;
  affected_routes?: number;
  detail?: string | null;
};

export type NamespaceBanner = {
  namespace: string;
  severity?: string;
  title: string;
  detail: string;
  affected_apps?: number;
  affected_app_names?: string[];
};

export type SummaryReport = {
  generated_at: string;
  connection_mode: string;
  apps: AppListItem[];
  summary: Record<string, number>;
  namespace_platform?: NamespacePlatform[];
  cluster_capacity?: NamespaceCapacity | null;
  namespace_banners?: NamespaceBanner[];
  ingress_platform?: IngressPlatform | null;
  _cache?: { cache_hit?: boolean; age_sec?: number };
};

export type ConnectionStatus = {
  mode?: string;
  reachable?: boolean;
  cluster_version?: string;
  watch_namespaces?: string[];
  detail?: string;
};

export type AppDetail = {
  app: string;
  namespace: string;
  overall_status: string;
  workload_kind?: string | null;
  has_route?: boolean;
  hops?: Array<{ id: string; label?: string; status: string; detail?: string }>;
  diagnosis?: {
    root_cause?: string;
    confidence?: number;
    summary?: string;
    failing_hop?: string | null;
    operator_actions?: Array<{ action: string; command: string; reason?: string }>;
  } | null;
  change_context?: { summary_line?: string; change_lines?: string[] } | null;
  agentic_diag?: {
    status?: string;
    job_id?: string;
    findings?: unknown[];
    remediation_plan?: { summary?: string; steps?: unknown[] };
    approval?: { request_id?: string; command?: string };
  } | null;
  enrichment?: AppEnrichment | null;
  investigate_prompt?: string | null;
};

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url} returned ${res.status}`);
  return res.json() as Promise<T>;
}

export async function getInfo() {
  return fetchJson<Record<string, unknown>>("/api/info");
}

export async function getConnection() {
  return fetchJson<ConnectionStatus>("/api/connection/status");
}

export async function getSummaryFlows(opts: {
  namespace?: string;
  filter: AppFilter;
  probe?: boolean;
  refresh?: boolean;
}): Promise<{ data: SummaryReport; ms: number }> {
  const q = new URLSearchParams({ filter: opts.filter, view: "summary" });
  if (opts.namespace) q.set("namespace", opts.namespace);
  // Always send probe so UI checkbox wins over DASHBOARD_PROBE_ROUTES default.
  q.set("probe", opts.probe ? "true" : "false");
  if (opts.refresh) q.set("refresh", "true");
  const t0 = performance.now();
  const data = await fetchJson<SummaryReport>(`/api/apps/flows?${q}`);
  return { data, ms: Math.round(performance.now() - t0) };
}

export async function getAppDetail(opts: {
  app: string;
  namespace?: string;
  filter: AppFilter;
  probe?: boolean;
}): Promise<{ data: AppDetail; ms: number }> {
  const q = new URLSearchParams({ app: opts.app, filter: opts.filter });
  if (opts.namespace) q.set("namespace", opts.namespace);
  q.set("probe", opts.probe ? "true" : "false");
  const t0 = performance.now();
  const data = await fetchJson<AppDetail>(`/api/apps/flows/app?${q}`);
  return { data, ms: Math.round(performance.now() - t0) };
}

export async function runAgentic(opts: {
  app: string;
  namespace?: string;
  filter: AppFilter;
  probe?: boolean;
}) {
  const q = new URLSearchParams({ app: opts.app, filter: opts.filter });
  if (opts.namespace) q.set("namespace", opts.namespace);
  q.set("probe", opts.probe ? "true" : "false");
  const res = await fetch(`/api/apps/agentic/run?${q}`, { method: "POST" });
  if (!res.ok) throw new Error(`agentic/run ${res.status}`);
  return res.json();
}

export async function agenticApproval(jobId: string, decision: "approve" | "reject") {
  const q = new URLSearchParams({ job_id: jobId, decision });
  const res = await fetch(`/api/apps/agentic/approval?${q}`, { method: "POST" });
  if (!res.ok) throw new Error(`agentic/approval ${res.status}`);
  return res.json();
}

export async function getClusterHealth() {
  return fetchJson<{
    summary?: Record<string, number>;
    checks?: Array<{ id?: string; name?: string; status?: string; detail?: string }>;
    cluster_version?: string;
  }>("/api/health?scope=cluster");
}

export async function getRcaStatus() {
  return fetchJson<{ elk_configured?: boolean; index_allowlist?: string[] }>("/api/rca/status");
}

export async function listRcaIncidents(opts: { namespace: string; app?: string }) {
  const q = new URLSearchParams({ namespace: opts.namespace });
  if (opts.app) q.set("app", opts.app);
  return fetchJson<{ incidents: import("./rca/types").RcaIncident[] }>(`/api/rca/incidents?${q}`);
}

export async function runRca(req: import("./rca/types").RcaRunRequest): Promise<{
  data: import("./rca/types").RcaReport;
  ms: number;
}> {
  const t0 = performance.now();
  const res = await fetch("/api/rca/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  const ms = Math.round(performance.now() - t0);
  if (res.ok) {
    return { data: (await res.json()) as import("./rca/types").RcaReport, ms };
  }
  const detail = await res.text();
  throw new Error(`/api/rca/run ${res.status}${detail ? `: ${detail}` : ""}`);
}

export async function getState(threadId: string) {
  return fetchJson<{ messages?: Array<{ role: string; content: string }> }>(
    `/api/state?thread_id=${encodeURIComponent(threadId)}`
  );
}
