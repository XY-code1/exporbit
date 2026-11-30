import {useEffect, useRef, useState} from 'react'
import {inquiryApi} from './api/inquiries'
import {useInquiryExtractions} from './useInquiryExtractions'
import {useInquiryEvidence} from './useInquiryEvidence'
import {useProductMatches} from './useProductMatches'
import {useCommunication} from './useCommunication'
import {useStored} from './useStored'
import {InquiryImportModal} from './InquiryImport'
import {ProductMatching} from './ProductMatching'
import {Knowledge} from './Knowledge'
import {Reply} from './Reply'
import {EvidenceDrawer} from './EvidenceDrawer'
import {
  ArrowRight, BookOpen, CheckCircle, CircleNotch, EnvelopeSimple, MagnifyingGlass, PencilSimple, Plus,
  ShieldCheck, SlidersHorizontal, Sparkle, Warning,
} from '@phosphor-icons/react'

const cn = {READY_TO_REPLY: '待回复', ANALYZING: '分析中', NEEDS_INFORMATION: '待补充', NEW: '新询盘'}
const DEFAULT_QUESTIONS = [
  '德国消费电子采购商常见 OEM 合作要求',
  'ANC 耳机出口需要核实的合规事项',
  '首次报价前需要确认哪些商务条件',
]

export function resolveActiveInquiryId(mapped, currentActive, preferredId, selectionChanged = false) {
  if (selectionChanged) return mapped.some(item => item[4] === currentActive) ? currentActive : null
  const selectedId = preferredId || currentActive
  return mapped.some(item => item[4] === selectedId) ? selectedId : mapped[0]?.[4] || null
}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function Header() {
  return <header>
    <div className="brand"><b>T</b><strong>Exporbit</strong><span>AI 跨境贸易助手</span></div>
    <div className="meta">API Connected Prototype · 2026-11-30 <i>T</i></div>
  </header>
}

function Nav({openImport, active, setActive, toast, inquiries, loading, error, reload}) {
  const [q, setQ] = useState('')
  const [f, setF] = useState('全部')
  const list = inquiries.filter(x => (x[0] + x[1]).toLowerCase().includes(q.toLowerCase()) && (f === '全部' || x[2] === f))
  return <aside className="nav">
    <h3><EnvelopeSimple/> 询盘工作台</h3>
    <button className="primary wide" onClick={openImport}><Plus/>新建询盘</button>
    <label className="search"><MagnifyingGlass/><input value={q} onChange={e => setQ(e.target.value)} placeholder="搜索客户、主题或关键词"/></label>
    <div className="filter">
      <select value={f} onChange={e => setF(e.target.value)}>
        <option>全部</option><option>待回复</option><option>分析中</option><option>待补充</option><option>新询盘</option>
      </select>
      <button onClick={() => toast('时间筛选已使用默认最近 7 天')}><SlidersHorizontal/></button>
    </div>
    <small className="listhead">真实数据库 · {list.length} 条</small>
    {loading
      ? <div className="navstate"><CircleNotch className="spin"/>加载询盘…</div>
      : error
        ? <div className="navstate error"><Warning/>{error}<button onClick={reload}>重试</button></div>
        : list.length === 0
          ? <div className="navstate"><EnvelopeSimple/>暂无询盘</div>
          : list.map(x => <button className={'inq ' + (active === x[4] ? 'active' : '')} onClick={() => setActive(x[4])} key={x[4]}>
              <b>{x[0]}</b><span>{x[1]}</span>
              <Pill t={x[2] === '待回复' ? 'green' : x[2] === '待补充' ? 'amber' : 'blue'}>{x[2]}</Pill>
            </button>)}
  </aside>
}

function WorkHead({tab, setTab, current}) {
  return <>
    <div className="workhead">
      <div>
        <small>询盘工作台 / 询盘详情</small>
        <h1>{current[0]}</h1>
        <h4>{current[1]} <Pill t={current[2] === '待补充' ? 'amber' : 'blue'}>{current[2]}</Pill></h4>
        <p>来源：PostgreSQL · {current[7] ? new Date(current[7]).toLocaleString() : '尚未创建'} · {current[4] || '—'}</p>
      </div>
      <div className="ai"><ShieldCheck/> POC-02 <span>DeepSeek 结构化提取已启用</span></div>
    </div>
    <nav className="tabs">
      {[['snapshot', '业务概览'], ['match', '产品匹配'], ['knowledge', '知识研究'], ['reply', '商务回复']].map(x =>
        <button className={tab === x[0] ? 'active' : ''} onClick={() => setTab(x[0])} key={x[0]}>{x[1]}</button>)}
    </nav>
  </>
}

