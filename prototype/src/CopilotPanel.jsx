import {useEffect, useRef, useState} from 'react'
import {
  ArrowsOutLineHorizontal, Brain, CaretDoubleRight, CaretLeft, ChatCircleDots,
  CircleNotch, Compass, Lightbulb, MagnifyingGlass, PaperPlaneTilt, Warning,
} from '@phosphor-icons/react'
import {ActionsPanel} from './ActionsPanel'

const MIN_WIDTH = 320
const MAX_WIDTH = 520

function clamp(value) {
  return Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, value))
}

function Status({tone = 'neutral', children}) {
  return <span className={`copilot-status ${tone}`}>{children}</span>
}

export function CopilotPanel({
  inquiryId,
  current,
  extraction,
  extractionState,
  researchState,
  evidenceCount,
  insights,
  onOpenEvidence,
  onOpenReply,
  onNavigate,
}) {
  const [open, setOpen] = useState(() => localStorage.getItem('exporbit_copilot_open') !== 'false')
  const [width, setWidth] = useState(() => clamp(Number(localStorage.getItem('exporbit_copilot_width')) || 376))
  const [mode, setMode] = useState('copilot')
  const [draft, setDraft] = useState('')
  const drag = useRef(null)

  useEffect(() => localStorage.setItem('exporbit_copilot_open', String(open)), [open])
  useEffect(() => localStorage.setItem('exporbit_copilot_width', String(width)), [width])
  useEffect(() => setDraft(''), [inquiryId])

  const beginResize = event => {
    event.preventDefault()
    drag.current = {startX: event.clientX, startWidth: width}
    document.body.classList.add('is-resizing-copilot')
    const move = moveEvent => setWidth(clamp(drag.current.startWidth + drag.current.startX - moveEvent.clientX))
    const stop = () => {
      drag.current = null
      document.body.classList.remove('is-resizing-copilot')
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
  }

  if (!open || !inquiryId) return <button className={`copilot-rail ${!inquiryId ? 'idle' : ''}`} onClick={() => inquiryId && setOpen(true)} aria-label={inquiryId ? '展开 AI Copilot' : '选择询盘后可使用 AI Copilot'} title={inquiryId ? '展开 AI Copilot' : '请先选择询盘'}>
    <Brain weight="duotone"/><span>AI Copilot</span><CaretLeft/>
  </button>

  const busy = extractionState.loading || extractionState.extracting || researchState.loading || researchState.researching
  const error = extractionState.error || researchState.error
  const latestRun = researchState.runs?.[0]

  return <aside className="copilot" style={{'--copilot-width': `${width}px`}} aria-label="AI Copilot">
    <button className="copilot-resizer" onPointerDown={beginResize} aria-label="调整 AI Copilot 宽度" title="拖动调整宽度">
      <ArrowsOutLineHorizontal/>
    </button>
    <div className="copilot-head">
      <div className="copilot-title"><span><Brain weight="duotone"/></span><div><b>AI Copilot</b><small>上下文业务副驾驶</small></div></div>
      <button className="iconbutton" onClick={() => setOpen(false)} aria-label="收起 AI Copilot"><CaretDoubleRight/></button>
    </div>
    <div className="copilot-modes" role="tablist">
      <button className={mode === 'copilot' ? 'active' : ''} onClick={() => setMode('copilot')}>副驾驶</button>
      <button className={mode === 'actions' ? 'active' : ''} onClick={() => setMode('actions')}>业务行动</button>
    </div>

    {mode === 'actions' ? <div className="copilot-scroll copilot-actions">
      <ActionsPanel
        inquiryId={inquiryId}
        insights={insights}
        evidenceCount={evidenceCount}
        onOpenEvidence={onOpenEvidence}
        onOpenReply={onOpenReply}
      />
    </div> : <>
      <div className="copilot-scroll">
        <>
          <section className="context-card">
            <div className="context-eyebrow"><span>当前询盘</span><Status tone="live">DATABASE</Status></div>
            <h3>{current[0]}</h3>
            <p>{current[1]}</p>
            <small>{current[4]}</small>
          </section>

          {busy && <div className="copilot-feedback loading"><CircleNotch className="spin"/><div><b>正在同步实际任务状态</b><small>状态来自当前后端请求，不使用模拟计时器。</small></div></div>}
          {error && <div className="copilot-feedback error"><Warning/><div><b>部分上下文不可用</b><small>{error}</small></div></div>}

          <section className="copilot-section">
            <div className="copilot-section-head"><b>工作上下文</b><small>随询盘更新</small></div>
            <div className="copilot-facts">
              <div><span>需求理解</span><Status tone={extraction?.extraction_status === 'SUCCESS' ? 'success' : extractionState.error ? 'error' : 'neutral'}>{extraction?.extraction_status || '未分析'}</Status></div>
              <div><span>研究任务</span><Status tone={latestRun?.status === 'SUCCESS' ? 'success' : latestRun?.status === 'FAILED' ? 'error' : latestRun ? 'warning' : 'neutral'}>{latestRun?.status || '未运行'}</Status></div>
              <div><span>已确认依据</span><strong>{evidenceCount}</strong></div>
              <div><span>业务洞察</span><strong>{insights.length}</strong></div>
            </div>
          </section>

          <section className="copilot-section">
            <div className="copilot-section-head"><b>建议操作</b><small>真实页面入口</small></div>
            <div className="copilot-suggestions">
              <button onClick={() => onNavigate('snapshot')}><Lightbulb/><span><b>核对需求字段</b><small>确认 AI 推断与待补充信息</small></span></button>
              <button onClick={() => onNavigate('knowledge')}><MagnifyingGlass/><span><b>继续业务研究</b><small>查看问题、候选与来源状态</small></span></button>
              <button onClick={onOpenReply}><PaperPlaneTilt/><span><b>准备商务回复</b><small>基于已确认依据进入编辑器</small></span></button>
            </div>
          </section>

          <section className="copilot-section copilot-note">
            <ChatCircleDots/><div><b>对话能力尚未接入</b><p>输入会保留在当前浏览器，但不会伪装成后端 AI 结果。</p></div>
          </section>
        </>
      </div>
      <form className="copilot-composer" onSubmit={event => event.preventDefault()}>
        <textarea value={draft} onChange={event => setDraft(event.target.value)} placeholder={inquiryId ? '记录想让 Copilot 处理的问题…' : '请先选择询盘'} disabled={!inquiryId}/>
        <div><small>{draft ? '草稿已在当前界面保留' : '不会自动发送或生成结果'}</small><button disabled title="对话 API 尚未接入"><PaperPlaneTilt/></button></div>
      </form>
    </>}
  </aside>
}
