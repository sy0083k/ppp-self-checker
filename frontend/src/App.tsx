import { FormEvent, useEffect, useMemo, useState } from 'react'
import {
  createDiagnosis,
  evaluateDiagnosis,
  getAppConfig,
  getDiagnosis,
  listExceptionReasonOptions,
  listDiagnoses,
  listRuleProfiles,
  listSourceRuleItems,
  saveAnswers
} from './api'
import type {
  AppConfig,
  DiagnosisCase,
  DiagnosisDecision,
  ExceptionReasonOption,
  RuleProfile,
  SampleCase,
  SourceRuleItem
} from './types'

const decisionOptions: DiagnosisDecision[] = [
  '심의/관리계획 제외',
  '심의 + 관리계획 변경 수립',
  '심의 + 관리계획 수립',
  '심의',
  '심의 생략 가능'
]

const DEMO_MANAGER_NAME = '가상 담당자'
const DEMO_ADMIN_PHONE = '000-0000'

function toNumberOrZero(value: string): number {
  const n = Number(value)
  if (!Number.isFinite(n) || n < 0) return 0
  return n
}

// 빈 칸을 0으로 바꾸지 않고 서버 검증에 맡겨 입력 누락을 알린다.
function toNumberOrNull(value: string): number | null {
  const trimmed = value.trim()
  return trimmed === '' ? null : Number(trimmed)
}

function errorMessageOf(error: unknown): string {
  return error instanceof Error ? error.message : '요청을 처리하지 못했습니다.'
}

function formatKstDate(value: string): string {
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return value
  const parts = new Intl.DateTimeFormat('sv-SE', {
    timeZone: 'Asia/Seoul',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  }).formatToParts(d)

  const get = (type: Intl.DateTimeFormatPartTypes): string =>
    parts.find((p) => p.type === type)?.value ?? '00'

  return `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')}`
}

function formatNowKstDateTime(): string {
  return formatKstDate(new Date().toISOString())
}

function getAnswerValue(caseInfo: DiagnosisCase | null, questionCode: string): unknown {
  if (!caseInfo) return undefined
  return caseInfo.answers.find((entry) => entry.question_code === questionCode)?.value
}

function buildAnswerPayloadFromSelections(input: {
  selectedRuleItem: SourceRuleItem
  exceptionReasonCode: string
  amountWonInput: string
  areaSqmInput: string
}): Array<{ question_code: string; value: unknown }> {
  const isTransaction = input.selectedRuleItem.transaction !== null

  return [
    { question_code: 'selected_rule_item', value: input.selectedRuleItem.label },
    { question_code: 'exception_reason_code', value: isTransaction ? input.exceptionReasonCode : 'none' },
    { question_code: 'amount_won', value: isTransaction ? toNumberOrNull(input.amountWonInput) : 0 },
    { question_code: 'area_sqm', value: isTransaction ? toNumberOrNull(input.areaSqmInput) : 0 }
  ]
}