function Title({cn: cnTitle, en, sub, children}) {
  return <div className="title"><div><h2>{cnTitle} <span>{en}</span></h2><p>{sub}</p></div>{children}</div>
}

function Block({title, extra}) {
  return <div className="block"><h3>{title}</h3>{extra}</div>
}

const EDIT_STATUSES = ['CONFIRMED', 'INFERRED', 'NEEDS_CONFIRMATION', 'INSUFFICIENT_DATA', 'UNAVAILABLE']
const WORKFLOW_STATUSES = ['NEW', 'ANALYZING', 'NEEDS_INFORMATION', 'READY_TO_REPLY', 'COMPLETED', 'FAILED']

function Snapshot({current, extraction, extractionLoading, extracting, extractError, onExtract, onReload, onSaveEdits, onReloadEdits, toast, isHistorical = false}) {
  const statusTone = s => s === 'CONFIRMED' ? 'green' : s === 'INFERRED' ? 'blue' : 'amber'
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(null)
  const [saving, setSaving] = useState(false)
  const [conflict, setConflict] = useState('')

  const startEdit = () => {
    setDraft({
      subject: current[1],
      workflow_status: current[10] || 'NEW',
      fields: Object.fromEntries(Object.entries(current[9] || {}).map(([key, field]) => [key, {value: field.value ?? '', status: field.status}])),
    })
    setConflict('')
    setEditing(true)
  }

  const saveEdit = async () => {
    const payload = {extracted_fields: {}}
    if (draft.subject !== current[1]) payload.subject = draft.subject
    if (draft.workflow_status !== current[10]) payload.workflow_status = draft.workflow_status
    for (const [key, field] of Object.entries(draft.fields)) {
      payload.extracted_fields[key] = {value: field.value, status: field.status}
    }
    if (!payload.subject && !payload.workflow_status && !Object.keys(payload.extracted_fields).length) {
      toast('没有需要保存的修改')
      return
    }
    setSaving(true)
    setConflict('')
    try {
      await onSaveEdits(current[4], payload, current[8])
      setEditing(false)
      toast('询盘已更新')
    } catch (e) {
      if (e.code === 'REVISION_CONFLICT') {
        setConflict('该询盘已被其他操作更新（revision 冲突），请重新加载后再编辑。')
        onReloadEdits?.()
      } else {
        setConflict(e.message)
      }
    } finally {
      setSaving(false)
    }
  }

  const data = extraction?.structured_data
  const rows = data ? [
    ['客户/公司', data.customer.company_name],
    ['联系人', data.customer.customer_name],
    ['邮箱', data.customer.email],
    ['国家', data.customer.country],
    ['目标市场', data.business.target_market],
    ['期望交期', data.business.expected_delivery],
    ['目标价格', data.business.target_price],
    ['采购意图', data.business.purchasing_intent],
  ] : []
  return <section className="screen">
    <Title cn="业务概览" en="Business Snapshot" sub="真实询盘原文与 DeepSeek 结构化提取">
      {editing
        ? <button key="cancel" className="secondary" onClick={() => setEditing(false)}>取消编辑</button>
        : <button key="edit" className="secondary" onClick={startEdit}><PencilSimple/>编辑询盘</button>}
      <button key="extract" className="primary" disabled={extracting || extractionLoading} onClick={onExtract}>
        {extracting ? <CircleNotch className="spin"/> : <Sparkle/>}{extracting ? 'AI 分析中' : '运行 AI 提取'}
      </button>
    </Title>
    {editing && <div className="editpanel">
      <div className="editrow">
        <label>主题<input value={draft.subject} onChange={e => setDraft({...draft, subject: e.target.value})}/></label>
        <label>状态
          <select value={draft.workflow_status} onChange={e => setDraft({...draft, workflow_status: e.target.value})}>
            {WORKFLOW_STATUSES.map(status => <option key={status}>{status}</option>)}
          </select>
        </label>
      </div>
      <div className="editfields">
        {Object.keys(draft.fields).length === 0
          ? <small>尚无提取字段；运行 AI 提取后可在此人工修订。</small>
          : Object.entries(draft.fields).map(([key, field]) => <div className="editfield" key={key}>
              <b>{key}</b>
              <input value={field.value} onChange={e => setDraft({...draft, fields: {...draft.fields, [key]: {...field, value: e.target.value}}})}/>
              <select value={field.status} onChange={e => setDraft({...draft, fields: {...draft.fields, [key]: {...field, status: e.target.value}}})}>
                {EDIT_STATUSES.map(status => <option key={status}>{status}</option>)}
              </select>
            </div>)}
      </div>
      {conflict && <div className="formerror" role="alert"><Warning/>{conflict}<button className="textbutton" onClick={onReloadEdits}>重新加载</button></div>}
      <div className="editactions">
        <button className="primary" disabled={saving} onClick={saveEdit}>{saving ? <CircleNotch className="spin"/> : null}{saving ? '保存中…' : '保存修改'}</button>
      </div>
    </div>}
    <div className="summary"><EnvelopeSimple/><div><b>原始询盘（保持不变）</b><p>{current[5]}</p></div></div>
    {extractError && <div className="formerror" role="alert"><Warning/>{extractError}<button className="textbutton" onClick={onReload}>重新读取</button></div>}
    {data ? <>
      <div className="notice"><ShieldCheck/><b>{isHistorical ? '历史 AI 提取' : '真实 AI 提取'}</b><Pill t="blue">{extraction.provider} · {extraction.model}</Pill><span>提取记录 {extraction.extraction_id}</span></div>
      <div className="facts">{rows.map(([label, field]) => <div key={label}><b>{label}</b><span>{field.value ?? '—'}</span><Pill t={statusTone(field.status)}>{field.status}</Pill></div>)}</div>
      <Block title={`产品需求 · ${data.products.length} 项`}/>
      <div className="productnotes">{data.products.map((product, i) => <article key={i}>
        <h3>{product.product_type.value || `产品 ${i + 1}`} <Pill t={statusTone(product.product_type.status)}>{product.product_type.status}</Pill></h3>
        <p>{product.product_description.value || '描述待确认'}</p>
        <p>数量：{product.quantity.value ?? '—'} {product.quantity_unit.value || ''}</p>
        <p>规格：{Object.entries(product.specifications.value || {}).map(([k, v]) => `${k}: ${v}`).join(' · ') || '—'}</p>
        <p>定制：{(product.customization_requirements.value || []).join('、') || '—'}</p>
        <p>认证：{(product.certification_requirements.value || []).join('、') || '—'}</p>
      </article>)}</div>
      <Block title="缺失信息与澄清问题"/>
      <div className="gaps">{data.clarification_questions.map((question, i) => <div key={question}>
        <Warning/><b>{data.missing_fields[i] || '待确认'}</b><span>{question}</span><Pill t="amber">NEEDS_CONFIRMATION</Pill>
      </div>)}</div>
    </> : extractionLoading
      ? <div className="empty"><CircleNotch className="spin"/><h3>正在恢复最近一次提取</h3></div>
      : extraction?.extraction_status === 'FAILED'
        ? <div className="formerror"><Warning/>{isHistorical ? '所选历史记录提取失败：' : '最近一次提取失败：'}{extraction.error_code || 'AI 提取失败'}</div>
        : extractError
          ? <div className="empty"><h3>未能恢复提取记录</h3><p>点击“重新读取”恢复数据库中的记录。</p></div>
          : <div className="empty"><Sparkle/><h3>尚未运行 AI 提取</h3><p>点击“运行 AI 提取”，系统会保存一条新的不可变提取记录。</p></div>}
    <div className="demobanner"><Warning/><b>边界说明</b> 业务概览、产品匹配、知识研究与商务回复均由 API 驱动；来源标记为 DEMO 的内容仅用于演示。</div>
  </section>
}

