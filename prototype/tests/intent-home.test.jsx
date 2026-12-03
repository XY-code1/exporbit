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

describe('询盘工作台空状态', () => {
  afterEach(() => cleanup())

  it('只突出导入询盘这个首要任务', () => {
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop} onOpen={noop}/>)
    expect(screen.getByText('开始处理第一封海外询盘')).toBeTruthy()
    expect(screen.getByText('支持粘贴邮件、PDF、EML、图片和手动录入')).toBeTruthy()
    expect(screen.getByText('需要继续处理')).toBeTruthy()
    expect(screen.queryByText('研究一个目标市场')).toBeNull()
  })

  it('只列出待回复/待补充的跟进项', () => {
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop} onOpen={noop}/>)
    expect(screen.getByText('Nordlicht GmbH')).toBeTruthy()
    expect(screen.getByText('Buyer B')).toBeTruthy()
    expect(screen.queryByText('Buyer C')).toBeNull()
  })

  it('导入按钮触发导入', async () => {
    const onImport = vi.fn()
    render(<IntentHome inquiries={[]} loading={false} onImport={onImport} onOpen={noop}/>)
    await userEvent.click(screen.getByRole('button', {name: /新建询盘/}))
    expect(onImport).toHaveBeenCalled()
  })

  it('点击跟进项打开对应询盘', async () => {
    const onOpen = vi.fn()
    render(<IntentHome inquiries={inquiries} loading={false} onImport={noop} onOpen={onOpen}/>)
    await userEvent.click(screen.getByText('Nordlicht GmbH'))
    expect(onOpen).toHaveBeenCalledWith('i1')
  })
})
