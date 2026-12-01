import {ArrowRight, BookOpen, EnvelopeSimple, Sparkle, X} from '@phosphor-icons/react'

const STEPS = [
  {icon: EnvelopeSimple, title: '① 导入询盘', text: '粘贴邮件正文，或上传 EML / PDF / 图片。'},
  {icon: Sparkle, title: '② 看 AI 提取', text: '业务概览给出结构化需求与信息缺口，可人工补充。'},
  {icon: BookOpen, title: '③ 用知乎研究', text: '用知乎官方实时搜索补证据，再去生成商务回复。'},
]

/**
 * 首次进入的快速导引。只出现一次（localStorage 记忆），不阻塞使用。
 */
export function Onboarding({onClose, onImport}) {
  return <div className="overlay onboard" role="dialog" aria-modal="true" aria-label="快速开始">
    <div className="modal onboardcard">
      <div className="modalhead">
        <div>
          <h2>欢迎使用 Exporbit</h2>
          <p>AI 跨境商务助手 · 从一封询盘，到一次有效的商务机会</p>
        </div>
        <button onClick={onClose} aria-label="关闭引导"><X/></button>
      </div>

      <div className="onboardsteps">
        {STEPS.map(step => <div key={step.title} className="onboardstep">
          <step.icon/>
          <div><b>{step.title}</b><p>{step.text}</p></div>
        </div>)}
      </div>

      <div className="onboardzhihu">
        <b><span className="zhihulogo">知</span> 已接入知乎官方开放平台</b>
        <p>站内搜索 + 全网搜索，为买家习惯、合规要求与市场情报提供真实来源；结果经人工确认后进入证据链。</p>
      </div>

      <div className="modalactions">
        <button className="secondary" onClick={onClose}>先看一眼</button>
        <button className="primary" onClick={onImport}>导入第一封询盘<ArrowRight/></button>
      </div>
    </div>
  </div>
}
