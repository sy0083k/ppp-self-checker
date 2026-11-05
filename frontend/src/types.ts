export type DiagnosisDecision =
  | '심의/관리계획 제외'
  | '심의 + 관리계획 변경 수립'
  | '심의 + 관리계획 수립'
  | '심의'
  | '심의 생략 가능'

export type TransactionType = 'acquisition' | 'disposal'

export interface DiagnosisEvaluation {
  sequence: number
  final_decision: string
  final_reason: string
  answers: Record<string, unknown>
  traces: Array<{ step_key: string; prompt: string; decision: string; snapshot: Record<string, unknown> }>
  rule_version: string
  created_at: string
}

export interface DiagnosisCase {
  id: string
  department: string
  project_name: string
  manager_name: string
  admin_phone: string
  municipality_code: string
  // 이전 규칙으로 저장된 건에는 현재 결정값에 없는 문자열이 있을 수 있다.
  final_decision: string | null
  final_reason: string | null
  created_at: string
  updated_at: string
  answers: Array<{ question_code: string; value: unknown }>
  traces: Array<{
    step_key: string
    prompt: string
    decision: string
    snapshot: Record<string, unknown>
    created_at: string
  }>
  evaluations: DiagnosisEvaluation[]
}

export interface EvaluateResult {
  case_id: string
  final_decision: DiagnosisDecision
  final_reason: string
}

export interface RuleProfile {
  id: number
  municipality_code: string
  name: string
  is_active: boolean
  config: Record<string, unknown>
  created_at: string
}

export interface SourceRuleItem {
  label: string
  group: 'plan_change' | 'plan_setup' | 'deliberation'
  laws: string[]
  transaction: TransactionType | null
}

export interface ExceptionReasonOption {
  code: string
  label: string
  applies_to: TransactionType[]
}

export interface SampleCase {
  title: string
  rule_item: string
  exception_reason_code: string
  amount_won: number
  area_sqm: number
  expected_decision: DiagnosisDecision
}

export interface AppConfig {
  municipality_code: string
  municipality_name: string
  rule_version: string
  demo_mode: boolean
  sample_cases: SampleCase[]
}
