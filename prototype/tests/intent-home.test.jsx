import {afterEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {IntentHome} from '../src/IntentHome.jsx'

const inquiries = [
  ['Nordlicht GmbH', 'ANC 耳机询盘', '待回复', 0, 'i1', 'raw', 'TEXT', '2026-12-01'],
  ['Buyer B', '配件询盘', '待补充', 1, 'i2', 'raw', 'TEXT', '2026-12-01'],
  ['Buyer C', '已处理', '新询盘', 2, 'i3', 'raw', 'TEXT', '2026-12-01'],
]

const noop = () => {}

describe('首页意图入口', () => {
  afterEach(() => cleanup())

  it('给出四个业务意图', () => {
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop}
      onPickList={noop} onOpen={noop} onGoKnowledge={noop}/>)
    expect(screen.getByText('今天你要处理什么？')).toBeTruthy()
    expect(screen.getByText('处理一封新的海外询盘')).toBeTruthy()
    expect(screen.getByText('了解一个海外客户')).toBeTruthy()
    expect(screen.getByText('研究一个目标市场')).toBeTruthy()
    expect(screen.getByText('继续跟进已有客户')).toBeTruthy()
  })

  it('只列出待回复/待补充的跟进项', () => {
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop}
      onPickList={noop} onOpen={noop} onGoKnowledge={noop}/>)
    expect(screen.getByText('Nordlicht GmbH')).toBeTruthy()
    expect(screen.getByText('Buyer B')).toBeTruthy()
    expect(screen.queryByText('Buyer C')).toBeNull()
  })

  it('导入按钮触发导入', async () => {
    const onImport = vi.fn()
    render(<IntentHome inquiries={[]} loading={false} onImport={onImport}
      onPickList={noop} onOpen={noop} onGoKnowledge={noop}/>)
    await userEvent.click(screen.getByRole('button', {name: /导入询盘/}))
    expect(onImport).toHaveBeenCalled()
  })

  it('点击跟进项打开对应询盘', async () => {
    const onOpen = vi.fn()
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop}
      onPickList={noop} onOpen={onOpen} onGoKnowledge={noop}/>)
    await userEvent.click(screen.getByText('Nordlicht GmbH'))
    expect(onOpen).toHaveBeenCalledWith('i1')
  })
})
