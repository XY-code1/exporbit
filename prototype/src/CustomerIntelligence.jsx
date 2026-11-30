import {useState} from 'react'
import {Warning, Sparkle, CircleNotch, CheckCircle, Info} from '@phosphor-icons/react'

export const PROFILE_LABELS = {
  legal_name: '企业名称',
  country: '国家',
  website: '官网',
  business_description: '业务描述',
  contact_channel: '联系方式',
  purchasing_intent: '采购意图',
  company_size: '企业规模',
  years_active: '经营年限',
}

const SEVERITY_LABEL = {INFO: '提示', ATTENTION: '需关注', HIGH_ATTENTION: '重点关注'}

const STATUS_LABEL = {
  CONFIRMED: '已确认',
  INFERRED: '推断',
  NEEDS_CONFIRMATION: '待确认',
  INSUFFICIENT_DATA: '数据不足',
  UNAVAILABLE: '不可用',
}

/** 风险评估状态的文案。关键：没有信号不等于没有风险（spec E.5）。 */
export function assessmentText(assessment) {
  if (assessment === 'SIGNALS_FOUND') return '发现需要关注的信号'
  if (assessment === 'NO_SIGNALS_FOUND') return '本次调查未发现信号——这不等于没有风险'
  return '尚未评估'
}

export function CustomerIntelligence({profile, loading, investigating, error, onInvestigate, onReload}) {
  const [open, setOpen] = useState(false)

  if (loading && !profile) {
    return <section className="screen"><div className="empty"><CircleNotch className="spin"/><h3>正在读取客户背景</h3></div></section>
  }
  if (error && !profile) {
    return <section className="screen">
      <div className="formerror" role="alert"><Warning/>{error}
        <button className="textbutton" onClick={onReload}>重新读取</button>
      </div>
    </section>
  }
  if (!profile) return null

  const populated = Object.entries(profile.fields).filter(([, field]) => field.value)
  const missing = profile.missing_fields || []

  return <section className="screen customerintel">
    <div className="title">
      <div>
        <h2>客户情报 <span>Customer Intelligence</span></h2>
        <p>主体背景、采购意图与风险信号；不生成风险评分</p>
      </div>
      <button className="primary" disabled={investigating} onClick={onInvestigate}>
        {investigating ? <CircleNotch className="spin"/> : <Sparkle/>}
        {investigating ? '调查中' : '运行调查'}
      </button>
    </div>

    <div className="notice">
      <Info/>
      <b>{assessmentText(profile.risk_assessment)}</b>
      <span>风险信号是待核实的事项，不是欺诈判定。</span>
    </div>

    {populated.length > 0 ? <div className="facts">
      {populated.map(([name, field]) => <div key={name}>
        <b>{PROFILE_LABELS[name] || name}</b>
        <span>{field.value}</span>
        <i className={`pill ${field.status === 'CONFIRMED' ? 'green' : field.status === 'INFERRED' ? 'blue' : 'amber'}`}>
          {STATUS_LABEL[field.status] || field.status}
        </i>
        {field.origin === 'HUMAN' && <i className="pill green">人工</i>}
        {field.source_category && <i className="pill gray">{field.source_category}</i>}
      </div>)}
    </div> : <div className="empty">
      <Warning/>
      <h3>线索不足</h3>
      <p>需要以下信息才能开始调查：{(missing.length ? missing : ['企业名称', '国家'])
        .map(name => PROFILE_LABELS[name] || name).join('、')}</p>
    </div>}

    {profile.risk_signals.length > 0 ? <>
      <div className="block"><h3>风险信号 · {profile.risk_signals.length} 条</h3></div>
      <div className="risksignals">
        {profile.risk_signals.map(signal => <article key={signal.id}>
          <div className="riskhead">
            <i className={`pill ${signal.severity === 'HIGH_ATTENTION' ? 'red' : signal.severity === 'ATTENTION' ? 'amber' : 'gray'}`}>
              {SEVERITY_LABEL[signal.severity] || signal.severity}
            </i>
            <b>{signal.category}</b>
            {signal.origin === 'HUMAN' && <i className="pill green">人工记录</i>}
            {signal.acknowledgement === 'ACKNOWLEDGED' && <i className="pill blue">已确认</i>}
            {signal.acknowledgement === 'DISMISSED' && <i className="pill gray">已忽略</i>}
          </div>
          <p>{signal.summary}</p>
          <small>来源：{signal.source_category || '未标注'}</small>
        </article>)}
      </div>
    </> : <div className="empty">
      <CheckCircle/>
      <h3>本次调查未产生信号</h3>
      <p>这只说明本次调查没有发现问题，不代表客户没有风险。可补充官网、联系方式等信息后重新调查。</p>
    </div>}

    <div className="block">
      <h3>字段状态</h3>
      <button className="textbutton" onClick={() => setOpen(!open)}>
        {open ? '收起明细' : `展开 ${Object.keys(profile.fields).length} 个字段`}
      </button>
    </div>
    {open && <div className="facts">
      {Object.entries(profile.fields).map(([name, field]) => <div key={name}>
        <b>{PROFILE_LABELS[name] || name}</b>
        <span>{field.value ?? '—'}</span>
        <i className="pill gray">{STATUS_LABEL[field.status] || field.status}</i>
        {field.note && <small>{field.note}</small>}
      </div>)}
    </div>}
  </section>
}
