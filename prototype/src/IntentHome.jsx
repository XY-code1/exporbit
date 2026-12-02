import {ArrowRight, BookOpen, CircleNotch, EnvelopeSimple, MagnifyingGlass, UserCircle} from '@phosphor-icons/react'

/**
 * 首页意图入口：进入产品先回答「今天要处理什么」，而不是先面对一堆数据。
 * 仅在没有选中询盘时出现。
 */
export function IntentHome({inquiries, loading, onImport, onPickList, onOpen, onGoKnowledge}) {
  const followUps = inquiries
    .filter(item => item[2] === '待回复' || item[2] === '待补充')
    .slice(0, 4)

  const cards = [
    {
      icon: EnvelopeSimple,
      title: '处理一封新的海外询盘',
      desc: '粘贴正文或上传 EML / PDF /图片，AI 提取需求并找出信息缺口。',
      cta: '导入询盘',
      onClick: onImport,
    },
    {
      icon: UserCircle,
      title: '了解一个海外客户',
      desc: '整理公开背景、采购意图与风险信号，来源可核、未知项明示。',
      cta: '从询盘列表选择',
      onClick: onPickList,
    },
    {
      icon: BookOpen,
      title: '研究一个目标市场',
      desc: '用知乎官方实时搜索与全网搜索补证据，支撑合规与市场判断。',
      cta: '去知识研究',
      onClick: onGoKnowledge,
    },
  ]

  return <div className="screen intent">
    <div className="intenthead">
      <h2>今天你要处理什么？</h2>
      <p>从一项具体业务开始，而不是从功能目录开始。</p>
    </div>

    <div className="intentgrid">
      {cards.map(card => <button key={card.title} className="intentcard" onClick={card.onClick}>
        <card.icon/>
        <b>{card.title}</b>
        <span>{card.desc}</span>
        <em>{card.cta}<ArrowRight/></em>
      </button>)}
    </div>

    <div className="followup">
      <div className="followuphead">
        <b>继续跟进已有客户</b>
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
      {inquiries.length === 0 && !loading && <div className="navstate">还没有询盘，先导入第一封。</div>}
    </div>

    <div className="intenthint">
      <MagnifyingGlass/>
      <span>列表里已有 {inquiries.length} 封询盘；点右上角「新建询盘」可随时导入。</span>
    </div>
  </div>
}
