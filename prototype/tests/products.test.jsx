import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen, waitFor} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {Products} from '../src/Products.jsx'

function jsonResponse(body, status = 200) {
  return {ok: status >= 200 && status < 300, status, json: async () => body}
}

const product = {
  id: 'p1', sku: 'TP-E300', name: 'ANC 耳机', category: '消费电子', moq: 500,
  specifications: {降噪: 'ANC'}, capabilities: {oem_odm: true, certifications: ['CE'], delivery: '30 天'},
  status: 'ACTIVE', is_demo: true, revision: 1,
}

/** 按 URL / method 分发，避免依赖调用顺序。 */
function routedFetch({items = [], lastWrite = null} = {}) {
  return vi.fn(async (url, options = {}) => {
    const method = options.method || 'GET'
    if (url.endsWith('/products') && method === 'GET') return jsonResponse({items})
    if (url.endsWith('/products') && method === 'POST') return jsonResponse(lastWrite || product, 201)
    if (url.includes('/products/import')) return jsonResponse({created: 1, skipped: ['TP-DUP'], errors: []})
    if (url.includes('/products/') && method === 'PUT') return jsonResponse(lastWrite || product)
    if (url.includes('/products/') && method === 'DELETE') return jsonResponse({}, 204)
    throw new Error(`unexpected ${method} ${url}`)
  })
}

describe('产品资料工作区', () => {
  beforeEach(() => { global.fetch = vi.fn() })
  afterEach(() => { cleanup(); vi.restoreAllMocks() })

  it('列出现有产品档案', async () => {
    global.fetch.mockImplementation(routedFetch({items: [product]}))
    render(<Products toast={() => {}}/>)
    await waitFor(() => expect(screen.getByText('TP-E300')).toBeTruthy())
    expect(screen.getByText('ANC 耳机')).toBeTruthy()
    expect(screen.getAllByText('演示数据').length).toBeGreaterThan(0)
  })

  it('新建产品会带上规格与能力', async () => {
    let saved = null
    global.fetch.mockImplementation(async (url, options = {}) => {
      if (url.endsWith('/products') && (options.method || 'GET') === 'GET') return jsonResponse({items: []})
      if (url.endsWith('/products') && options.method === 'POST') {
        saved = JSON.parse(options.body)
        return jsonResponse(product, 201)
      }
      return jsonResponse({items: [product]})
    })
    render(<Products toast={() => {}}/>)
    await screen.findByText('还没有产品档案')

    await userEvent.click(screen.getByRole('button', {name: /新建产品/}))
    await userEvent.type(screen.getByPlaceholderText('TP-E300'), 'TP-NEW')
    await userEvent.type(screen.getByPlaceholderText('ANC 无线耳机'), '新款耳机')
    await userEvent.type(screen.getByPlaceholderText('驱动单元:10mm;续航:6 小时'), '降噪:ANC;续航:8 小时')
    await userEvent.type(screen.getByPlaceholderText('CE;RoHS'), 'CE;RoHS')
    await userEvent.click(screen.getByRole('button', {name: /保存产品档案/}))

    await waitFor(() => expect(saved).not.toBeNull())
    expect(saved.sku).toBe('TP-NEW')
    expect(saved.specifications).toEqual({降噪: 'ANC', 续航: '8 小时'})
    expect(saved.capabilities.certifications).toEqual(['CE', 'RoHS'])
  })

  it('CSV 导入展示新增与跳过', async () => {
    global.fetch.mockImplementation(routedFetch({items: []}))
    render(<Products toast={() => {}}/>)
    await screen.findByText('还没有产品档案')

    await userEvent.type(screen.getByPlaceholderText(/sku,name,moq/), 'sku,name,moq\nTP-X,耳机,100\n')
    await userEvent.click(screen.getByRole('button', {name: /^导入$/}))

    await waitFor(() => expect(screen.getByText(/新增 1 条/)).toBeTruthy())
    expect(screen.getByText(/跳过已存在：TP-DUP/)).toBeTruthy()
  })

  it('空状态引导建档', async () => {
    global.fetch.mockImplementation(routedFetch({items: []}))
    render(<Products toast={() => {}}/>)
    await waitFor(() => expect(screen.getByText(/还没有产品档案/)).toBeTruthy())
  })
})
