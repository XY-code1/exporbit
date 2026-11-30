import React from 'react'
import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, fireEvent, render, screen, waitFor} from '@testing-library/react'
import {App} from '../src/App'
import {inquiryApi} from '../src/api/inquiries'
import {productApi} from '../src/api/products'
import {evidenceApi} from '../src/api/evidence'
import {communicationApi} from '../src/api/communications'

vi.mock('../src/api/inquiries', () => ({inquiryApi: {
  list: vi.fn(), get: vi.fn(), create: vi.fn(), update: vi.fn(),
  latestExtraction: vi.fn(), extractionHistory: vi.fn(), extract: vi.fn(),
}}))

vi.mock('../src/api/products', () => ({productApi: {
  list: vi.fn(), create: vi.fn(), listMatches: vi.fn(), addMatch: vi.fn(), updateMatch: vi.fn(), deleteMatch: vi.fn(),
}}))

vi.mock('../src/api/evidence', () => ({evidenceApi: {
  providers: vi.fn(), list: vi.fn(), captureManual: vi.fn(), captureProvider: vi.fn(),
  detail: vi.fn(), insights: vi.fn(), createInsight: vi.fn(), provenance: vi.fn(),
}}))

vi.mock('../src/api/communications', () => ({communicationApi: {
  list: vi.fn(), ensure: vi.fn(), get: vi.fn(), generate: vi.fn(), versions: vi.fn(),
  saveVersion: vi.fn(), restoreVersion: vi.fn(), confirm: vi.fn(), revoke: vi.fn(),
}}))

const inquiry = id => ({
  id, customer_name: `Customer ${id}`, subject: `RFQ ${id}`, raw_text: `Original ${id}`,
  workflow_status: 'NEW', source_type: 'TEXT', created_at: '2026-11-18T05:00:00Z', revision: 1,
  extracted_fields: {quantity: {value: '1000 units', status: 'INFERRED', origin: 'AI'}},
})

beforeEach(() => {
  vi.resetAllMocks()
  inquiryApi.list.mockResolvedValue({items: [inquiry('inq-1')]})
  inquiryApi.get.mockImplementation(async id => inquiry(id))
  inquiryApi.latestExtraction.mockResolvedValue(null)
  inquiryApi.extractionHistory.mockResolvedValue({items: [], total: 0})
  inquiryApi.update.mockImplementation(async (id, payload) => ({...inquiry(id), revision: 2, ...payload}))
  productApi.list.mockResolvedValue({items: []})
  productApi.listMatches.mockResolvedValue({items: []})
  evidenceApi.list.mockResolvedValue({items: []})
  evidenceApi.insights.mockResolvedValue({items: []})
  evidenceApi.providers.mockResolvedValue({items: []})
  communicationApi.ensure.mockResolvedValue({
    id: 'comm-1', inquiry_id: 'inq-1', purpose: '澄清需求并推进报价', status: 'DRAFT',
    current_version: null, revision: 1, created_at: '2026-11-30T00:00:00Z', updated_at: '2026-11-30T00:00:00Z',
  })
  communicationApi.versions.mockResolvedValue({items: []})
})
afterEach(cleanup)

describe('inquiry editing', () => {
  it('saves field edits with the current revision', async () => {
    render(<App/>)
    expect(await screen.findByRole('heading', {name: /RFQ inq-1/})).toBeTruthy()

    fireEvent.click(screen.getByRole('button', {name: /编辑询盘/}))
    fireEvent.change(screen.getByDisplayValue('RFQ inq-1'), {target: {value: 'Updated subject'}})
    fireEvent.change(screen.getByDisplayValue('1000 units'), {target: {value: '800 套'}})
    fireEvent.click(screen.getByRole('button', {name: '保存修改'}))

    await waitFor(() => expect(inquiryApi.update).toHaveBeenCalled())
    const [id, payload, revision] = inquiryApi.update.mock.calls[0]
    expect(id).toBe('inq-1')
    expect(revision).toBe(1)
    expect(payload.subject).toBe('Updated subject')
    expect(payload.extracted_fields.quantity).toEqual({value: '800 套', status: 'INFERRED'})
  })

  it('surfaces a revision conflict instead of failing silently', async () => {
    inquiryApi.update.mockRejectedValue(
      Object.assign(new Error('Inquiry was modified by another request'), {code: 'REVISION_CONFLICT'}),
    )
    render(<App/>)
    expect(await screen.findByRole('heading', {name: /RFQ inq-1/})).toBeTruthy()

    fireEvent.click(screen.getByRole('button', {name: /编辑询盘/}))
    fireEvent.change(screen.getByDisplayValue('RFQ inq-1'), {target: {value: 'Stale'}})
    fireEvent.click(screen.getByRole('button', {name: '保存修改'}))

    expect(await screen.findByText(/revision 冲突/)).toBeTruthy()
  })
})
