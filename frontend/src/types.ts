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
