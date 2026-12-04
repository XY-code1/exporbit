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
import {CopilotPanel} from './CopilotPanel'
import {Onboarding} from './Onboarding'
import {IntentHome} from './IntentHome'
import {
  CheckCircle, CircleNotch, EnvelopeSimple, MagnifyingGlass, Plus,
  ShieldCheck, SlidersHorizontal, Sparkle, Warning, CaretDown, Bell, UserCircle,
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
    <div className="brand"><b>E</b><strong>Exporbit</strong><span>AI 跨境商务助手</span></div>
    <div className="header-tools">
      <button aria-label="全局搜索" title="全局搜索"><MagnifyingGlass/></button>
      <button aria-label="通知" title="通知"><Bell/></button>
      <button className="account" aria-label="账户" title="账户"><UserCircle/></button>
    </div>
  </header>
}

function Nav({openImport, active, setActive, inquiries, loading, error, reload, workspace, onWorkspace}) {
  const [q, setQ] = useState('')
  const [f, setF] = useState('全部')
  const list = inquiries.filter(x => (x[0] + x[1]).toLowerCase().includes(q.toLowerCase()) && (f === '全部' || x[2] === f))
  return <aside className="nav">
    <small className="nav-section-label">主工作区</small>
    <div className="nav-workspaces">
      {[
        ['inquiry', '询盘工作台'], ['research', 'AI 研究 · 知乎'],
        ['actions', '业务行动'], ['knowledge', '企业知识库'],
      ].map(item => <button key={item[0]} className={workspace === item[0] ? 'active' : ''} onClick={() => onWorkspace(item[0])}>{item[1]}</button>)}
    </div>
    {workspace === 'knowledge' ? <div className="nav-context">
      <small className="nav-section-label">企业知识</small>
      <button className="active">产品档案</button>
      <p>维护企业长期复用的产品、规格与供应能力，不属于任何单一询盘。</p>
    </div> : <>
      <button className="primary wide" onClick={openImport}><Plus/>新建询盘</button>
      <label className={`search ${inquiries.length ? '' : 'disabled'}`}><MagnifyingGlass/><input disabled={!inquiries.length} value={q} onChange={e => setQ(e.target.value)} placeholder="搜索客户、产品或询盘内容"/></label>
      <div className={`filter ${inquiries.length ? '' : 'disabled'}`}>
        <select value={f} onChange={e => setF(e.target.value)}>
          <option>全部</option><option>待回复</option><option>分析中</option><option>待补充</option><option>新询盘</option>
        </select>
        <button disabled={!inquiries.length} title="更多筛选"><SlidersHorizontal/></button>
      </div>
      <small className="listhead">最近询盘 · 真实数据库 · {list.length} 条</small>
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
    </>}
  </aside>
}

