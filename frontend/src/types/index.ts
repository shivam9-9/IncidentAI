// ── Core domain ──────────────────────────────────────────────────────────────

export type UserRole = 'ADMIN' | 'ENGINEER' | 'VIEWER';
export type TenantRole = 'TENANT_ADMIN' | 'INCIDENT_MANAGER' | 'INVESTIGATOR' | 'APPROVER' | 'VIEWER';
export type IncidentSeverity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
export type IncidentStatus = 'OPEN' | 'INVESTIGATING' | 'MITIGATED' | 'RESOLVED' | 'CLOSED';
export type LogLevel = 'TRACE' | 'DEBUG' | 'INFO' | 'WARN' | 'ERROR' | 'FATAL';
export type InvestigationStatus = 'PENDING' | 'RUNNING' | 'AWAITING_APPROVAL' | 'COMPLETED' | 'FAILED' | 'CANCELLED';
export type RecommendationPriority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
export type MetricType = 'CPU_USAGE' | 'MEMORY_USAGE' | 'RESPONSE_TIME' | 'ERROR_RATE' | 'THROUGHPUT';
export type LogFormat = 'JSON' | 'SPRING_BOOT' | 'NGINX' | 'PLAIN' | 'AUTO';

export interface User {
  id: string;
  email: string;
  role: UserRole;
  createdAt: string;
  firstName?: string;
  lastName?: string;
  active?: boolean;
}

export interface Incident {
  id: string;
  title: string;
  description: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  createdAt: string;
  updatedAt: string;
  assignedTo?: string;
  tags?: string[];
}

export interface Investigation {
  id: string;
  incidentId: string;
  status: InvestigationStatus;
  startedAt: string;
  completedAt?: string;
}

export interface AgentFinding {
  id: string;
  investigationId: string;
  agentName: string;
  confidenceScore: number;
  finding: string;
  createdAt: string;
}

export interface Recommendation {
  id: string;
  investigationId: string;
  priority: RecommendationPriority;
  recommendation: string;
  confidenceScore: number;
}

export interface RcaReport {
  id: string;
  investigationId: string;
  summary: string;
  rootCause: string;
  impact: string;
  recommendations: string;
  generatedAt: string;
}

// ── Log + Metric ──────────────────────────────────────────────────────────────

export interface LogEntry {
  id: string;
  timestamp: string;
  serviceName: string;
  level: LogLevel;
  message: string;
  traceId?: string;
  requestId?: string;
  format?: LogFormat;
  rawLine?: string;
  sourceIp?: string;
  httpMethod?: string;
  httpPath?: string;
  httpStatus?: number;
  responseTimeMs?: number;
}

export interface Metric {
  id: string;
  serviceName: string;
  metricType: MetricType | string;
  value: number;
  unit?: string;
  timestamp: string;
}

export interface MetricSummary {
  serviceName: string;
  metricType: MetricType | string;
  unit: string;
  current: number;
  min: number;
  max: number;
  avg: number;
  dataPoints: number;
  lastUpdated: string;
  trendPercent: number | null;
}

export interface MetricTimePoint { timestamp: string; value: number; }
export interface MetricTimeSeriesResponse {
  serviceName: string;
  metricType: MetricType | string;
  unit: string;
  points: MetricTimePoint[];
}

export interface MetricTypeInfo {
  type: MetricType | string;
  label: string;
  unit: string;
  description: string;
}

export interface MetricSeedResult {
  serviceName: string;
  hoursGenerated: number;
  intervalMinutes: number;
  pointsPerMetric: number;
  totalPointsIngested: number;
}

// ── Pagination ────────────────────────────────────────────────────────────────

export interface PageResponse<T> {
  content: T[];
  page: number;
  size: number;
  totalElements: number;
  totalPages: number;
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export interface AuthResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  user: User;
}

// ── v2 Multi-Agent ────────────────────────────────────────────────────────────

export type AgentStatus = 'pending' | 'running' | 'completed' | 'failed';

export interface AgentNode {
  name: string;
  label: string;
  status: AgentStatus;
  confidence?: number;
  durationMs?: number;
  phase?: string;
}

export interface InvestigationV2 {
  investigation_id: string;
  incident_title: string;
  severity: string;
  service_name: string;
  status: string;
  started_at: string;
  completed_at?: string;
  investigation_phase?: string;
  completed_agents?: string[];
  human_approval_status?: string;
  human_approval_required?: boolean;
}

export interface InvestigationResult {
  investigation_id: string;
  status: string;
  completed_agents: string[];
  investigation_phase: string;
  root_cause_analysis?: {
    primary_cause: string;
    confidence: number;
    contributing_factors?: string[];
    immediate_actions?: string[];
  };
  recommendations?: string[];
  rca_report?: {
    executive_summary?: string;
    sections?: Record<string, string>;
    confidence_score?: number;
    generated_at?: string;
  };
  log_analysis?: {
    severity: string;
    confidence: number;
    anomaly_count: number;
    summary?: string;
  };
  metrics_analysis?: {
    severity: string;
    confidence: number;
    spike_count: number;
    summary?: string;
  };
  agent_notes?: AgentNote[];
  errors?: { agent_name: string; error: string; timestamp: string }[];
}

export interface AgentNote {
  id: string;
  from_agent: string;
  to_agent: string;
  content: string;
  note_type: 'ALERT' | 'FINDING' | 'HANDOFF' | 'SUMMARY' | 'BROADCAST';
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
  timestamp: string;
  metadata?: Record<string, unknown>;
}

// ── Reasoning ─────────────────────────────────────────────────────────────────

export type StepType = 'OBSERVATION' | 'HYPOTHESIS' | 'ANALYSIS' | 'LLM_CALL' | 'TOOL_USE' | 'COMMUNICATION' | 'CONCLUSION' | 'ERROR';

export interface ReasoningStep {
  id: string;
  investigation_id: string;
  agent_name: string;
  step_index: number;
  step_type: StepType;
  title: string;
  content: string;
  confidence?: number;
  duration_ms?: number;
  metadata?: Record<string, unknown>;
  timestamp: string;
}

export interface AgentReasoningTrace {
  investigation_id: string;
  agent_name: string;
  steps: ReasoningStep[];
  total_duration_ms?: number;
  final_confidence?: number;
  status: 'in_progress' | 'completed' | 'failed';
}

// ── Timeline ──────────────────────────────────────────────────────────────────

export interface TimelineEvent {
  id: string;
  investigationId: string;
  eventType: string;
  title: string;
  description?: string;
  actor: string;
  actorType: 'AGENT' | 'USER' | 'SYSTEM';
  phase?: string;
  confidence?: number;
  metadata?: Record<string, unknown>;
  occurredAt: string;
}

// ── Audit ─────────────────────────────────────────────────────────────────────

export interface AuditLog {
  id: string;
  tenantId?: string;
  userId?: string;
  userEmail?: string;
  action: string;
  resourceType?: string;
  resourceId?: string;
  outcome: 'SUCCESS' | 'FAILURE' | 'DENIED';
  ipAddress?: string;
  requestPath?: string;
  durationMs?: number;
  details?: Record<string, unknown>;
  createdAt: string;
}

// ── Notifications ─────────────────────────────────────────────────────────────

export interface Notification {
  id: string;
  type: string;
  title: string;
  message: string;
  severity?: string;
  read: boolean;
  createdAt: string;
  actionUrl?: string;
}