function App() {
  const [department, setDepartment] = useState('')
  const [projectName, setProjectName] = useState('')
  const [managerName, setManagerName] = useState('')
  const [adminPhone, setAdminPhone] = useState('')

  const [caseInfo, setCaseInfo] = useState<DiagnosisCase | null>(null)
  const [profiles, setProfiles] = useState<RuleProfile[]>([])
  const [sourceRuleItems, setSourceRuleItems] = useState<SourceRuleItem[]>([])
  const [exceptionReasonOptions, setExceptionReasonOptions] = useState<ExceptionReasonOption[]>([])
  const [list, setList] = useState<DiagnosisCase[]>([])
  const [decisionFilter, setDecisionFilter] = useState('')
  const [departmentFilter, setDepartmentFilter] = useState('')
  const [dateFromFilter, setDateFromFilter] = useState('')
  const [dateToFilter, setDateToFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [appConfig, setAppConfig] = useState<AppConfig | null>(null)

  const [selectedRuleItemLabel, setSelectedRuleItemLabel] = useState('')
  const [exceptionReasonCode, setExceptionReasonCode] = useState('none')
  const [amountWonInput, setAmountWonInput] = useState('0')
  const [areaSqmInput, setAreaSqmInput] = useState('0')

  const selectedRuleItem = useMemo(
    () => sourceRuleItems.find((item) => item.label === selectedRuleItemLabel) ?? null,
    [sourceRuleItems, selectedRuleItemLabel]
  )

  const selectedRuleItemLabelForResult = useMemo(() => {
    if (!caseInfo) return selectedRuleItemLabel
    const answer = caseInfo.answers.find((entry) => entry.question_code === 'selected_rule_item')
    return typeof answer?.value === 'string' ? answer.value : selectedRuleItemLabel
  }, [caseInfo, selectedRuleItemLabel])

  const selectedRuleItemForResult = useMemo(
    () => sourceRuleItems.find((item) => item.label === selectedRuleItemLabelForResult) ?? null,
    [sourceRuleItems, selectedRuleItemLabelForResult]
  )
  const relatedLawsForResult = useMemo(
    () => selectedRuleItemForResult?.laws ?? [],
    [selectedRuleItemForResult]
  )

  const currentDecision = useMemo(() => caseInfo?.final_decision ?? '-', [caseInfo])
  const canPrint = useMemo(() => Boolean(caseInfo?.final_decision), [caseInfo])
  const isTransactionForPrint = useMemo(
    () => selectedRuleItemForResult?.transaction != null,
    [selectedRuleItemForResult]
  )
  const latestEvaluation = useMemo(() => {
    const evaluations = caseInfo?.evaluations ?? []
    return evaluations.length > 0 ? evaluations[evaluations.length - 1] : null
  }, [caseInfo])
  const amountWonForPrint = useMemo(
    () => toNumberOrZero(String(getAnswerValue(caseInfo, 'amount_won') ?? '0')),
    [caseInfo]
  )
  const areaSqmForPrint = useMemo(
    () => toNumberOrZero(String(getAnswerValue(caseInfo, 'area_sqm') ?? '0')),
    [caseInfo]
  )
  const exceptionReasonCodeForPrint = useMemo(
    () => String(getAnswerValue(caseInfo, 'exception_reason_code') ?? 'none'),
    [caseInfo]
  )
  const exceptionReasonLabelForPrint = useMemo(() => {
    const found = exceptionReasonOptions.find((option) => option.code === exceptionReasonCodeForPrint)
    return found?.label ?? '해당 없음'
  }, [exceptionReasonCodeForPrint, exceptionReasonOptions])
  const selectedTransaction = selectedRuleItem?.transaction ?? null
  const exceptionReasonEnabled = selectedTransaction !== null
  const numericInputEnabled = selectedTransaction !== null
  const applicableExceptionOptions = useMemo(
    () =>
      exceptionReasonOptions.filter(
        (option) =>
          option.code === 'none' || (selectedTransaction !== null && option.applies_to.includes(selectedTransaction))
      ),
    [exceptionReasonOptions, selectedTransaction]
  )
  const demoMode = appConfig?.demo_mode ?? false

  useEffect(() => {
    const bootstrap = async () => {
      try {
        const [config, profilesData, sourceItems, exceptionOptions, items] = await Promise.all([
          getAppConfig(),
          listRuleProfiles(),
          listSourceRuleItems(),
          listExceptionReasonOptions(),
          listDiagnoses({})
        ])
        setAppConfig(config)
        if (config.demo_mode) {
          setManagerName(DEMO_MANAGER_NAME)
          setAdminPhone(DEMO_ADMIN_PHONE)
        }
        setProfiles(profilesData)
        setSourceRuleItems(sourceItems)
        setExceptionReasonOptions(exceptionOptions)
        setList(items)
        if (sourceItems.length > 0) {
          setSelectedRuleItemLabel((prev) => prev || sourceItems[0].label)
        }
      } catch (error) {
        setErrorMessage(errorMessageOf(error))
      }
    }

    void bootstrap()
  }, [])

  useEffect(() => {
    if (sourceRuleItems.length > 0 && !selectedRuleItemLabel) {
      setSelectedRuleItemLabel(sourceRuleItems[0].label)
    }
  }, [sourceRuleItems, selectedRuleItemLabel])

  useEffect(() => {
    if (
      applicableExceptionOptions.length > 0 &&
      !applicableExceptionOptions.some((option) => option.code === exceptionReasonCode)
    ) {
      setExceptionReasonCode('none')
    }
  }, [applicableExceptionOptions, exceptionReasonCode])

  useEffect(() => {
    if (!numericInputEnabled) {
      setAmountWonInput('0')
      setAreaSqmInput('0')
    }
  }, [numericInputEnabled])

  const runTask = async (task: () => Promise<void>) => {
    setLoading(true)
    setErrorMessage(null)
    try {
      await task()
    } catch (error) {
      setErrorMessage(errorMessageOf(error))
    } finally {
      setLoading(false)
    }
  }

  const refreshList = async () => {
    const items = await listDiagnoses({
      decision: decisionFilter || undefined,
      department: departmentFilter.trim() || undefined,
      from: dateFromFilter ? `${dateFromFilter}T00:00:00+09:00` : undefined,
      to: dateToFilter ? `${dateToFilter}T23:59:59+09:00` : undefined
    })
    setList(items)
  }

  const handleCreate = (event: FormEvent) => {
    event.preventDefault()
    void runTask(async () => {
      const created = await createDiagnosis({
        department: department.trim(),
        project_name: projectName.trim(),
        manager_name: managerName.trim(),
        admin_phone: adminPhone.trim()
      })
      setCaseInfo(created)
      await refreshList()
    })
  }

  const handleDiagnose = () => {
    if (!caseInfo || !selectedRuleItem) return
    const payload = buildAnswerPayloadFromSelections({
      selectedRuleItem,
      exceptionReasonCode,
      amountWonInput,
      areaSqmInput
    })
    void runTask(async () => {
      // 답변 저장으로 이전 판정이 지워지므로, 판정이 실패해도 화면이 저장된 상태를 보여 주게 한다.
      setCaseInfo(await saveAnswers(caseInfo.id, payload))
      await evaluateDiagnosis(caseInfo.id)
      setCaseInfo(await getDiagnosis(caseInfo.id))
      await refreshList()
    })
  }

  const handleOpenCase = (caseId: string) => {
    void runTask(async () => {
      const opened = await getDiagnosis(caseId)
      setCaseInfo(opened)
      const label = getAnswerValue(opened, 'selected_rule_item')
      if (typeof label === 'string' && sourceRuleItems.some((item) => item.label === label)) {
        setSelectedRuleItemLabel(label)
        setExceptionReasonCode(String(getAnswerValue(opened, 'exception_reason_code') ?? 'none'))
        setAmountWonInput(String(getAnswerValue(opened, 'amount_won') ?? '0'))
        setAreaSqmInput(String(getAnswerValue(opened, 'area_sqm') ?? '0'))
      }
      window.scrollTo({ top: 0, behavior: 'smooth' })
    })
  }

  const handleLoadSample = (sample: SampleCase) => {
    void runTask(async () => {
      const created = await createDiagnosis({
        department: department.trim() || '가상 부서',
        project_name: sample.title,
        manager_name: managerName.trim() || DEMO_MANAGER_NAME,
        admin_phone: adminPhone.trim() || DEMO_ADMIN_PHONE
      })
      setCaseInfo(created)
      setSelectedRuleItemLabel(sample.rule_item)
      setExceptionReasonCode(sample.exception_reason_code)
      setAmountWonInput(String(sample.amount_won))
      setAreaSqmInput(String(sample.area_sqm))
      await refreshList()
    })
  }

  const handleResetInputs = () => {
    setSelectedRuleItemLabel(sourceRuleItems.length > 0 ? sourceRuleItems[0].label : '')
    setExceptionReasonCode(exceptionReasonOptions.some((option) => option.code === 'none') ? 'none' : (exceptionReasonOptions[0]?.code ?? 'none'))
    setAmountWonInput('0')
    setAreaSqmInput('0')
  }

  const handlePrintResult = () => {
    if (!canPrint) {
      window.alert('진단 후 출력할 수 있습니다.')
      return
    }
    window.print()
  }

  const summary = useMemo(() => {
    const exceptionLabel =
      exceptionReasonEnabled && exceptionReasonCode !== 'none' ? '예외 사유 선택됨' : '예외 사유 미선택'
    const numericLabel = numericInputEnabled
      ? `기준가격 ${toNumberOrZero(amountWonInput).toLocaleString('ko-KR')}원 / 면적 ${toNumberOrZero(areaSqmInput).toLocaleString('ko-KR')}㎡`
      : '기준가격/면적 입력 미사용'
    return `${selectedRuleItemLabel || '-'} / ${exceptionLabel} / ${numericLabel}`
  }, [amountWonInput, areaSqmInput, exceptionReasonCode, exceptionReasonEnabled, numericInputEnabled, selectedRuleItemLabel])

  return (
    <div className="page">
      <header>
        <h1>공유재산 심의·관리계획 대상 판별 도구</h1>
        <p>사례 유형, 예외 사유, 취득·처분 수치를 바탕으로 대상 여부를 판별합니다.</p>
      </header>

      {demoMode && (
        <p className="demo-banner">
          시연용 화면입니다. 실제 개인정보나 비공개 자료를 입력하지 마세요. 담당자와 연락처는 가상 값으로 저장됩니다.
        </p>
      )}

      {errorMessage && (
        <p className="error-banner" role="alert">
          {errorMessage}
        </p>
      )}

      <section className="panel">
        <h2>1) 기초정보</h2>
        <form onSubmit={handleCreate} className="row">
          <input value={department} onChange={(e) => setDepartment(e.target.value)} placeholder="부서명" required />
          <input value={projectName} onChange={(e) => setProjectName(e.target.value)} placeholder="사업명" required />
          <input
            value={managerName}
            onChange={(e) => setManagerName(e.target.value)}
            placeholder="담당자"
            required
            disabled={demoMode}
          />
          <input
            value={adminPhone}
            onChange={(e) => setAdminPhone(e.target.value)}
            placeholder="행정전화"
            required
            disabled={demoMode}
          />
          <button type="submit" disabled={loading}>생성</button>
        </form>
        {(appConfig?.sample_cases.length ?? 0) > 0 && (
          <div className="sample-box">
            <strong>예시 사례로 시작</strong>
            <div className="row">
              {appConfig?.sample_cases.map((sample) => (
                <button
                  key={sample.title}
                  type="button"
                  className="secondary"
                  onClick={() => handleLoadSample(sample)}
                  disabled={loading}
                >
                  {sample.title}
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      <section className="panel">
        <h2>2) 문답 입력</h2>
        {!caseInfo && <p>먼저 진단 건을 생성하세요.</p>}
        {caseInfo && (
          <div className="form-steps">
            <label>
              사례 유형
              <select
                value={selectedRuleItemLabel}
                onChange={(e) => setSelectedRuleItemLabel(e.target.value)}
                disabled={sourceRuleItems.length === 0}
              >
                {sourceRuleItems.map((item) => (
                  <option key={item.label} value={item.label}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              예외 사유
              <select
                value={exceptionReasonCode}
                onChange={(e) => setExceptionReasonCode(e.target.value)}
                disabled={!exceptionReasonEnabled || exceptionReasonOptions.length === 0}
              >
                {applicableExceptionOptions.map((option) => (
                  <option key={option.code} value={option.code}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>

            <label>
              1건당 기준가격(원)
              <input
                type="number"
                min={0}
                value={amountWonInput}
                onChange={(e) => setAmountWonInput(e.target.value)}
                disabled={!numericInputEnabled}
              />
            </label>

            <label>
              토지 면적(㎡)
              <input
                type="number"
                min={0}
                value={areaSqmInput}
                onChange={(e) => setAreaSqmInput(e.target.value)}
                disabled={!numericInputEnabled}
              />
            </label>

            {selectedRuleItem && (
              <div className="law-box">
                <strong>관련 법령</strong>
                <ul>
                  {selectedRuleItem.laws.map((law) => (
                    <li key={law}>{law}</li>
                  ))}
                </ul>
              </div>
            )}

            <p className="summary-line">선택 요약: {summary}</p>

            <div className="row actions">
              <button type="button" onClick={handleDiagnose} disabled={loading || !selectedRuleItemLabel || !caseInfo}>진단</button>
              <button type="button" onClick={handleResetInputs} disabled={loading}>초기화</button>
            </div>
          </div>
        )}
      </section>

      <section className="panel">
        <h2>3) 결과 및 감사 이력</h2>
        {caseInfo ? (
          <>
            <div className="row no-print">
              <button type="button" onClick={handlePrintResult} disabled={!canPrint}>
                문서 출력
              </button>
            </div>
            <p>
              <strong>진단일시:</strong> {formatKstDate(caseInfo.created_at)}
            </p>
            <p>
              <strong>부서:</strong> {caseInfo.department}
            </p>
            <p>
              <strong>사업명:</strong> {caseInfo.project_name}
            </p>
            <p>
              <strong>담당자:</strong> {caseInfo.manager_name}
            </p>
            <p>
              <strong>행정전화:</strong> {caseInfo.admin_phone}
            </p>
            <p>
              <strong>최종 결정:</strong> {currentDecision}
            </p>
            <p>
              <strong>사유:</strong> {caseInfo.final_reason ?? '-'}
            </p>
            {!caseInfo.final_decision && (caseInfo.evaluations.length > 0) && (
              <p>입력이 변경되어 다시 진단해야 합니다. 이전 결과는 아래 판정 이력에 남아 있습니다.</p>
            )}
            <div className="law-box">
              <strong>관련 법령</strong>
              {relatedLawsForResult.length > 0 ? (
                <ul>
                  {relatedLawsForResult.map((law) => (
                    <li key={`result-${law}`}>{law}</li>
                  ))}
                </ul>
              ) : (
                <p>관련 법령 정보 없음</p>
              )}
            </div>
            <table>
              <thead>
                <tr>
                  <th>단계</th>
                  <th>질문</th>
                  <th>판정</th>
                </tr>
              </thead>
              <tbody>
                {caseInfo.traces.map((trace) => (
                  <tr key={`${trace.step_key}-${trace.created_at}`}>
                    <td>{trace.step_key}</td>
                    <td>{trace.prompt}</td>
                    <td>{trace.decision}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {caseInfo.evaluations.length > 0 && (
              <>
                <h3>판정 이력</h3>
                <table>
                  <thead>
                    <tr>
                      <th>차수</th>
                      <th>판정일시</th>
                      <th>최종 결정</th>
                      <th>기준가격(원)</th>
                      <th>면적(㎡)</th>
                      <th>규칙 버전</th>
                    </tr>
                  </thead>
                  <tbody>
                    {caseInfo.evaluations.map((evaluation) => (
                      <tr key={evaluation.sequence}>
                        <td>{evaluation.sequence}</td>
                        <td>{formatKstDate(evaluation.created_at)}</td>
                        <td>{evaluation.final_decision}</td>
                        <td>{toNumberOrZero(String(evaluation.answers.amount_won ?? 0)).toLocaleString('ko-KR')}</td>
                        <td>{toNumberOrZero(String(evaluation.answers.area_sqm ?? 0)).toLocaleString('ko-KR')}</td>
                        <td>{evaluation.rule_version}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </>
        ) : (
          <p>선택된 진단 건이 없습니다.</p>
        )}
      </section>

      <section className="panel">
        <h2>4) 진단 목록 조회</h2>
        <div className="row">
          <input
            type="date"
            aria-label="시작일"
            value={dateFromFilter}
            onChange={(e) => setDateFromFilter(e.target.value)}
          />
          <input
            type="date"
            aria-label="종료일"
            value={dateToFilter}
            onChange={(e) => setDateToFilter(e.target.value)}
          />
          <input
            aria-label="부서"
            placeholder="부서"
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
          />
          <select value={decisionFilter} onChange={(e) => setDecisionFilter(e.target.value)}>
            <option value="">전체 결정</option>
            {decisionOptions.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => void runTask(refreshList)} disabled={loading}>조회</button>
        </div>
        <table>
          <thead>
            <tr>
              <th>진단일시</th>
              <th>부서</th>
              <th>사업명</th>
              <th>진단결과</th>
              <th>담당자</th>
              <th>행정전화</th>
              <th>보기</th>
            </tr>
          </thead>
          <tbody>
            {list.map((item) => (
              <tr key={item.id}>
                <td>{formatKstDate(item.created_at)}</td>
                <td>{item.department}</td>
                <td>{item.project_name}</td>
                <td>{item.final_decision ?? '-'}</td>
                <td>{item.manager_name}</td>
                <td>{item.admin_phone}</td>
                <td>
                  <button type="button" className="secondary" onClick={() => handleOpenCase(item.id)} disabled={loading}>
                    열기
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel">
        <h2>활성 규칙 프로파일</h2>
        <ul>
          {profiles.map((p) => (
            <li key={p.id}>
              {p.name} ({p.municipality_code}) - {p.is_active ? '활성' : '비활성'}
            </li>
          ))}
        </ul>
        {appConfig && <p>적용 규칙 버전: {appConfig.rule_version}</p>}
      </section>

      <section className="print-doc">
        <h1>공유재산 심의·관리계획 대상 판별 결과서</h1>
        <p>출력일시: {formatNowKstDateTime()}</p>
        {caseInfo ? (
          <>
            <p>진단번호: {caseInfo.id}</p>
            <table>
              <tbody>
                <tr>
                  <th>진단일시</th>
                  <td>{formatKstDate(caseInfo.created_at)}</td>
                </tr>
                <tr>
                  <th>부서</th>
                  <td>{caseInfo.department}</td>
                </tr>
                <tr>
                  <th>사업명</th>
                  <td>{caseInfo.project_name}</td>
                </tr>
                <tr>
                  <th>담당자</th>
                  <td>{caseInfo.manager_name}</td>
                </tr>
                <tr>
                  <th>행정전화</th>
                  <td>{caseInfo.admin_phone}</td>
                </tr>
                {latestEvaluation && (
                  <tr>
                    <th>판정 차수</th>
                    <td>
                      {latestEvaluation.sequence}차 ({formatKstDate(latestEvaluation.created_at)}, 규칙 버전{' '}
                      {latestEvaluation.rule_version})
                    </td>
                  </tr>
                )}
              </tbody>
            </table>

            <div className="print-input-summary">
              <p>
                <strong>사례 유형:</strong> {selectedRuleItemLabelForResult || '-'}
              </p>
              {isTransactionForPrint && (
                <>
                  <p>
                    <strong>1건당 기준가격:</strong> {amountWonForPrint.toLocaleString('ko-KR')}원
                  </p>
                  <p>
                    <strong>토지 면적:</strong> {areaSqmForPrint.toLocaleString('ko-KR')}㎡
                  </p>
                  <p>
                    <strong>예외 사유:</strong> {exceptionReasonLabelForPrint}
                  </p>
                </>
              )}
            </div>

            <div className="print-result-summary">
              <p>
                <strong>최종 결정:</strong> {caseInfo.final_decision ?? '-'}
              </p>
              <p>
                <strong>사유:</strong> {caseInfo.final_reason ?? '-'}
              </p>
            </div>

            <div className="print-law-box">
              <strong>관련 법령</strong>
              {relatedLawsForResult.length > 0 ? (
                <ul>
                  {relatedLawsForResult.map((law) => (
                    <li key={`print-law-${law}`}>{law}</li>
                  ))}
                </ul>
              ) : (
                <p className="print-law-empty">관련 법령 정보 없음</p>
              )}
            </div>

            <div className="print-trace-box">
              <strong>단계별 판정</strong>
              <table>
                <thead>
                  <tr>
                    <th>단계</th>
                    <th>질문</th>
                    <th>판정</th>
                  </tr>
                </thead>
                <tbody>
                  {caseInfo.traces.map((trace) => (
                    <tr key={`print-${trace.step_key}`}>
                      <td>{trace.step_key}</td>
                      <td>{trace.prompt}</td>
                      <td>{trace.decision}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p>선택된 진단 건이 없습니다.</p>
        )}
        <p className="print-footnote">본 문서는 입력된 판별 기준값을 바탕으로 자동 생성된 참고 자료이며, 최종 판단은 소관 부서의 검토를 따릅니다.</p>
      </section>
    </div>
  )
}

export default App
