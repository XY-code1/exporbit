import {useEffect, useState} from 'react'
import {
  BookOpen, Check, CircleNotch, MagnifyingGlass, Plus, Quotes, ShieldCheck, Sparkle, Warning, X,
} from '@phosphor-icons/react'
import {ResearchPanel} from './ResearchPanel'
import {zhihuApi} from './api/zhihu'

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

export function Knowledge({state, researchState, questions, setQuestions, toast, onOpenDrawer, zhihuEnabled, setZhihuEnabled, inquiryId}) {
  const {evidence, insights, error, reload} = state

  const loadHot = async () => {
    setHotState({loading: true, error: ''})
    try {
      const data = await zhihuApi.hotList(6)
      setHot(data.items || [])
    } catch (e) {
      setHotState({loading: false, error: e.message})
    } finally {
      setHotState(previous => ({...previous, loading: false}))
    }
  }

  useEffect(() => {
    if (zhihuEnabled) loadHot()
  }, [zhihuEnabled])
  const [manual, setManual] = useState(EMPTY_MANUAL)
  const [insight, setInsight] = useState(EMPTY_INSIGHT)
  const [busy, setBusy] = useState('')
  const [hot, setHot] = useState([])
  const [hotState, setHotState] = useState({loading: false, error: ''})
  const [draft, setDraft] = useState(null)
  const [draftError, setDraftError] = useState('')
  const [stage, setStage] = useState('questions')
  const sourceStatus = !zhihuEnabled ? 'DEMO' : hotState.loading ? 'CHECKING' : hotState.error ? 'UNAVAILABLE' : 'LIVE'
  const sourceTone = sourceStatus === 'LIVE' ? 'green' : 'amber'
  const stages = [
    ['questions', '1', '业务问题'], ['plan', '2', '研究计划'], ['discovery', '3', '知乎检索'],
    ['evidence', '4', '证据审核'], ['insight', '5', '洞察与行动'],
  ]

  const handleQuestionDraft = async () => {
    if (!inquiryId) {
      toast('请先选择或导入一封询盘')
      return
    }
    setBusy('draft')
    setDraftError('')
    try {
      setDraft(await zhihuApi.questionDraft(inquiryId))
    } catch (e) {
      setDraftError(e.message)
    } finally {
      setBusy('')
    }
  }

  const copyDraft = async () => {
    try {
      await navigator.clipboard.writeText(`${draft.title}\n\n${draft.body}`)
      toast('已复制提问草稿')
    } catch {
      toast('复制失败，请手动选择文本')
    }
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

  return <section className="screen research-workspace">
    <div className="research-hero">
      <div className="kanshan-wrap"><img src="/assets/liu-kanshan-official.jpg" alt="知乎官方 IP 刘看山"/></div>
      <div><span className="research-eyebrow"><i className="zhihulogo">知</i> 知乎行业研究</span><h2>看山研究助手</h2><p>围绕当前询盘，把社区经验与公开资料转化为可核验的业务证据。</p><small>知乎官方 IP · 刘看山</small></div>
      <label className="toggle">
        <input type="checkbox" checked={zhihuEnabled} onChange={e => setZhihuEnabled(e.target.checked)}/>
        <i/>{zhihuEnabled ? '实时来源已开启' : 'DEMO 来源'}
      </label>
    </div>
    <nav className="research-steps" aria-label="研究流程">
      {stages.map(([key, number, label]) => <button key={key} className={stage === key ? 'active' : ''} onClick={() => setStage(key)}><span>{number}</span><b>{label}</b></button>)}
    </nav>
    <div className="provider-strip">
      <div><span className="zhihulogo">知</span><b>知乎站内搜索</b><Pill t={sourceTone}>{sourceStatus}</Pill></div>
      <div><MagnifyingGlass/><b>全网搜索</b><Pill t={sourceTone}>{sourceStatus}</Pill></div>
      <p>社区经验不等于官方事实；候选需人工确认后才进入证据链。</p>
    </div>
    {error && <div className="formerror" role="alert"><Warning/>{error}<button className="textbutton" onClick={reload}>重试</button></div>}
    {stage === 'questions' && researchState?.questions?.length === 0 && <div className="research-starter"><div><b>建议先回答这 3 个业务问题</b><p>基于当前 ANC 耳机德国采购询盘生成，添加后可逐条研究。</p></div>{questions.slice(0, 3).map(question => <button key={question} onClick={() => researchState.addQuestion(question)}><Plus/>{question}</button>)}</div>}
    {researchState && <ResearchPanel state={researchState} toast={toast} stage={stage}
      providerCodes={zhihuEnabled ? ['zhihu_live', 'global_search'] : ['zhihu_demo']}/>}
    {stage === 'discovery' && <>
    <div className="zhihuhot">
      <div className="zhihuhothead">
        <b><span className="zhihulogo">知</span> 行业风向 · 出海/跨境热议</b>
        <button className="textbutton" onClick={loadHot} disabled={hotState.loading}>
          {hotState.loading ? <CircleNotch className="spin"/> : '刷新'}
        </button>
      </div>
      {hotState.error
        ? <small>热榜暂不可用：{hotState.error}</small>
        : hot.length === 0
          ? <small>开启「使用实时来源」后展示知乎热榜里的出海/跨境话题。</small>
          : <div className="hotlist">{hot.map(item => <a key={item.Url} href={item.Url} target="_blank" rel="noreferrer">
              <span>{item.Title}</span>
              {item.Summary && <small>{item.Summary}</small>}
            </a>)}</div>}
    </div>

    <div className="askcommunity">
      <div className="askhead">
        <div>
          <b>向知乎社区求助</b>
          <p>询盘里说不清的合规/买家疑难，脱敏后发给社区同行，把社区经验变成你的外援。</p>
        </div>
        <button className="secondary" disabled={busy === 'draft'} onClick={handleQuestionDraft}>
          {busy === 'draft' ? <CircleNotch className="spin"/> : null}生成提问草稿
        </button>
      </div>
      {draftError && <div className="formerror" role="alert"><Warning/>{draftError}</div>}
      {draft && <div className="draftcard">
        <div className="drafthead">
          <b>{draft.title}</b>
          <span>已脱敏 · 发布前请人工复核</span>
        </div>
        <p>{draft.body}</p>
        <div className="drafttopics">{(draft.topics || []).map(topic => <span key={topic}># {topic}</span>)}</div>
        <div className="draftactions">
          <button className="secondary" onClick={copyDraft}><Check/>复制草稿</button>
          <a className="primary" href="https://www.zhihu.com/question/create" target="_blank" rel="noreferrer">
            去知乎发布
          </a>
        </div>
      </div>}
    </div>
    </>}
    {stage === 'evidence' && <>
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
    </>}
    {stage === 'insight' && <>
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
    </>}
  </section>
}
