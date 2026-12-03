import {ArrowRight, CircleNotch, EnvelopeSimple} from '@phosphor-icons/react'

/**
 * 首页意图入口：进入产品先回答「今天要处理什么」，而不是先面对一堆数据。
 * 仅在没有选中询盘时出现。
 */
export function IntentHome({inquiries, loading, onImport, onOpen}) {
  const followUps = inquiries
    .filter(item => item[2] === '待回复' || item[2] === '待补充')
    .slice(0, 4)

  return <div className="screen intent intent-focused">
    <section className="inquiry-empty-hero">
      <span className="empty-hero-icon"><EnvelopeSimple weight="duotone"/></span>
      <small>INQUIRY WORKSPACE</small>
      <h2>开始处理第一封海外询盘</h2>
      <p>导入客户邮件后，Exporbit 将提取采购需求、识别信息缺口，并生成后续研究与回复建议。</p>
      <button className="primary empty-primary" onClick={onImport}>新建询盘<ArrowRight/></button>
      <span className="format-hint">支持粘贴邮件、PDF、EML、图片和手动录入</span>
    </section>

    {(loading || followUps.length > 0) && <section className="followup focused-followup">
      <div className="followuphead">
        <b>需要继续处理</b>
        <span>{followUps.length} 条待处理</span>
      </div>
      {loading
        ? <div className="navstate"><CircleNotch className="spin"/>加载询盘…</div>
        : followUps.length === 0
          ? <div className="navstate">暂无待回复或待补充的询盘。</div>
          : followUps.map(item => <button key={item[4]} className="followupitem" onClick={() => onOpen(item[4])}>
              <b>{item[0]}</b>
              <span>{item[1]}</span>
              <em>{item[2]}</em>
            </button>)}
    </section>}
  </div>
}
