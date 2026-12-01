import {useState} from 'react'
import {ArrowRight, BookOpen, CircleNotch, EnvelopeSimple, ShieldCheck, Warning} from '@phosphor-icons/react'
import {useActions} from './useActions'

// 与后端 _ALLOWED_TRANSITIONS 保持一致（docs/INQUIRY_WORKSPACE_SPEC.md G.5）。
const TRANSITIONS = {
  PENDING: ['CONFIRMED', 'DISMISSED', 'NEEDS_REVIEW'],
  NEEDS_REVIEW: ['PENDING', 'CONFIRMED', 'DISMISSED'],
  CONFIRMED: ['DISMISSED', 'NEEDS_REVIEW'],
  DISMISSED: ['PENDING', 'NEEDS_REVIEW'],
}
const STATUS_LABEL = {PENDING: '待确认', CONFIRMED: '已确认', DISMISSED: '不采用', NEEDS_REVIEW: '待复核'}
const STATUS_TONE = {PENDING: 'amber', CONFIRMED: 'green', DISMISSED: 'gray', NEEDS_REVIEW: 'blue'}
const OBJECT_LABEL = {CUSTOMER_INQUIRY: '向客户询问', INTERNAL_VERIFY: '内部核实', DEFER: '暂缓'}
const TRANSITION_LABEL = {
  CONFIRMED: '确认',
  DISMISSED: '不采用',
  NEEDS_REVIEW: '标记待复核',
  PENDING: '恢复待确认',
}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function ActionItem({action, busy, onTransition}) {
  const next = TRANSITIONS[action.status] || []
  const internal = action.action_object === 'INTERNAL_VERIFY'
  return <article className={'action' + (internal ? ' internal' : '')}>
    <div className="action-head">
      <b>{action.title}</b>
      <Pill t={STATUS_TONE[action.status] || 'gray'}>{STATUS_LABEL[action.status] || action.status}</Pill>
    </div>
    {action.rationale && <p className="rationale">{action.rationale}</p>}
    <p className="meta">
      {action.action_object && <span>{OBJECT_LABEL[action.action_object] || action.action_object}</span>}
      {action.insight && <span>依据：{action.insight.statement}</span>}
    </p>
    {internal && <p className="note">内部事项，不会进入商务回复。</p>}
    {action.owner_id && <p className="meta">确认人：{action.owner_id}</p>}
    <div className="action-buttons">
      {next.map(status => <button
        key={status}
        className="textbutton"
        disabled={busy === status}
        onClick={() => onTransition(action, status)}>
        {busy === status ? <CircleNotch className="spin"/> : null}{TRANSITION_LABEL[status]}
      </button>)}
    </div>
  </article>
}

export function ActionsPanel({inquiryId, insights = [], evidenceCount = 0, onOpenEvidence, onOpenReply}) {
  const {items, loading, error, reload, transition, create} = useActions(inquiryId)
  const [title, setTitle] = useState('')
  const [insightId, setInsightId] = useState('')
  const [busy, setBusy] = useState('')
  const [notice, setNotice] = useState(null)

  const onCreate = async event => {
    event.preventDefault()
    if (!title.trim() || !insightId) return
    setBusy('create')
    setNotice(null)
    try {
      await create({title: title.trim(), insight_id: insightId, priority: 'MEDIUM', action_object: 'CUSTOMER_INQUIRY'})
      setTitle('')
      setInsightId('')
    } catch (err) {
      setNotice({type: 'error', text: err.message})
    } finally {
      setBusy('')
    }
  }

  const onTransition = async (action, status) => {
    setBusy(status)
    setNotice(null)
    try {
      await transition(action, status)
    } catch (err) {
      // 并发冲突必须可见且可恢复，不能静默失败（与字段编辑一致的处理）。
      setNotice(err.isRevisionConflict
        ? {type: 'conflict', text: '该建议已被其他请求修改，请重新加载后再操作。'}
        : {type: 'error', text: err.message})
    } finally {
      setBusy('')
    }
  }

  return <aside className="actions">
    <h2>下一步</h2>
    {loading && <div className="navstate"><CircleNotch className="spin"/>加载建议行动…</div>}
    {error && <div className="navstate error"><Warning/>{error}<button onClick={reload}>重试</button></div>}
    {!loading && !error && items.length === 0 && <div className="navstate">尚无建议行动。可基于已确认的洞察新建一条。</div>}
    {items.map(action => <ActionItem key={action.id} action={action} busy={busy} onTransition={onTransition}/>)}

    {!loading && !error && insights.length > 0 && <form className="action-create" onSubmit={onCreate}>
      <input
        value={title}
        onChange={e => setTitle(e.target.value)}
        placeholder="建议行动内容"
        aria-label="建议行动内容"/>
      <select value={insightId} onChange={e => setInsightId(e.target.value)} aria-label="依据洞察">
        <option value="">选择依据洞察</option>
        {insights.map(item => <option key={item.id} value={item.id}>{item.statement}</option>)}
      </select>
      <button className="primary wide" disabled={busy === 'create' || !title.trim() || !insightId}>
        {busy === 'create' ? <CircleNotch className="spin"/> : null}新增建议
      </button>
    </form>}

    {notice && <div className="formerror" role="alert">
      <Warning/>{notice.text}
      {notice.type === 'conflict' && <button className="textbutton" onClick={reload}>重新加载</button>}
    </div>}

    <button className="evidence" onClick={onOpenEvidence}><BookOpen/>相关证据 {evidenceCount} 条<ArrowRight/></button>
    <button className="primary wide" onClick={onOpenReply}><EnvelopeSimple/>打开商务回复</button>
    <div className="privacy"><ShieldCheck/><p><b>来源与数据说明</b><br/>行动、产品匹配、证据与回复版本均来自 PostgreSQL；DEMO 资料均有标记。</p></div>
  </aside>
}
