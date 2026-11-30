import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen, waitFor} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {FieldEditor} from '../src/FieldEditor.jsx'

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
  }
}

describe('字段级人工编辑', () => {
  beforeEach(() => {
    global.fetch = vi.fn()
  })

  afterEach(() => {
    cleanup()
    vi.restoreAllMocks()
  })

  const field = {name: 'quantity', value: '1000 units', status: 'CONFIRMED', origin: 'AI', evidence: null}

  it('保存时携带 If-Match 与 origin 无关的字段载荷', async () => {
    global.fetch.mockResolvedValue(jsonResponse({id: 'i1', revision: 3}))
    const onSaved = vi.fn()
    render(<FieldEditor inquiryId="i1" name="quantity" field={field} revision={2} onSaved={onSaved}/>)

    await userEvent.click(screen.getByRole('button', {name: /编辑数量/}))
    const input = screen.getByLabelText('数量的值')
    await userEvent.clear(input)
    await userEvent.type(input, '800 套')
    await userEvent.click(screen.getByRole('button', {name: /保存/}))

    await waitFor(() => expect(onSaved).toHaveBeenCalled())
    const [url, options] = global.fetch.mock.calls[0]
    expect(url).toContain('/inquiries/i1')
    expect(options.method).toBe('PATCH')
    // 并发控制依赖这个头，缺失时后端返回 428
    expect(options.headers['If-Match']).toBe('2')
    expect(JSON.parse(options.body)).toEqual({
      extracted_fields: {quantity: {value: '800 套', status: 'CONFIRMED'}},
    })
  })

  it('409 冲突时不丢弃输入，并提供重新加载', async () => {
    global.fetch.mockResolvedValue(
      jsonResponse(
        {error: {code: 'REVISION_CONFLICT', message: '已被其他请求修改', details: {current_revision: 5}}},
        409,
      ),
    )
    const onRefresh = vi.fn()
    render(<FieldEditor inquiryId="i1" name="quantity" field={field} revision={2} onRefresh={onRefresh}/>)

    await userEvent.click(screen.getByRole('button', {name: /编辑数量/}))
    const input = screen.getByLabelText('数量的值')
    await userEvent.clear(input)
    await userEvent.type(input, '777 套')
    await userEvent.click(screen.getByRole('button', {name: /保存/}))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('5')
    // 用户输入必须仍在，不能静默丢弃
    expect(screen.getByLabelText('数量的值').value).toBe('777 套')

    await userEvent.click(screen.getByRole('button', {name: /重新加载/}))
    expect(onRefresh).toHaveBeenCalled()
  })

  it('普通错误不伪装成冲突', async () => {
    global.fetch.mockResolvedValue(
      jsonResponse({error: {code: 'VALIDATION_ERROR', message: '字段不合法'}}, 422),
    )
    render(<FieldEditor inquiryId="i1" name="quantity" field={field} revision={2}/>)

    await userEvent.click(screen.getByRole('button', {name: /编辑数量/}))
    await userEvent.click(screen.getByRole('button', {name: /保存/}))

    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain('字段不合法')
    expect(alert.textContent).not.toContain('重新加载')
  })

  it('人工字段在未编辑态标记为人工', () => {
    render(<FieldEditor inquiryId="i1" name="quantity" field={{...field, origin: 'HUMAN'}} revision={2}/>)
    expect(screen.getByRole('button', {name: /编辑数量/}).textContent).toContain('人工')
  })
})
