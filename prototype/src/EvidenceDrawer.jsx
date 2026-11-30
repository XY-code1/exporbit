import {Globe, ShieldCheck, Sparkle, X} from '@phosphor-icons/react'

const SOURCE_CATEGORY_LABELS = {
  CUSTOMER_INQUIRY: '客户询盘',
  ENTERPRISE: '企业内部资料',
  ZHIHU: '知乎社区',
  OFFICIAL: '官方来源',
  OVERSEAS: '海外公开资料',
}
const STATUS_TONE = {CONFIRMED: 'green', INFERRED: 'blue', NEEDS_CONFIRMATION: 'amber', INSUFFICIENT_DATA: 'amber', UNAVAILABLE: 'amber'}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

export function EvidenceDrawer({evidence, insights = [], onClose}) {
  return <div className="drawerover" onClick={onClose}>
    <aside className="drawer" onClick={e => e.stopPropagation()}>
      <div className="modalhead">
        <div><Pill t="blue">Level 3</Pill><h2>Research & Evidence</h2><p>原始依据、来源类别、快照校验与关联结论</p></div>
        <button onClick={onClose} aria-label="关闭"><X/></button>
      </div>
      <div className="drawerq">
        <small>证据总数</small>
        <b>{evidence.length} 条 · {insights.length} 条洞察</b>
      </div>
      {evidence.length === 0 && <div className="empty"><Globe/><h3>暂无证据</h3><p>在知识研究中执行研究或手工导入证据。</p></div>}
      {evidence.map(item => <article key={item.id} className="ev">
        <Globe/>
        <div>
          <b>
            {item.title}
            {item.is_demo && <Pill>DEMO</Pill>}
            {item.snapshot_verified && <Pill t="green">快照已校验</Pill>}
          </b>
          <p>{item.captured_text.slice(0, 260)}{item.captured_text.length > 260 ? '…' : ''}</p>
          <small>来源类别：{SOURCE_CATEGORY_LABELS[item.source_category] || item.source_category} · {item.provider_mode}</small>
          <small>采集时间：{new Date(item.captured_at).toLocaleString()} · 哈希 {item.content_hash.slice(0, 12)}</small>
          <small>可信状态：{item.credibility_status} · 可用性：{item.availability_status}</small>
          {item.usage_note && <small>使用说明：{item.usage_note}</small>}
        </div>
      </article>)}
      {insights.length > 0 && <div className="summary"><Sparkle/><div><b>Business Insights</b><p>{insights.map(item => item.statement).join('；')}</p></div></div>}
      <div className="privacy"><ShieldCheck/><p><b>来源与数据说明</b><br/>证据快照、哈希与来源信息来自 PostgreSQL；DEMO 来源已机器标记。</p></div>
    </aside>
  </div>
}