function ExtractionHistory({items, selectedId, onSelect}) {
  if (!items.length) return null
  return <section className="screen extraction-history">
    <Block title={`提取历史 · ${items.length} 条`}/>
    <div className="extraction-history-list">{items.map((item, index) => <article key={item.extraction_id}>
      <div><b>{item.extraction_status === 'SUCCESS' ? '成功' : '失败'}</b>{index === 0 && <Pill t="blue">最新</Pill>}<span>{item.provider} · {item.model}</span></div>
      <time>{new Date(item.created_at).toLocaleString()}</time>
      <small>记录 ID：{item.extraction_id}</small>
      {item.error_code && <small>错误码：{item.error_code}</small>}
      <button className="textbutton" aria-pressed={selectedId === item.extraction_id} onClick={() => onSelect(item.extraction_id)} aria-label={`查看提取记录 ${item.extraction_id}`}>查看记录</button>
    </article>)}</div>
  </section>
}

function Actions({setTab, drawer, evidenceCount, current}) {
  const [delivery, setDelivery] = useStored('tp_action_delivery', false)
  const [logo, setLogo] = useStored('tp_action_logo', false)
  return <aside className="actions">
    <h2>下一步</h2>
    <div className="priority">
      <ShieldCheck/>
      <div><Pill t="blue">优先处理</Pill><h3>补充当前询盘关键信息</h3><p>原始询盘通过 API 持久化；AI 提取、产品匹配与回复均可按需运行。</p></div>
    </div>
    <label><input type="checkbox" checked={delivery} onChange={e => setDelivery(e.target.checked)}/>确认客户期望的交货日期</label>
    <label><input type="checkbox" checked={logo} onChange={e => setLogo(e.target.checked)}/>确认 Logo 文件与印刷要求</label>
    <button className="evidence" onClick={drawer}><BookOpen/>相关证据 {evidenceCount} 条<ArrowRight/></button>
    <button className="primary wide" onClick={() => setTab('reply')}><EnvelopeSimple/>打开商务回复</button>
    <div className="privacy"><ShieldCheck/><p><b>来源与数据说明</b><br/>询盘、产品匹配、证据与回复版本均来自 PostgreSQL；DEMO 资料均有标记。</p></div>
  </aside>
}

