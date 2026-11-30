import {useState} from 'react'
import {
  BookOpen, Check, CircleNotch, MagnifyingGlass, Plus, Quotes, ShieldCheck, Sparkle, Warning, X,
} from '@phosphor-icons/react'

const SOURCE_CATEGORY_LABELS = {
  CUSTOMER_INQUIRY: '客户询盘',
  ENTERPRISE: '企业内部资料',
  ZHIHU: '知乎社区',
  OFFICIAL: '官方来源',
  OVERSEAS: '海外公开资料',
}
const STATUS_TONE = {CONFIRMED: 'green', INFERRED: 'blue', NEEDS_CONFIRMATION: 'amber', INSUFFICIENT_DATA: 'amber', UNAVAILABLE: 'amber'}
const INSIGHT_STATUSES = ['CONFIRMED', 'INFERRED', 'NEEDS_CONFIRMATION', 'INSUFFICIENT_DATA']
const EMPTY_MANUAL = {title: '', content: '', source_category: 'CUSTOMER_INQUIRY'}
const EMPTY_INSIGHT = {statement: '', status: 'INFERRED', evidence_ids: []}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function Title({cn, en, sub, children}) {
  return <div className="title"><div><h2>{cn} <span>{en}</span></h2><p>{sub}</p></div>{children}</div>
}

function Block({title, extra}) {
  return <div className="block"><h3>{title}</h3>{extra}</div>
}

