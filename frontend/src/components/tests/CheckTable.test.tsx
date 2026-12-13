import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import CheckTable from '../CheckTable'
import type { CheckItem } from '../../types'

describe('CheckTable', () => {
  it('renders checks with control codes', () => {
    const checks: CheckItem[] = [
      {
        id: 1,
        control_id: 1,
        control_code: 'A.5.1',
        control_title: 'Policies for information security',
        framework_code: 'ISO27001',
        evidence_id: 1,
        status: 'pass',
        reason: 'Evidence verified.',
        run_id: 'run-test',
        created_at: '2026-12-12T04:00:00',
        ledger_seq: 0,
        risk_score: null,
        approval: null,
      },
      {
        id: 2,
        control_id: 2,
        control_code: 'A.5.7',
        control_title: 'Threat intelligence',
        framework_code: 'ISO27001',
        evidence_id: 2,
        status: 'fail',
        reason: 'Evidence missing.',
        run_id: 'run-test',
        created_at: '2026-12-12T04:00:00',
        ledger_seq: 1,
        risk_score: {
          id: 1,
          check_id: 2,
          level: 'medium',
          likelihood: 0.6,
          impact: 0.6,
          score: 36.0,
          owner: 'compliance-lead',
          due_date: '2026-12-26',
          rationale: 'Control A.5.7 failed.',
        },
        approval: null,
      },
    ]
    const mockApprove = vi.fn()
    render(<CheckTable checks={checks} onApprove={mockApprove} />)
    expect(screen.getByText('A.5.1')).toBeInTheDocument()
    expect(screen.getByText('A.5.7')).toBeInTheDocument()
    expect(screen.getByText('PASS')).toBeInTheDocument()
    expect(screen.getByText('FAIL')).toBeInTheDocument()
  })
})
