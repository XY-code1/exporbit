import {useEffect, useRef, useState} from 'react'
import {CircleNotch, FloppyDisk, ShieldCheck, Sparkle} from '@phosphor-icons/react'
import {useStored} from './useStored'

const LANGUAGES = ['English', '中文']
const TONES = ['Formal Business', 'Friendly Professional', 'Concise Direct']

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function Title({cn, en, sub, children}) {
  return <div className="title"><div><h2>{cn} <span>{en}</span></h2><p>{sub}</p></div>{children}</div>
}

export function Reply({state, evidence = [], insights = [], toast}) {
  const {communication, versions, loading, error} = state
  const [language, setLanguage] = useStored('tp_reply_lang', 'English')
  const [tone, setTone] = useStored('tp_reply_tone', 'Formal Business')
  const [text, setText] = useState('')
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState('')
  const [meta, setMeta] = useState(null)
  const [includedEvidence, setIncludedEvidence] = useState([])
  const [includedInsights, setIncludedInsights] = useState([])
  const initialized = useRef(false)

  const currentVersionId = communication?.current_version?.id
  useEffect(() => {
    if (initialized.current || !currentVersionId) return
    const current = communication.current_version
    setText(current.body)
    setLanguage(current.language)
    setTone(current.tone)
    initialized.current = true
  }, [currentVersionId, communication, setLanguage, setTone])

  const toggle = (list, setList, id) => {
    setList(list.includes(id) ? list.filter(item => item !== id) : [...list, id])
  }

  const handleGenerate = async () => {
    setBusy('generate')
    try {
      const draft = await state.generate(language, tone, includedEvidence, includedInsights)
      setText(draft.body)
      setDirty(false)
      setMeta({provider: draft.provider, model: draft.model, unconfirmed: draft.unconfirmed_items})
      toast('AI 草稿已生成，可编辑后保存')
    } catch (e) {
      toast(e.message || 'AI 生成失败，可手工编写')
    } finally {
      setBusy('')
    }
  }

  const handleSave = async () => {
    if (!text.trim()) {
      toast('请先生成或输入回复')
      return
    }
    setBusy('save')
    try {
      await state.saveVersion({
        language,
        tone,
        body: text,
        origin: dirty ? 'HUMAN' : 'AI',
        created_by: 'local-user',
      })
      setDirty(false)
      toast('版本已保存')
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  const handleRestore = async version => {
    try {
      const restored = await state.restoreVersion(version.id)
      setText(restored.body)
      setLanguage(restored.language)
      setTone(restored.tone)
      setDirty(true)
      setMeta(null)
      toast(`V${version.version_number} 已恢复到编辑区，请保存为新版本`)
    } catch (e) {
      toast(e.message)
    }
  }

  const handleConfirm = async () => {
    try {
      await state.confirm()
      toast('已最终确认')
    } catch (e) {
      toast(e.message)
    }
  }

  const handleRevoke = async () => {
    try {
      await state.revoke()
      toast('已撤销最终确认')
    } catch (e) {
      toast(e.message)
    }
  }

  return <section className="screen">
    <Title cn="商务回复" en="Communication Studio" sub="只使用已确认信息；MVP 不自动发送">
      <Pill t="blue">版本 {versions.length}</Pill>
    </Title>
    {error && <div className="formerror" role="alert"><ShieldCheck/>{error}</div>}
    {loading && !communication
      ? <div className="empty"><CircleNotch className="spin"/><h3>正在加载商务回复</h3></div>
      : <>
        <div className="settings">
          <label>回复目标
            <select value={communication?.purpose || '澄清需求并推进报价'} disabled>
              <option>{communication?.purpose || '澄清需求并推进报价'}</option>
            </select>
          </label>
          <label>语言
            <select value={language} onChange={e => setLanguage(e.target.value)}>
              {LANGUAGES.map(item => <option key={item}>{item}</option>)}
            </select>
          </label>
          <label>语气
            <select value={tone} onChange={e => setTone(e.target.value)}>
              {TONES.map(item => <option key={item}>{item}</option>)}
            </select>
          </label>
          <button className="primary" disabled={busy === 'generate'} onClick={handleGenerate}>
            {busy === 'generate' ? <CircleNotch className="spin"/> : <Sparkle/>}{busy === 'generate' ? '生成中' : '生成回复'}
          </button>
        </div>
        <div className="notice">
          <ShieldCheck/>
          <b>商业承诺保护。</b> 未确认价格、交期与认证使用询问表达。
          {meta?.provider && <Pill>{meta.provider} · {meta.model}</Pill>}
        </div>
        {meta?.unconfirmed?.length > 0 && <div className="unconfirmed">
          <b>待确认事项</b>
          {meta.unconfirmed.map(item => <Pill key={item} t="amber">{item}</Pill>)}
        </div>}
        <div className="include">
          <div className="includecol">
            <b>纳入证据（{evidence.length}）</b>
            {evidence.slice(0, 6).map(item => <label key={item.id}>
              <input type="checkbox" checked={includedEvidence.includes(item.id)} onChange={() => toggle(includedEvidence, setIncludedEvidence, item.id)}/>
              {item.title}
            </label>)}
            {evidence.length === 0 && <small>暂无证据</small>}
          </div>
          <div className="includecol">
            <b>纳入洞察（{insights.length}）</b>
            {insights.slice(0, 6).map(item => <label key={item.id}>
              <input type="checkbox" checked={includedInsights.includes(item.id)} onChange={() => toggle(includedInsights, setIncludedInsights, item.id)}/>
              {item.statement}
            </label>)}
            {insights.length === 0 && <small>暂无洞察</small>}
          </div>
        </div>
        <textarea className="editor" value={text} onChange={e => {setText(e.target.value); setDirty(true)}} placeholder="生成回复，或直接输入…"/>
        <div className="editorfoot">
          <span>{text.length} 字符 · {dirty ? '未保存修改' : text ? '已保存' : '尚未生成'}</span>
          <button className="primary" disabled={busy === 'save'} onClick={handleSave}>
            {busy === 'save' ? <CircleNotch className="spin"/> : <FloppyDisk/>}保存版本
          </button>
        </div>
        <div className="versions">
          <h3>历史版本</h3>
          {versions.length === 0 && <div className="empty"><h3>尚无历史版本</h3><p>首次保存后产生版本；也可以跳过 AI 直接编写。</p></div>}
          {versions.map(version => <button key={version.id} onClick={() => handleRestore(version)}>
            <b>V{version.version_number}</b>
            <span>{version.language} · {version.tone} · {version.origin} · {new Date(version.created_at).toLocaleString()}</span>
          </button>)}
        </div>
        <div className="confirmbar">
          {communication?.status === 'FINAL_CONFIRMED'
            ? <button className="secondary" onClick={handleRevoke}>撤销最终确认</button>
            : <button className="primary" onClick={handleConfirm}><ShieldCheck/>最终确认</button>}
          <small>状态：{communication?.status || '—'} · revision {communication?.revision ?? '—'}</small>
        </div>
      </>}
  </section>
}
