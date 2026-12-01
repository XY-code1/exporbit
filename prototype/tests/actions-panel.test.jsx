import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen, waitFor} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {ActionsPanel} from '../src/ActionsPanel.jsx'

function jsonResponse(body, status = 200) {
  return {ok: status >= 200 && status < 300, status, json: async () => body}
}

const action = {
  id: 'a1',
  inquiry_id: 'i1',
  insight_id: 's1',
  title: '确认 CE 型号覆盖范围',
  rationale: '客户已询问 CE 文件',
  status: 'PENDING',
  priority: 'HIGH',
  action_object: 'CUSTOMER_INQUIRY',
  owner_id: null,
  origin: 'AI',
  confirmed_at: null,
  revision: 2,
  insight: {id: 's1', statement: '回复时应说明 CE 文件', status: 'INFERRED', origin: 'AI'},
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
}
const insightOption = {id: 's1', statement: '回复时应说明 CE 文件'}

const noop = () => {}

function panel(props = {}) {
  return <ActionsPanel
    inquiryId="i1"
    insights={[insightOption]}
    evidenceCount={3}
    onOpenEvidence={noop}
    onOpenReply={noop}
    {...props}
  />
}

describe('下一步行动面板', () => {
  beforeEach(() => {
    global.fetch = vi.fn()
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  it('加载时读取该询盘的推荐行动', async () => {
    global.fetch.mockResolvedValue(jsonResponse({items: [action]}))
    render(panel())

    await waitFor(() => expect(screen.getByText('确认 CE 型号覆盖范围')).toBeTruthy())
    const [url, options] = global.fetch.mock.calls[0]
    expect(url).toContain('/inquiries/i1/actions')
    expect(options?.method || 'GET').toBe('GET')
    expect(screen.getByText('待确认')).toBeTruthy()
  })

  it('确认时携带 If-Match，并在刷新后显示已确认', async () => {
    const confirmed = {...action, status: 'CONFIRMED', revision: 3, owner_id: 'local-user'}
    global.fetch.mockResolvedValueOnce(jsonResponse({items: [action]}))
    global.fetch.mockResolvedValueOnce(jsonResponse(confirmed))
    global.fetch.mockResolvedValueOnce(jsonResponse({items: [confirmed]}))
    render(panel())

    await screen.findByText('确认 CE 型号覆盖范围')
    await userEvent.click(screen.getByRole('button', {name: '确认'}))

    await waitFor(() => expect(screen.getByText('已确认')).toBeTruthy())
    const patch = global.fetch.mock.calls.find(([, options]) => options?.method === 'PATCH')
    expect(patch[0]).toContain('/actions/a1')
    // 并发控制依赖这个头，缺失时后端返回 428
    expect(patch[1].headers['If-Match']).toBe('2')
    expect(JSON.parse(patch[1].body)).toEqual({status: 'CONFIRMED'})
  })

  it('409 冲突时给出可恢复提示，不静默失败', async () => {
    global.fetch.mockResolvedValueOnce(jsonResponse({items: [action]}))
    global.fetch.mockResolvedValueOnce(
      jsonResponse({error: {code: 'REVISION_CONFLICT', message: '已被修改', details: {current_revision: 5}}}, 409),
    )
    render(panel())

    await screen.findByText('确认 CE 型号覆盖范围')
    await userEvent.click(screen.getByRole('button', {name: '确认'}))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('已被其他请求修改')
    await userEvent.click(screen.getByRole('button', {name: '重新加载'}))
    await waitFor(() => expect(global.fetch.mock.calls.length).toBeGreaterThanOrEqual(3))
  })

  it('没有建议行动时给出空状态', async () => {
    global.fetch.mockResolvedValue(jsonResponse({items: []}))
    render(panel({insights: []}))
    await waitFor(() => expect(screen.getByText(/尚无建议行动/)).toBeTruthy())
  })

  it('内部事项明确标注不外发', async () => {
    global.fetch.mockResolvedValue(jsonResponse({items: [{...action, action_object: 'INTERNAL_VERIFY'}]}))
    render(panel())
    await waitFor(() => expect(screen.getByText(/不会进入商务回复/)).toBeTruthy())
  })
})
