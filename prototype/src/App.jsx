import {useEffect, useRef, useState} from 'react'
import {inquiryApi} from './api/inquiries'
import {useInquiryExtractions} from './useInquiryExtractions'
import {useInquiryEvidence} from './useInquiryEvidence'
import {useProductMatches} from './useProductMatches'
import {useProducts} from './useProducts'
import {useCommunication} from './useCommunication'
import {useStored} from './useStored'
import {InquiryImportModal} from './InquiryImport'
import {FieldEditor, FIELD_LABELS} from './FieldEditor'
import {useInquirySnapshot} from './useInquirySnapshot'
import {CustomerIntelligence} from './CustomerIntelligence'
import {useCustomerProfile} from './useCustomerProfile'
import {useResearch} from './useResearch'
import {ResearchPanel} from './ResearchPanel'
import {ProductMatching} from './ProductMatching'
import {Products} from './Products'
import {Knowledge} from './Knowledge'
import {Reply} from './Reply'
import {EvidenceDrawer} from './EvidenceDrawer'
import {ActionsPanel} from './ActionsPanel'
import {Onboarding} from './Onboarding'
import {IntentHome} from './IntentHome'
import {
  CheckCircle, CircleNotch, EnvelopeSimple, MagnifyingGlass, Plus,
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

function Header({onOpenKnowledge}) {
  return <header>
    <div className="brand"><b>E</b><strong>Exporbit</strong><span>AI 跨境商务助手</span></div>
    <div className="meta">
      <button className="zhihubadge" onClick={onOpenKnowledge} title="查看知识研究">
        <span className="zhihulogo">知</span>已接入知乎官方开放平台
        <span className="sub">实时搜索 · 全网搜索</span>
      </button>
      <i>E</i>
    </div>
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
      {[['snapshot', '业务概览'], ['customer', '客户情报'], ['products', '产品资料'], ['match', '产品匹配'], ['knowledge', '知识研究'], ['reply', '商务回复']].map(x =>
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

function Snapshot({current, extraction, extractionLoading, extracting, extractError, onExtract, onReload, isHistorical = false, snapshot, onFieldSaved}) {
  const statusTone = s => s === 'CONFIRMED' ? 'green' : s === 'INFERRED' ? 'blue' : 'amber'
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
      <button className="primary" disabled={extracting || extractionLoading} onClick={onExtract}>
        {extracting ? <CircleNotch className="spin"/> : <Sparkle/>}{extracting ? 'AI 分析中' : '运行 AI 提取'}
      </button>
    </Title>
    <div className="summary"><EnvelopeSimple/><div><b>原始询盘（保持不变）</b><p>{current[5]}</p></div></div>
    {extractError && <div className="formerror" role="alert"><Warning/>{extractError}<button className="textbutton" onClick={onReload}>重新读取</button></div>}
    {snapshot && <>
      <Block title="业务字段（可人工确认）" extra={<small>人工修改优先于 AI，重跑不会覆盖</small>}/>
      <div className="facts editable">{snapshot.fields.map(field => <div key={field.name}>
        <b>{FIELD_LABELS[field.name] || field.name}</b>
        <span>{field.value ?? '—'}</span>
        <Pill t={field.status === 'CONFIRMED' ? 'green' : field.status === 'INFERRED' ? 'blue' : 'amber'}>{field.status}</Pill>
        {field.origin && <Pill t={field.origin === 'HUMAN' ? 'green' : 'gray'}>{field.origin}</Pill>}
        <FieldEditor
          inquiryId={snapshot.inquiry_id}
          name={field.name}
          field={field}
          revision={snapshot.revision}
          onSaved={onFieldSaved}
          onRefresh={onFieldSaved}
        />
      </div>)}</div>
    </>}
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
  const [onboarded, setOnboarded] = useStored('exporbit_onboarded', false)
  const [navFocus, setNavFocus] = useState(false)
  const extractionState = useInquiryExtractions(active)
  const snapshotState = useInquirySnapshot(active)
  const customerState = useCustomerProfile(active)
  const researchState = useResearch(active)
  const evidenceState = useInquiryEvidence(active)
  const matchState = useProductMatches(active)
  const productState = useProducts()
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
  const focusInquiryList = () => setNavFocus(value => !value)

  const pickInquiry = id => {
    setNavFocus(false)
    if (id) select(id)
  }

  const goKnowledge = () => {
    if (!active) {
      pop('请先导入或选择一封询盘，再进行市场研究')
      return
    }
    setTab('knowledge')
  }

  const runExtraction = async () => {
    setSelectedExtractionId(null)
    const result = await extractionState.extract()
    if (result?.extraction_status === 'SUCCESS') {
      pop('AI 结构化提取已保存')
      // 抽取会更新字段视图（人工字段除外），需重新读取聚合结果。
      await snapshotState.reload()
    }
  }
  const current = inquiries.find(x => x[4] === active) || inquiries[0] || ['暂无询盘', '请先创建询盘', '新询盘', -1, null, '', '', '']
  const pop = message => {
    setToast(message)
    setTimeout(() => setToast(''), 2000)
  }
  return <div>
    <Header onOpenKnowledge={() => setTab('knowledge')}/>
    <div className="layout">
      <Nav openImport={() => setImporting(true)} active={active} toast={pop} setActive={select} inquiries={inquiries} loading={listLoading} error={listError} reload={() => load(active)}/>
      <main>
        <WorkHead tab={tab} setTab={setTab} current={current}/>
        {detailLoading
          ? <div className="screen empty"><CircleNotch className="spin"/><h3>正在加载询盘详情</h3></div>
          : !current[4]
            ? <IntentHome
                inquiries={inquiries}
                loading={listLoading}
                onImport={() => setImporting(true)}
                onPickList={focusInquiryList}
                onOpen={pickInquiry}
                onGoKnowledge={goKnowledge}
              />
            : tab === 'snapshot'
              ? <>
                {isHistorical && <div className="notice">正在查看历史记录，未修改最新结果。<button className="textbutton" onClick={() => setSelectedExtractionId(null)}>返回最新记录</button></div>}
                <Snapshot current={current} extraction={displayExtraction} isHistorical={isHistorical} extractionLoading={extractionState.loading} extracting={extractionState.extracting} extractError={extractionState.error} onExtract={runExtraction} onReload={extractionState.reload} snapshot={snapshotState.snapshot} onFieldSaved={snapshotState.reload}/>
                <ExtractionHistory items={extractionState.history} selectedId={displayExtraction?.extraction_id} onSelect={setSelectedExtractionId}/>
              </>
              : tab === 'customer'
                ? <CustomerIntelligence
                    profile={customerState.profile}
                    loading={customerState.loading}
                    investigating={customerState.investigating}
                    error={customerState.error}
                    onInvestigate={customerState.investigate}
                    onReload={customerState.reload}
                  />
                : tab === 'products'
                  ? <Products toast={pop}/>
                  : tab === 'match'
                  ? <ProductMatching state={matchState} toast={pop}/>
                  : tab === 'knowledge'
                  ? <Knowledge state={evidenceState} researchState={researchState} questions={questions} setQuestions={setQuestions} toast={pop} onOpenDrawer={() => setDrawer(true)} zhihuEnabled={zhihuEnabled} setZhihuEnabled={setZhihuEnabled} inquiryId={active}/>
                  : <Reply state={communicationState} evidence={evidenceState.evidence} insights={evidenceState.insights} toast={pop}/>}
      </main>
      <ActionsPanel
        inquiryId={active}
        insights={evidenceState.insights}
        evidenceCount={evidenceState.evidence.length}
        onOpenEvidence={() => setDrawer(true)}
        onOpenReply={() => setTab('reply')}
      />
    </div>
    {importing && <Import close={refresh => {setImporting(false); if (refresh) load(active)}} done={created => {setImporting(false); setTab('snapshot'); load(created.id)}} toast={pop}/>}
    {drawer && <EvidenceDrawer evidence={evidenceState.evidence} insights={evidenceState.insights} onClose={() => setDrawer(false)}/>}
    {!onboarded && <Onboarding
      onClose={() => setOnboarded(true)}
      onImport={() => {setOnboarded(true); setImporting(true)}}
    />}
    {toast && <div className="toast"><CheckCircle/>{toast}</div>}
  </div>
}