export function Knowledge({state, questions, setQuestions, toast, onOpenDrawer, zhihuEnabled, setZhihuEnabled}) {
  const {evidence, insights, researching, error, reload} = state
  const [newQuestion, setNewQuestion] = useState('')
  const [manual, setManual] = useState(EMPTY_MANUAL)
  const [insight, setInsight] = useState(EMPTY_INSIGHT)
  const [busy, setBusy] = useState('')

  const handleResearch = async () => {
    if (!questions.length) {
      toast('请先添加业务问题')
      return
    }
    setBusy('research')
    const outcomes = await state.research(questions)
    const captured = outcomes.filter(item => item.outcome?.status === 'CAPTURED').length
    const unavailable = outcomes.filter(item => item.outcome?.status === 'UNAVAILABLE').length
    const failed = outcomes.length - captured - unavailable
    if (captured) toast(`已采集 ${captured} 条证据`)
    if (unavailable) toast(`${unavailable} 个问题的研究来源当前不可用`)
    if (failed) toast(`${failed} 个问题研究失败，可重试`)
    setBusy('')
  }

  const handleAddManual = async () => {
    if (!manual.title.trim() || !manual.content.trim()) {
      toast('请填写证据标题与内容')
      return
    }
    setBusy('manual')
    try {
      await state.addManual({...manual, captured_by: 'local-user'})
      setManual(EMPTY_MANUAL)
      toast('手工证据已保存')
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  const toggleInsightEvidence = evidenceId => {
    setInsight(current => ({
      ...current,
      evidence_ids: current.evidence_ids.includes(evidenceId)
        ? current.evidence_ids.filter(id => id !== evidenceId)
        : [...current.evidence_ids, evidenceId],
    }))
  }

  const handleCreateInsight = async () => {
    if (!insight.statement.trim()) {
      toast('请填写洞察结论')
      return
    }
    if (!insight.evidence_ids.length) {
      toast('请至少关联一条证据')
      return
    }
    setBusy('insight')
    try {
      await state.createInsight({
        statement: insight.statement.trim(),
        status: insight.status,
        evidence_links: insight.evidence_ids.map(evidence_id => ({evidence_id, support_type: 'SUPPORTS'})),
      })
      setInsight(EMPTY_INSIGHT)
      toast('洞察已保存')
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  return <section className="screen">
    <Title cn="知识研究" en="Knowledge Intelligence" sub="从业务问题到证据、洞察与行动">
      <label className="toggle">
        <input type="checkbox" checked={zhihuEnabled} onChange={e => setZhihuEnabled(e.target.checked)}/>
        <i/>知乎演示数据源
      </label>
    </Title>
    <div className="demobanner">
      <Warning/>
      <b>来源边界</b> 知乎实时接入为 NO-GO；当前仅使用标记为 DEMO 的演示来源与手工导入证据。
    </div>
    {error && <div className="formerror" role="alert"><Warning/>{error}<button className="textbutton" onClick={reload}>重试</button></div>}
    <div className="questions">
      <Block title="业务问题" extra={<Pill t="blue"><Sparkle/>AI 推荐</Pill>}/>
      {questions.map((question, index) => <div className="question" key={question + index}>
        <span>{index + 1}</span>
        <input value={question} onChange={e => setQuestions(value => value.map((item, i) => i === index ? e.target.value : item))}/>
        <button onClick={() => setQuestions(value => value.filter((_, i) => i !== index))} aria-label={`删除问题 ${index + 1}`}><X/></button>
      </div>)}
      <div className="qadd">
        <input value={newQuestion} onChange={e => setNewQuestion(e.target.value)} placeholder="添加业务问题"/>
        <button className="secondary" onClick={() => {if (newQuestion.trim()) {setQuestions(value => [...value, newQuestion.trim()]); setNewQuestion('')}}}><Plus/>添加</button>
        <button className="primary" disabled={!zhihuEnabled || Boolean(busy)} onClick={handleResearch}>
          {busy === 'research' ? <CircleNotch className="spin"/> : <MagnifyingGlass/>}{busy === 'research' ? '研究中' : '开始研究'}
        </button>
      </div>
    </div>
    {!zhihuEnabled && <div className="empty"><BookOpen/><h3>知乎演示数据源已关闭</h3><p>手工导入证据与企业资料仍可使用。</p><button className="secondary" onClick={() => setZhihuEnabled(true)}>重新启用</button></div>}
    <Block title={`证据列表 · ${evidence.length} 条`} extra={<button onClick={onOpenDrawer}>查看证据抽屉</button>}/>
    {evidence.length === 0
      ? <div className="empty"><BookOpen/><h3>尚无证据</h3><p>执行研究或手工导入证据，证据会保存快照与来源信息。</p></div>
      : <div className="results">{evidence.map(item => <article key={item.id}>
          <small>
            <Quotes/> {SOURCE_CATEGORY_LABELS[item.source_category] || item.source_category}
            <Pill>{item.provider_mode}</Pill>
            {item.is_demo && <Pill>DEMO</Pill>}
            {item.snapshot_verified && <Pill t="green">快照已校验</Pill>}
          </small>
          <h3>{item.title}</h3>
          <p>{item.captured_text.slice(0, 220)}{item.captured_text.length > 220 ? '…' : ''}</p>
          <footer>
            <span>采集：{new Date(item.captured_at).toLocaleString()}</span>
            <span>哈希 {item.content_hash.slice(0, 8)}</span>
            {item.canonical_url && <a href={item.canonical_url} target="_blank" rel="noreferrer">原始链接</a>}
          </footer>
        </article>)}</div>}
    <div className="manualevidence">
      <Block title="手工导入证据"/>
      <input placeholder="证据标题" value={manual.title} onChange={e => setManual({...manual, title: e.target.value})}/>
      <textarea placeholder="粘贴证据正文或摘要" value={manual.content} onChange={e => setManual({...manual, content: e.target.value})}/>
      <div className="manualactions">
        <select value={manual.source_category} onChange={e => setManual({...manual, source_category: e.target.value})}>
          {Object.entries(SOURCE_CATEGORY_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <button className="primary" disabled={busy === 'manual'} onClick={handleAddManual}>{busy === 'manual' ? <CircleNotch className="spin"/> : <Check/>}保存证据</button>
      </div>
    </div>
    <Block title={`业务洞察 · ${insights.length} 条`}/>
    {insights.length === 0
      ? <div className="empty"><Sparkle/><h3>尚无洞察</h3><p>基于已保存证据记录第一条业务洞察。</p></div>
      : <div className="insights">{insights.map(item => <article key={item.id}>
          <div className="insighthead">
            <Pill t={STATUS_TONE[item.status]}>{item.status}</Pill>
            <Pill>{item.origin}</Pill>
            <span>关联证据 {item.evidence_links.length} 条</span>
          </div>
          <p>{item.statement}</p>
          <small>revision {item.revision} · {new Date(item.created_at).toLocaleString()}</small>
        </article>)}</div>}
    <div className="insightform">
      <Block title="记录洞察"/>
      <textarea placeholder="基于证据得出的一条业务结论" value={insight.statement} onChange={e => setInsight({...insight, statement: e.target.value})}/>
      <div className="insightformrow">
        <select value={insight.status} onChange={e => setInsight({...insight, status: e.target.value})}>
          {INSIGHT_STATUSES.map(status => <option key={status}>{status}</option>)}
        </select>
        <button className="primary" disabled={busy === 'insight'} onClick={handleCreateInsight}>{busy === 'insight' ? <CircleNotch className="spin"/> : <Check/>}保存洞察</button>
      </div>
      <div className="evidencepick">
        {evidence.map(item => <label key={item.id}>
          <input type="checkbox" checked={insight.evidence_ids.includes(item.id)} onChange={() => toggleInsightEvidence(item.id)}/>
          {item.title}
        </label>)}
        {evidence.length === 0 && <small>先保存证据，再关联到洞察。</small>}
      </div>
    </div>
    <Block title="Evidence-to-Action" extra={<ShieldCheck/>}/>
    <div className="eta">
      <div><small>Business Question</small><b>{questions[0] || '尚未添加业务问题'}</b></div>
      <span>→</span>
      <div><small>Evidence</small><b>{evidence.length} 条 · 多类来源</b></div>
      <span>→</span>
      <div><small>Business Insight</small><b>{insights.length ? `${insights.length} 条已记录` : '尚未记录'}</b></div>
      <span>→</span>
      <div className="focus"><small>Recommended Action</small><b>{insights.length ? '查看洞察并打开商务回复' : '先研究证据并记录洞察'}</b></div>
    </div>
  </section>
}
