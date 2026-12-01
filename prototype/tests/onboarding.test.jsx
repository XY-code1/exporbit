import {afterEach, beforeEach, describe, expect, it, vi} from 'vitest'
import {cleanup, render, screen} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import {Onboarding} from '../src/Onboarding.jsx'

describe('首次引导', () => {
  beforeEach(() => localStorage.clear())
  afterEach(() => cleanup())

  it('展示三步上手路径', () => {
    render(<Onboarding onClose={() => {}} onImport={() => {}}/>)
    expect(screen.getByText('① 导入询盘')).toBeTruthy()
    expect(screen.getByText('② 看 AI 提取')).toBeTruthy()
    expect(screen.getByText('③ 用知乎研究')).toBeTruthy()
  })

  it('明确写出知乎官方开放平台能力', () => {
    render(<Onboarding onClose={() => {}} onImport={() => {}}/>)
    expect(screen.getByText(/已接入知乎官方开放平台/)).toBeTruthy()
    expect(screen.getByText(/站内搜索 \+ 全网搜索/)).toBeTruthy()
  })

  it('主按钮触发导入询盘', async () => {
    const onImport = vi.fn()
    render(<Onboarding onClose={() => {}} onImport={onImport}/>)
    await userEvent.click(screen.getByRole('button', {name: /导入第一封询盘/}))
    expect(onImport).toHaveBeenCalled()
  })

  it('可以跳过引导', async () => {
    const onClose = vi.fn()
    render(<Onboarding onClose={onClose} onImport={() => {}}/>)
    await userEvent.click(screen.getByRole('button', {name: '关闭引导'}))
    expect(onClose).toHaveBeenCalled()
  })
})
