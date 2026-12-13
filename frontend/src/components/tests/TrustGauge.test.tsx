import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import TrustGauge from '../TrustGauge'
import type { TrustScore } from '../../types'

describe('TrustGauge', () => {
  it('renders the score and grade', () => {
    const trustScore: TrustScore = {
      score: 66.7,
      grade: 'C',
      components: {
        compliance: { weight: 0.4, value: 0.667, contribution: 26.7 },
        ledger: { weight: 0.3, value: 1.0, contribution: 30.0 },
        approvals: { weight: 0.2, value: 0.0, contribution: 0.0 },
        freshness: { weight: 0.1, value: 1.0, contribution: 10.0 },
      },
    }
    render(<TrustGauge trustScore={trustScore} />)
    expect(screen.getByText('66.7')).toBeInTheDocument()
    expect(screen.getByText('C')).toBeInTheDocument()
  })
})
