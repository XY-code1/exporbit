import {afterEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen} from '@testing-library/react'
import {CustomerIntelligence, assessmentText} from '../src/CustomerIntelligence.jsx'

function baseProfile(overrides = {}) {
  return {
    id: 'p1',
    inquiry_id: 'i1',
    customer_id: null,
    fields: {
      legal_name: {value: 'Nordlicht GmbH', status: 'NEEDS_CONFIRMATION', origin: 'AI', source_category: 'CUSTOMER_INQUIRY', note: null},
      country: {value: 'Germany', status: 'NEEDS_CONFIRMATION', origin: 'AI', source_category: 'CUSTOMER_INQUIRY', note: null},
      website: {value: null, status: 'INSUFFICIENT_DATA', origin: 'AI', source_category: null, note: null},
    },
    risk_assessment: 'UNASSESSED',
    risk_note: null,
    entity_candidates: [],
    risk_signals: [],
    missing_fields: ['website'],
    human_edited_fields: [],
    revision: 1,
    ...overrides,
  }
}

const noop = () => {}

describe('客户情报面板', () => {
  afterEach(() => cleanup())

  it('无信号时明确说明这不等于没有风险', () => {
    render(<CustomerIntelligence
      profile={baseProfile({risk_assessment: 'NO_SIGNALS_FOUND'})}
      loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    // spec E.5：无结果不等于无风险
    expect(screen.getByText(/这不等于没有风险/)).toBeTruthy()
    expect(screen.getByText(/不代表客户没有风险/)).toBeTruthy()
  })

  it('未评估时不冒充"无风险"', () => {
    expect(assessmentText('UNASSESSED')).toContain('尚未评估')
    expect(assessmentText('NO_SIGNALS_FOUND')).toContain('不等于没有风险')
    render(<CustomerIntelligence
      profile={baseProfile({risk_assessment: 'UNASSESSED'})}
      loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    expect(screen.getByText('尚未评估')).toBeTruthy()
  })

  it('渲染风险信号时显示类别、严重度与来源', () => {
    const profile = baseProfile({
      risk_assessment: 'SIGNALS_FOUND',
      risk_signals: [{
        id: 's1', category: 'INTENT_UNCLEAR', severity: 'ATTENTION',
        summary: '询盘未表达明确采购意图。', source_category: 'CUSTOMER_INQUIRY',
        source_ref: null, evidence_id: null, origin: 'AI',
        acknowledgement: 'OPEN', acknowledged_by: null, created_at: '2026-11-30T00:00:00Z',
      }],
    })
    render(<CustomerIntelligence
      profile={profile} loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    expect(screen.getByText('INTENT_UNCLEAR')).toBeTruthy()
    expect(screen.getByText('需关注')).toBeTruthy()
    expect(screen.getByText('询盘未表达明确采购意图。')).toBeTruthy()
    expect(screen.getByText(/来源：CUSTOMER_INQUIRY/)).toBeTruthy()
  })

  it('不渲染任何风险分数', () => {
    const profile = baseProfile({
      risk_assessment: 'SIGNALS_FOUND',
      risk_signals: [{
        id: 's1', category: 'IDENTITY_UNVERIFIED', severity: 'ATTENTION',
        summary: '主体信息不完整。', source_category: 'CUSTOMER_INQUIRY',
        source_ref: null, evidence_id: null, origin: 'AI',
        acknowledgement: 'OPEN', acknowledged_by: null, created_at: '2026-11-30T00:00:00Z',
      }],
    })
    const {container} = render(<CustomerIntelligence
      profile={profile} loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    const text = container.textContent.toLowerCase()
    // 面板会说明"不生成风险评分"，那句说明本身不算分数输出；
    // 这里只禁止真正呈现分数的形式。
    for (const forbidden of ['risk score', '评分：', '概率', 'probability']) {
      expect(text).not.toContain(forbidden)
    }
    // 不得出现"92 分"这类量化呈现
    expect(text).not.toMatch(/risk_score|score\s*[:=]\s*\d|评分\s*\d/)
  })

  it('线索不足时列出缺失字段而不是空面板', () => {
    render(<CustomerIntelligence
      profile={baseProfile({
        fields: {
          legal_name: {value: null, status: 'INSUFFICIENT_DATA', origin: 'AI', source_category: null, note: null},
          country: {value: null, status: 'INSUFFICIENT_DATA', origin: 'AI', source_category: null, note: null},
        },
        missing_fields: ['legal_name', 'country'],
      })}
      loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    expect(screen.getByText('线索不足')).toBeTruthy()
    expect(screen.getByText(/企业名称、国家/)).toBeTruthy()
  })

  it('人工确认的字段带人工标记', () => {
    const profile = baseProfile({
      fields: {
        legal_name: {value: 'Nordlicht GmbH', status: 'CONFIRMED', origin: 'HUMAN', source_category: 'OFFICIAL', note: null},
      },
      human_edited_fields: ['legal_name'],
    })
    render(<CustomerIntelligence
      profile={profile} loading={false} investigating={false} error=""
      onInvestigate={noop} onReload={noop}
    />)
    expect(screen.getByText('人工')).toBeTruthy()
  })
})
