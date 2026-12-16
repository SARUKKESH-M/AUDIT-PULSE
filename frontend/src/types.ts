export interface TrustScoreComponent {
  weight: number
  value: number
  contribution: number
}

export interface TrustScore {
  score: number
  grade: string
  components: Record<string, TrustScoreComponent>
}

export interface RunHistoryItem {
  run_id: string
  framework_code: string
  collected_at: string
  total: number
  passed: number
  failed: number
  errors: number
  compliance_pct: number
  pending_approvals: number
}

export interface RiskBreakdown {
  critical: number
  high: number
  medium: number
  low: number
}

export interface LedgerErrorItem {
  seq: number
  reason: string
}

export interface LedgerInfo {
  entry_count: number
  verification_ok: boolean
  merkle_root: string
  errors?: LedgerErrorItem[]
}

export interface LedgerVerifyResponse {
  ok: boolean
  entry_count: number
  latest_root: string
  errors: LedgerErrorItem[]
}

export interface DashboardSummary {
  total_runs: number
  total_checks: number
  avg_compliance: number
  critical_risks: number
  high_risks: number
  medium_risks: number
  low_risks: number
  pending_approvals: number
}

export interface Dashboard {
  status: 'active' | 'cold_start'
  message?: string | null
  trust_score: TrustScore
  most_recent_run: RunHistoryItem | null
  summary: DashboardSummary
  risk_breakdown: RiskBreakdown
  ledger: LedgerInfo
  runs: RunHistoryItem[]
}

export interface RiskScore {
  id: number
  check_id: number
  level: 'low' | 'medium' | 'high' | 'critical'
  likelihood: number
  impact: number
  score: number
  owner: string
  due_date: string | null
  rationale: string
}

export interface Approval {
  id: number
  check_id: number
  approver: string
  decision: 'approved' | 'rejected'
  comment: string
  created_at: string
  ledger_seq: number | null
}

export interface CheckItem {
  id: number
  control_id: number
  control_code: string
  control_title: string
  framework_code: string
  evidence_id: number | null
  status: 'pass' | 'fail' | 'error'
  reason: string
  run_id: string
  created_at: string
  ledger_seq: number | null
  risk_score: RiskScore | null
  approval: Approval | null
}

export interface CollectResult {
  run_id: string
  repo: string
  framework_code: string
  evidence_count: number
  present: number
  missing: number
  error: number
}

export interface EvaluateResult {
  run_id: string
  total_checks: number
  passed: number
  failed: number
  errors: number
  risk_scores_created: number
  ledger_entries: number
}

export interface AuthUser {
  subject: string
  email: string
  name: string
  picture: string
  auth_type: string
}

export interface GoogleNonceResponse {
  nonce: string
  expires_at: string
}

export interface AuthSessionResponse {
  access_token: string
  token_type: string
  expires_at: string
  user: AuthUser
}

export interface LogoutResponse {
  logged_out: boolean
}

export interface EvidenceDetail {
  id: number
  source: string
  control_id: number
  control_code: string
  control_title: string
  framework_code: string
  spec_kind: string
  status: string
  content_hash: string
  collected_at: string
  raw: Record<string, unknown>
  detail: string
  run_id: string
}

export interface DuplicateDocumentSummary {
  document_id: number
  original_filename: string
  uploaded_at: string
  lifecycle_status: string
}

export interface EvidenceUploadResult {
  document_id: number
  original_filename: string
  mime_type: string
  file_size_bytes: number
  sha256_hash: string
  uploaded_at: string
  lifecycle_status: string
  duplicate_detected: boolean
  duplicate_warning: string | null
  duplicate_of: DuplicateDocumentSummary | null
  control_id: number
  control_code: string
  control_title: string
  framework_code: string
  run_id: string | null
}

export interface DocumentScanStatus {
  document_id: number
  control_id: number
  control_code: string
  framework_code: string
  run_id: string | null
  sha256_hash: string
  file_size_bytes: number
  mime_type: string
  lifecycle_status: string
  scan_outcome: string
  review_status: string
  promoted: boolean
  evidence_id: number | null
  scanner_version: string
  scan_signature: string
  scan_error_message: string
  uploaded_at: string
  scan_started_at: string | null
  scan_completed_at: string | null
  job_id: number | null
  job_status: string | null
  dispatch_status: string
  attempt_count: number
  max_attempts: number
  last_error: string
}

export interface ControlMapping {
  mapping_id: number
  this_control_id: number
  this_control_code: string
  this_framework_code: string
  other_control_id: number
  other_control_code: string
  other_framework_code: string
  other_control_title: string
  similarity: number
  note: string
}

export interface DriftChange {
  control_code: string
  control_title: string
  change_type: string
  status_a: string
  status_b: string
  direction: string
}

export interface DriftSummary {
  total_compared: number
  improvements: number
  regressions: number
  unchanged: number
}

export interface DriftReport {
  run_a: string
  run_b: string
  drift_detected: boolean
  summary: DriftSummary
  changes: DriftChange[]
}

export interface FrameworkSummary {
  id: number
  code: string
  name: string
  version: string
  description: string
  control_count: number
}

export interface FrameworkControl {
  id: number
  framework_code: string
  code: string
  title: string
  description: string
  criticality: number
  evidence_kind: string
  evidence_spec: Record<string, unknown>
  created_at: string
}

export interface LedgerEntry {
  seq: number
  timestamp: string
  payload_type: string
  payload_id: string
  payload_hash: string
  leaf_hash: string
  prev_leaf_hash: string
  merkle_root: string
}
