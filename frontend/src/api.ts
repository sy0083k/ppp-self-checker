import type {
  AppConfig,
  DiagnosisCase,
  EvaluateResult,
  ExceptionReasonOption,
  RuleProfile,
  SourceRuleItem
} from './types'

// 기본값은 같은 출처(FastAPI가 화면을 함께 제공)이며, 개발 서버는 vite proxy를 사용한다.
const API_BASE = `${import.meta.env.VITE_API_BASE ?? ''}/api/v1`

const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function readErrorDetail(response: Response): Promise<string | null> {
  try {
    const body: { detail?: unknown } = await response.json()
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      return body.detail.map((entry: { msg?: string }) => entry.msg ?? '').filter(Boolean).join(' ') || null
    }
  } catch {
    return null
  }
  return null
}

async function request<T>(path: string, failureMessage: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, init)
  } catch {
    throw new Error(`${failureMessage} 서버에 연결할 수 없습니다.`)
  }
  if (!response.ok) {
    throw new Error((await readErrorDetail(response)) ?? failureMessage)
  }
  return response.json()
}

export function createDiagnosis(payload: {
  department: string
  project_name: string
  manager_name: string
  admin_phone: string
}): Promise<DiagnosisCase> {
  return request('/diagnoses', '진단 건 생성에 실패했습니다.', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify(payload)
  })
}

export function saveAnswers(
  caseId: string,
  payload: Array<{ question_code: string; value: unknown }>
): Promise<DiagnosisCase> {
  return request(`/diagnoses/${caseId}/answers`, '답변 저장에 실패했습니다.', {
    method: 'POST',
    headers: JSON_HEADERS,
    body: JSON.stringify({ answers: payload })
  })
}

export function evaluateDiagnosis(caseId: string): Promise<EvaluateResult> {
  return request(`/diagnoses/${caseId}/evaluate`, '판정 실행에 실패했습니다.', { method: 'POST' })
}

export function getDiagnosis(caseId: string): Promise<DiagnosisCase> {
  return request(`/diagnoses/${caseId}`, '진단 조회에 실패했습니다.')
}

export async function listDiagnoses(filters: {
  from?: string
  to?: string
  department?: string
  decision?: string
}): Promise<DiagnosisCase[]> {
  const params = new URLSearchParams()
  if (filters.from) params.set('from', filters.from)
  if (filters.to) params.set('to', filters.to)
  if (filters.department) params.set('department', filters.department)
  if (filters.decision) params.set('decision', filters.decision)

  const data = await request<{ items: DiagnosisCase[] }>(
    `/diagnoses?${params.toString()}`,
    '진단 목록 조회에 실패했습니다.'
  )
  return data.items
}

export function listRuleProfiles(): Promise<RuleProfile[]> {
  return request('/rule-profiles', '규칙 프로파일 조회에 실패했습니다.')
}

export function listSourceRuleItems(): Promise<SourceRuleItem[]> {
  return request('/source-rule-items', '사례 기준 조회에 실패했습니다.')
}

export function listExceptionReasonOptions(): Promise<ExceptionReasonOption[]> {
  return request('/exception-reason-options', '예외 사유 조회에 실패했습니다.')
}

export function getAppConfig(): Promise<AppConfig> {
  return request('/app-config', '앱 설정 조회에 실패했습니다.')
}