function Import(props) {
  return <InquiryImportModal {...props}/>
}

export function App() {
  const [tab, setTab] = useState('snapshot')
  const [active, setActive] = useStored('exporbit_active_inquiry', null)
  const [inquiries, setInquiries] = useState([])
  const [listLoading, setListLoading] = useState(true)
  const [listError, setListError] = useState('')
  const [detailLoading, setDetailLoading] = useState(false)
  const [importing, setImporting] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [toast, setToast] = useState('')
  const [questions, setQuestions] = useStored('tp_questions', DEFAULT_QUESTIONS)
  const [zhihuEnabled, setZhihuEnabled] = useStored('tp_zhihu_enabled', true)
  const extractionState = useInquiryExtractions(active)
  const evidenceState = useInquiryEvidence(active)
  const matchState = useProductMatches(active)
  const communicationState = useCommunication(active)
  const detailRequestVersion = useRef(0)
  const listRequestVersion = useRef(0)
  const selectionIntentVersion = useRef(0)
  const activeIdRef = useRef(active)
  activeIdRef.current = active
  const [selectedExtractionId, setSelectedExtractionId] = useState(null)
  useEffect(() => {setSelectedExtractionId(null)}, [active, extractionState.latest?.extraction_id])
  const displayExtraction = extractionState.history.find(item => item.extraction_id === selectedExtractionId) || extractionState.latest
  const isHistorical = Boolean(displayExtraction && displayExtraction.extraction_id !== extractionState.latest?.extraction_id)
  const mapInquiry = (x, i = 0) => [
    x.customer_name || '未命名客户', x.subject, cn[x.workflow_status] || x.workflow_status, i, x.id, x.raw_text, x.source_type, x.created_at,
    x.revision, x.extracted_fields, x.workflow_status,
  ]
  const load = async (preferredId = null) => {
    const requestVersion = ++listRequestVersion.current
    const selectionVersion = selectionIntentVersion.current
    detailRequestVersion.current += 1
    setDetailLoading(false)
    setListLoading(true)
    setListError('')
    try {
      const data = await inquiryApi.list()
      if (listRequestVersion.current !== requestVersion) return
      const mapped = data.items.map(mapInquiry)
      const nextActive = resolveActiveInquiryId(mapped, activeIdRef.current, preferredId, selectionIntentVersion.current !== selectionVersion)
      if (nextActive === null) return
      setInquiries(mapped)
      if (nextActive !== activeIdRef.current) {
        activeIdRef.current = nextActive
        setActive(nextActive)
      }
    } catch (e) {
      if (listRequestVersion.current === requestVersion && selectionIntentVersion.current === selectionVersion) setListError(e.message)
    } finally {
      if (listRequestVersion.current === requestVersion) setListLoading(false)
    }
  }
  useEffect(() => {load()}, [])
  const select = async id => {
    selectionIntentVersion.current += 1
    activeIdRef.current = id
    const requestVersion = ++detailRequestVersion.current
    setActive(id)
    setTab('snapshot')
    setDetailLoading(true)
    try {
      const item = await inquiryApi.get(id)
      if (detailRequestVersion.current !== requestVersion) return
      setInquiries(value => value.map((x, i) => x[4] === id ? mapInquiry(item, i) : x))
      pop('询盘详情已从 API 更新')
    } catch (e) {
      if (detailRequestVersion.current === requestVersion) pop(e.message)
    } finally {
      if (detailRequestVersion.current === requestVersion) setDetailLoading(false)
    }
  }
  const runExtraction = async () => {
    setSelectedExtractionId(null)
    const result = await extractionState.extract()
    if (result?.extraction_status === 'SUCCESS') pop('AI 结构化提取已保存')
  }
  const saveEdits = async (id, payload, revision) => {
    const updated = await inquiryApi.update(id, payload, revision)
    setInquiries(list => list.map((x, i) => x[4] === id ? mapInquiry(updated, i) : x))
    return updated
  }
  const current = inquiries.find(x => x[4] === active) || inquiries[0] || ['暂无询盘', '请先创建询盘', '新询盘', -1, null, '', '', '', 1, {}, 'NEW']
  const pop = message => {
    setToast(message)
    setTimeout(() => setToast(''), 2000)
  }
  return <div>
    <Header/>
    <div className="layout">
      <Nav openImport={() => setImporting(true)} active={active} toast={pop} setActive={select} inquiries={inquiries} loading={listLoading} error={listError} reload={() => load(active)}/>
      <main>
        <WorkHead tab={tab} setTab={setTab} current={current}/>
        {detailLoading
          ? <div className="screen empty"><CircleNotch className="spin"/><h3>正在加载询盘详情</h3></div>
          : !current[4]
            ? <div className="screen empty"><EnvelopeSimple/><h3>暂无询盘</h3><p>从左侧创建第一条真实询盘。</p></div>
            : tab === 'snapshot'
              ? <>
                {isHistorical && <div className="notice">正在查看历史记录，未修改最新结果。<button className="textbutton" onClick={() => setSelectedExtractionId(null)}>返回最新记录</button></div>}
                <Snapshot current={current} extraction={displayExtraction} isHistorical={isHistorical} extractionLoading={extractionState.loading} extracting={extractionState.extracting} extractError={extractionState.error} onExtract={runExtraction} onReload={extractionState.reload} onSaveEdits={saveEdits} onReloadEdits={() => load(active)} toast={pop}/>
                <ExtractionHistory items={extractionState.history} selectedId={displayExtraction?.extraction_id} onSelect={setSelectedExtractionId}/>
              </>
              : tab === 'match'
                ? <ProductMatching state={matchState} toast={pop}/>
                : tab === 'knowledge'
                  ? <Knowledge state={evidenceState} questions={questions} setQuestions={setQuestions} toast={pop} onOpenDrawer={() => setDrawer(true)} zhihuEnabled={zhihuEnabled} setZhihuEnabled={setZhihuEnabled}/>
                  : <Reply state={communicationState} evidence={evidenceState.evidence} insights={evidenceState.insights} toast={pop}/>}
      </main>
      <Actions setTab={setTab} drawer={() => setDrawer(true)} evidenceCount={evidenceState.evidence.length} current={current}/>
    </div>
    {importing && <Import close={refresh => {setImporting(false); if (refresh) load(active)}} done={created => {setImporting(false); setTab('snapshot'); load(created.id)}} toast={pop}/>}
    {drawer && <EvidenceDrawer evidence={evidenceState.evidence} insights={evidenceState.insights} onClose={() => setDrawer(false)}/>}
    {toast && <div className="toast"><CheckCircle/>{toast}</div>}
  </div>
}