function WorkHead({tab, setTab, current}) {
  return <>
    <div className="workhead">
      <div>
        <small>询盘工作台 / 询盘详情</small>
        <h1>{current[0]}</h1>
        <h4>{current[1]} <Pill t={current[2] === '待补充' ? 'amber' : 'blue'}>{current[2]}</Pill></h4>
        <p>文本询盘 · {current[7] ? new Date(current[7]).toLocaleString() : '尚未创建'} · 已安全保存</p>
      </div>
      <div className="ai"><ShieldCheck/> AI 需求理解 <span>按实际服务状态运行</span></div>
    </div>
    <nav className="tabs">
      {[['snapshot', '业务概览'], ['customer', '客户情报'], ['match', '产品匹配'], ['knowledge', '知识研究'], ['reply', '商务回复']].map(x =>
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

function Snapshot({current, extraction, extractionLoading, extracting, extractError, onExtract, onReload, onResearch, isHistorical = false, snapshot, onFieldSaved}) {
  const statusTone = s => s === 'CONFIRMED' ? 'green' : s === 'INFERRED' ? 'blue' : 'amber'
  const data = extraction?.structured_data
  const extractionErrorMessage = extraction?.error_code === 'PROVIDER_CONFIGURATION'
    ? 'AI 服务尚未完成配置。你仍可手动补充信息并继续知乎研究。'
    : 'AI 暂时未完成需求理解，请重试或手动补充信息。'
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
    <Title cn="业务概览" en="" sub="先理解客户需求，再补充缺失信息并进入研究">
      <button className="primary" disabled={extracting || extractionLoading} onClick={onExtract}>
        {extracting ? <CircleNotch className="spin"/> : <Sparkle/>}{extracting ? 'AI 分析中' : '运行 AI 提取'}
      </button>
    </Title>
    <div className="summary"><EnvelopeSimple/><div><b>英文询盘原文</b><p>{current[5]}</p></div></div>
    <section className="snapshot-research-entry">
      <div className="snapshot-kanshan"><img src="/assets/liu-kanshan-official.jpg" alt="知乎官方 IP 刘看山"/></div>
      <div className="snapshot-research-copy"><span><i className="zhihulogo">知</i> 知乎 × 出海研究</span><h3>让看山研究助手补齐这封询盘的市场与行业信息</h3><p>围绕买家习惯、合规认证和报价条件生成业务问题；知乎结果先作为候选，人工确认后才进入证据链。</p></div>
      <button className="secondary" onClick={onResearch}>开始知乎研究</button>
    </section>
    {extractError && <div className="formerror" role="alert"><Warning/>{extractError}<button className="textbutton" onClick={onReload}>重新读取</button></div>}
    {snapshot && <details className="snapshot-fields" open={snapshot.fields.some(field => field.value != null)}>
      <summary><span><b>待补充信息 · {snapshot.fields.filter(field => field.value == null).length} 项</b><small>展开后可逐项人工确认；人工修改不会被 AI 覆盖</small></span><CaretDown/></summary>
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
    </details>}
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
        ? <div className="formerror"><Warning/>{extractionErrorMessage}<span className="sr-only">{isHistorical ? '所选历史记录提取失败：' : '最近一次提取失败：'}{extraction.error_code || 'AI 提取失败'}</span></div>
        : extractError
          ? <div className="empty"><h3>未能恢复提取记录</h3><p>点击“重新读取”恢复数据库中的记录。</p></div>
          : <div className="empty"><Sparkle/><h3>尚未运行 AI 提取</h3><p>点击“运行 AI 提取”，系统会保存一条新的不可变提取记录。</p></div>}
    <div className="snapshot-source-note"><ShieldCheck/> LIVE、DEMO 与 UNAVAILABLE 状态始终明确区分，不把社区观点当作企业事实。</div>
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

function AnalysisTimeline({task, extraction, onReview}) {
  if (!task) return null
  const failed = task.status === 'FAILED'
  const finished = task.status === 'SUCCESS'
  const steps = [
    {title:'接收询盘', detail:'原始内容已写入 PostgreSQL', status:'DONE', provider:'Inquiry Service', evidence:false},
    {title:'理解客户需求', detail:failed ? task.error : finished ? '结构化字段已保存，等待人工审核' : '正在调用已配置的提取 Provider', status:failed?'FAILED':finished?'DONE':'RUNNING', provider:extraction?.provider || 'DeepSeek Provider', evidence:false},
    {title:'建立业务上下文', detail:finished?'已生成可审核字段；人工修改优先':'等待需求提取完成', status:finished?'NEEDS_REVIEW':'WAITING', provider:'Application Service', evidence:false},
    {title:'研究与证据', detail:'由用户确认业务问题后启动，不自动伪造结果', status:'WAITING', provider:'Knowledge Providers', evidence:false},
  ]
  return <section className="screen task-timeline">
    <div className="task-title"><div><small>AI PROCESS</small><h2>{failed?'分析需要处理':finished?'分析完成，等待审核':'AI 正在理解这封询盘'}</h2><p>任务状态来自实际后端请求，不展示虚假百分比。</p></div><span className={`pill ${failed?'red':finished?'green':'blue'}`}>{failed?'FAILED':finished?'NEEDS REVIEW':'RUNNING'}</span></div>
    <div className="timeline-list">{steps.map((step,index)=><details key={step.title} open={step.status==='RUNNING'||step.status==='FAILED'}>
      <summary><i className={`task-node ${step.status}`}>{step.status==='RUNNING'?<CircleNotch className="spin"/>:step.status==='DONE'?<CheckCircle/>:step.status==='FAILED'?<Warning/>:index+1}</i><span><b>{step.title}</b><small>{step.detail}</small></span><em>{step.status}</em><CaretDown/></summary>
      <div className="task-detail"><span><b>输入</b>{index===0?'客户原始询盘与上传来源':'上一节点的已保存结果'}</span><span><b>Provider</b>{step.provider}</span><span><b>Evidence</b>{step.evidence?'已产生':'未产生'}</span><span><b>人工确认</b>{step.status==='NEEDS_REVIEW'||(index===2&&finished)?'需要':'—'}</span></div>
    </details>)}</div>
    {finished&&<button className="primary" onClick={onReview}>审核分析结果</button>}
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
  const [workspace, setWorkspace] = useState('inquiry')
  const [autoAnalyzeId, setAutoAnalyzeId] = useState(null)
  const [analysisTask, setAnalysisTask] = useState(null)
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
    x.customer_name || '待识别客户', x.subject, cn[x.workflow_status] || x.workflow_status, i, x.id, x.raw_text, x.source_type, x.created_at,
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
    setWorkspace('research')
  }

  const openWorkspace = next => {
    setWorkspace(next)
    if (next === 'inquiry') setTab('snapshot')
    if (next === 'research') setTab('knowledge')
    if (next === 'knowledge') setTab('products')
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
  useEffect(() => {
    if (!autoAnalyzeId || active !== autoAnalyzeId) return
    let cancelled = false
    setAnalysisTask({id:autoAnalyzeId,status:'RUNNING'})
    ;(async()=>{
      const result = await extractionState.extract()
      if (cancelled) return
      if (result?.extraction_status === 'SUCCESS') {
        setAnalysisTask({id:autoAnalyzeId,status:'SUCCESS'})
        await snapshotState.reload()
      } else setAnalysisTask({id:autoAnalyzeId,status:'FAILED',error:extractionState.error || result?.error_code || 'Provider 未完成分析'})
      setAutoAnalyzeId(null)
    })()
    return()=>{cancelled=true}
  },[active,autoAnalyzeId])
  const current = inquiries.find(x => x[4] === active) || inquiries[0] || ['暂无询盘', '请先创建询盘', '新询盘', -1, null, '', '', '']
  const pop = message => {
    setToast(message)
    setTimeout(() => setToast(''), 2000)
  }
  return <div>
    <Header/>
    <div className="layout">
      <Nav openImport={() => setImporting(true)} active={active} setActive={select} inquiries={inquiries} loading={listLoading} error={listError} reload={() => load(active)} workspace={workspace} onWorkspace={openWorkspace}/>
      <main>
        {current[4] && workspace === 'inquiry' && <WorkHead tab={tab} setTab={setTab} current={current}/>}
        {workspace === 'actions'
          ? <div className="screen workspace-page"><Title cn="业务行动" en="Business Actions" sub="来自已确认洞察的待办与执行状态"/><div className="empty compact"><CheckCircle/><h3>业务行动已整合至当前询盘</h3><p>{active ? '请在右侧 Copilot 查看、确认和管理当前询盘的行动建议。' : '选择一封询盘后查看对应行动建议。'}</p></div></div>
          : workspace === 'knowledge'
            ? <div className="global-workspace"><div className="global-workspace-head"><small>BUSINESS KNOWLEDGE</small><h1>企业知识库</h1><p>企业长期复用的产品档案和供应能力，与具体询盘保持独立。</p></div><Products toast={pop}/></div>
          : workspace === 'research'
            ? current[4]
              ? <div className="global-workspace"><div className="global-workspace-head"><small>AI RESEARCH · 当前询盘</small><h1>{current[0]}</h1><p>{current[1]}</p></div><Knowledge state={evidenceState} researchState={researchState} questions={questions} setQuestions={setQuestions} toast={pop} onOpenDrawer={() => setDrawer(true)} zhihuEnabled={zhihuEnabled} setZhihuEnabled={setZhihuEnabled} inquiryId={active}/></div>
              : <div className="screen connection-error"><MagnifyingGlass/><h2>选择一封询盘开始研究</h2><p>AI 研究围绕具体业务问题组织，需要先从左侧选择询盘。</p></div>
            : detailLoading
          ? <div className="screen empty"><CircleNotch className="spin"/><h3>正在加载询盘详情</h3></div>
          : listError && !current[4]
            ? <div className="screen connection-error"><Warning/><h2>暂时无法连接业务服务</h2><p>{listError}</p><button className="primary" onClick={() => load(active)}>重新连接</button></div>
          : !current[4]
            ? <IntentHome
                inquiries={inquiries}
                loading={listLoading}
                onImport={() => setImporting(true)}
                onPickList={focusInquiryList}
                onOpen={pickInquiry}
              />
            : tab === 'snapshot'
              ? <>
                {analysisTask?.id===active&&<AnalysisTimeline task={analysisTask} extraction={displayExtraction} onReview={()=>setAnalysisTask(null)}/>}
                {isHistorical && <div className="notice">正在查看历史记录，未修改最新结果。<button className="textbutton" onClick={() => setSelectedExtractionId(null)}>返回最新记录</button></div>}
                <Snapshot current={current} extraction={displayExtraction} isHistorical={isHistorical} extractionLoading={extractionState.loading} extracting={extractionState.extracting} extractError={extractionState.error} onExtract={runExtraction} onReload={extractionState.reload} onResearch={() => setWorkspace('research')} snapshot={snapshotState.snapshot} onFieldSaved={snapshotState.reload}/>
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
                : tab === 'match'
                  ? <ProductMatching state={matchState} toast={pop}/>
                  : tab === 'knowledge'
                  ? <Knowledge state={evidenceState} researchState={researchState} questions={questions} setQuestions={setQuestions} toast={pop} onOpenDrawer={() => setDrawer(true)} zhihuEnabled={zhihuEnabled} setZhihuEnabled={setZhihuEnabled} inquiryId={active}/>
                  : <Reply state={communicationState} evidence={evidenceState.evidence} insights={evidenceState.insights} toast={pop}/>}
      </main>
      <CopilotPanel
        workspace={workspace}
        inquiryId={workspace === 'knowledge' ? null : current[4]}
        current={current}
        extraction={displayExtraction}
        extractionState={extractionState}
        researchState={researchState}
        insights={evidenceState.insights}
        evidenceCount={evidenceState.evidence.length}
        onOpenEvidence={() => setDrawer(true)}
        onOpenReply={() => setTab('reply')}
        onNavigate={next => {setTab(next); setWorkspace(next === 'knowledge' ? 'research' : 'inquiry')}}
      />
    </div>
    {importing && <Import close={refresh => {setImporting(false); if (refresh) load(active)}} done={created => {setImporting(false); setTab('snapshot'); setWorkspace('inquiry'); setAutoAnalyzeId(created.id); select(created.id); load(created.id)}} toast={pop}/>}
    {drawer && <EvidenceDrawer evidence={evidenceState.evidence} insights={evidenceState.insights} onClose={() => setDrawer(false)}/>}
    {!onboarded && <Onboarding
      onClose={() => setOnboarded(true)}
      onImport={() => {setOnboarded(true); setImporting(true)}}
    />}
    {toast && <div className="toast"><CheckCircle/>{toast}</div>}
  </div>
}
