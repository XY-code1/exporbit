import {afterEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {ResearchPanel} from '../src/ResearchPanel.jsx'

function state(overrides = {}) {
  return {
    questions: [],
    runs: [],
    candidates: [],
    loading: false,
    researching: false,
    error: '',
    reload: vi.fn(),
    addQuestion: vi.fn().mockResolvedValue({}),
    removeQuestion: vi.fn().mockResolvedValue(undefined),
    research: vi.fn().mockResolvedValue(null),
    decide: vi.fn().mockResolvedValue({}),
    ...overrides,
  }
}

function candidate(overrides = {}) {
  return {
    id: 'c1',
    inquiry_id: 'i1',
    run_id: 'r1',
    provider_code: 'zhihu_demo',
    provider_mode: 'DEMO',
    source_category: 'ZHIHU',
    is_demo: true,
    title: '知乎演示：蓝牙耳机出口德国的常见问题（DEMO）',
    canonical_url: null,
    captured_text: 'DEMO-TOKEN-ZH-01 固定演示数据，不是实时知乎搜索。',
    content_hash: 'a'.repeat(64),
    source_published_at: null,
    usage_note: null,
    state: 'PENDING',
    decided_by: null,
    decided_at: null,
    evidence_id: null,
    created_at: '2026-11-30T00:00:00Z',
    ...overrides,
  }
}

describe('研究面板', () => {
  afterEach(() => cleanup())

  it('明确说明候选还不是证据', () => {
    render(<ResearchPanel state={state({candidates: [candidate()]})} toast={vi.fn()}/>)
    expect(screen.getByText(/候选还不是证据/)).toBeTruthy()
    expect(screen.getByText(/接受后才会写入证据链/)).toBeTruthy()
  })

  it('DEMO 候选带机器可见的 DEMO 标识', () => {
    render(<ResearchPanel state={state({candidates: [candidate()]})} toast={vi.fn()}/>)
    expect(screen.getAllByText('DEMO').length).toBeGreaterThan(0)
    expect(screen.getByText(/不是实时知乎搜索/)).toBeTruthy()
  })

  it('采纳候选会发出 ACCEPTED 决策', async () => {
    const decide = vi.fn().mockResolvedValue({})
    render(<ResearchPanel state={state({candidates: [candidate()], decide})} toast={vi.fn()}/>)
    await userEvent.click(screen.getByRole('button', {name: /采纳为证据/}))
    expect(decide).toHaveBeenCalledWith('c1', 'ACCEPTED')
  })

  it('拒绝候选会发出 REJECTED 决策', async () => {
    const decide = vi.fn().mockResolvedValue({})
    render(<ResearchPanel state={state({candidates: [candidate()], decide})} toast={vi.fn()}/>)
    await userEvent.click(screen.getByRole('button', {name: /拒绝/}))
    expect(decide).toHaveBeenCalledWith('c1', 'REJECTED')
  })

  it('部分失败必须显示为部分成功而非成功', () => {
    const run = {
      id: 'r1', inquiry_id: 'i1', question_id: null, query: '研究问题',
      status: 'PARTIAL_SUCCESS', provider_count: 2, succeeded_count: 1, failed_count: 1,
      provider_results: [
        {provider_code: 'zhihu_demo', provider_mode: 'DEMO', status: 'SUCCEEDED', error_code: null, candidate_count: 1, is_demo: true},
        {provider_code: 'broken_demo', provider_mode: 'DEMO', status: 'UNAVAILABLE', error_code: 'PROVIDER_UNAVAILABLE', candidate_count: 0, is_demo: true},
      ],
      started_at: '2026-11-30T00:00:00Z', finished_at: '2026-11-30T00:00:01Z', candidates: [],
    }
    render(<ResearchPanel state={state({runs: [run]})} toast={vi.fn()}/>)
    expect(screen.getByText('部分来源失败')).toBeTruthy()
    expect(screen.queryByText('全部来源成功')).toBeNull()
    // 每个来源的结果都要可见，不能只给一个总体结论
    expect(screen.getByText('UNAVAILABLE')).toBeTruthy()
    expect(screen.getByText('SUCCEEDED')).toBeTruthy()
  })

  it('研究失败时给出可理解的提示', async () => {
    const toast = vi.fn()
    const research = vi.fn().mockResolvedValue({status: 'FAILED', succeeded_count: 0, failed_count: 1, candidates: []})
    const questions = [{id: 'q1', inquiry_id: 'i1', text: '问题', status: 'OPEN', origin: 'HUMAN', sort_order: 1, revision: 1, created_at: 'x', updated_at: 'x'}]
    render(<ResearchPanel state={state({questions, research})} toast={toast}/>)
    await userEvent.click(screen.getByRole('button', {name: /研究$/}))
    expect(toast).toHaveBeenCalledWith('本次研究未取得结果，来源均不可用')
  })

  it('无候选时说明候选的来源，而不是空白', () => {
    render(<ResearchPanel state={state()} toast={vi.fn()}/>)
    expect(screen.getByText('没有待确认候选')).toBeTruthy()
  })
})
