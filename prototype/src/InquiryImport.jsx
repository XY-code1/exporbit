import {useState} from 'react'
import {inquiryApi} from './api/inquiries'
import {ArrowLeft,CheckCircle,CircleNotch,EnvelopeSimple,FileArrowUp,FloppyDisk,Keyboard,Plugs,Warning,X} from '@phosphor-icons/react'

const ACCEPT = {
  PDF: '.pdf',
  图片: '.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff',
  EML: '.eml',
}
const SUPPORTED_EXTENSIONS = {
  PDF: new Set(['.pdf']),
  图片: new Set(['.png','.jpg','.jpeg','.webp','.bmp','.tif','.tiff']),
  EML: new Set(['.eml']),
}
const ALL_SUPPORTED_EXTENSIONS = new Set(Object.values(SUPPORTED_EXTENSIONS).flatMap(extensions => [...extensions]))
const MAX_FILE_BYTES = 25 * 1024 * 1024
const PARSE_ERRORS = {
  UNSUPPORTED_FORMAT: '不支持此文件类型，请上传 PDF、图片或 EML。',
  FILE_TOO_LARGE: '文件超过单个 25 MiB 的大小上限。',
  CORRUPTED: '文件已损坏或格式无效。',
  ENCRYPTED: '文件受密码保护，暂时无法解析。',
  EMPTY_TEXT: '没有提取到足够的可读文本。',
  OCR_UNAVAILABLE: '当前环境的 OCR 不可用，扫描文件暂时无法识别。',
  TOO_MANY_PAGES: 'PDF 页数超过限制（最多 50 页）。',
  STORAGE_ERROR: '原始文件保存失败，请重试。',
  PARSER_ERROR: '文件解析失败，可重试或粘贴文本。',
}

function formatBytes(value) {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / 1024 / 1024).toFixed(1)} MB`
}

function FileResult({item}) {
  const success = item.parse_status === 'SUCCESS'
  const message = PARSE_ERRORS[item.error_code] || item.error_message
  return <article className="fileresult">
    <div className="fileresulthead">
      <div className="fileresultname"><b>{item.original_name}</b><small>{formatBytes(item.byte_size)} · {item.page_count || 0} 页</small></div>
      <span className={`pill ${success ? 'green' : 'amber'}`}>{success ? '解析成功' : '解析失败'}</span>
    </div>
    {success ? <>
      {item.preview_text && <pre className="filepreview">{item.preview_text}{item.preview_text.length >= 1200 ? '…' : ''}</pre>}
      {item.attachments?.length > 0 && <small className="filemeta">邮件附件：{item.attachments.map(file => `${file.filename}${file.parsed ? '' : `（${file.skip_reason || '未解析'}）`}`).join('、')}</small>}
      {item.warnings?.length > 0 && <small className="filemeta">提示：{item.warnings.join('；')}</small>}
    </> : <p className="filefailure">{message}</p>}
  </article>
}

export function InquiryImportModal({close,done,toast}) {
  const [mode,setMode] = useState('选择')
  const [loading,setLoading] = useState(false)
  const [error,setError] = useState('')
  const [fileSelectionError,setFileSelectionError] = useState('')
  const [text,setText] = useState('Dear Sales Team, We are Nordlicht GmbH in Germany and need 1,000 ANC wireless earbuds with OEM logo...')
  const [manual,setManual] = useState({customer:'',subject:'',details:''})
  const [files,setFiles] = useState([])
  const [results,setResults] = useState([])
  const firstSuccess = results.find(item => item.parse_status === 'SUCCESS' && item.inquiry_id)
  const closeModal = () => close(results.length > 0)

  const addFiles = fileList => {
    const incoming = Array.from(fileList || [])
    const merged = [...files]
    const rejected = []
    const additions = []
    for (const file of incoming) {
      const extension = file.name.includes('.') ? `.${file.name.split('.').pop().toLowerCase()}` : ''
      if (!ALL_SUPPORTED_EXTENSIONS.has(extension)) {
        rejected.push(`${file.name}：仅支持 PDF、图片或 EML 文件。`)
        continue
      }
      if (file.size > MAX_FILE_BYTES) {
        rejected.push(`${file.name}：超过单个 25 MiB 的大小上限。`)
        continue
      }
      if (!merged.some(existing => existing.name === file.name && existing.size === file.size && existing.lastModified === file.lastModified) &&
          !additions.some(existing => existing.name === file.name && existing.size === file.size && existing.lastModified === file.lastModified)) additions.push(file)
    }
    setResults([])
    if (merged.length + additions.length > 10) {
      rejected.unshift('每次最多导入 10 个文件；本次新增文件未加入队列，请分批添加或先移除已选文件。')
      setFileSelectionError(rejected.join(' '))
      return
    }
    setFiles([...merged, ...additions])
    setFileSelectionError(rejected.join(' '))
  }

  const submit = async () => {
    setError('')
    if (mode === '文本' || mode === '手动' || mode === '选择') {
      const rawText = mode !== '手动' ? text.trim() : [
        `Customer: ${manual.customer.trim() || 'NEEDS_CONFIRMATION'}`,
        `Subject: ${manual.subject.trim()}`,
        manual.details.trim(),
      ].join('\n')
      if (rawText.length < 10 || (mode === '手动' && (!manual.subject.trim() || !manual.details.trim()))) {
        setError('询盘原文至少需要 10 个字符。')
        return
      }
      setLoading(true)
      try {
        const subject = mode === '手动' ? manual.subject.trim() : rawText.split(/\r?\n/)[0].slice(0, 120) || '新询盘'
        const created = await inquiryApi.create({subject,raw_text:rawText,source_type:'TEXT'})
        toast('询盘已保存到 PostgreSQL')
        done(created)
      } catch (e) {
        setError(e.message)
      } finally {
        setLoading(false)
      }
      return
    }
    if (!files.length) {
      setError('请先选择至少一个文件。')
      return
    }
    setLoading(true)
    try {
      const response = await inquiryApi.importFiles(files)
      setResults(response.items || [])
      const succeeded = (response.items || []).filter(item => item.parse_status === 'SUCCESS').length
      toast(succeeded ? `${succeeded} 个文件已解析并保存` : '文件处理结果已保存，请查看失败原因')
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const resetFiles = () => {
    setFiles([])
    setResults([])
    setError('')
    setFileSelectionError('')
  }
  const switchMode = nextMode => {
    if (nextMode === '文本' && files.length > 0) {
      setFileSelectionError('当前仍有未清空的文件队列，请先上传或清空后再切换到文本询盘。')
      return
    }
    setMode(nextMode)
    setError('')
  }

  const options = [
    ['文本',EnvelopeSimple,'粘贴邮件','复制客户询盘正文'],
    ['文件',FileArrowUp,'上传文件','PDF / EML / 图片'],
    ['手动',Keyboard,'手动录入','填写询盘信息'],
    ['邮箱',Plugs,'邮箱集成','后续版本'],
  ]
  return <div className="overlay import-overlay"><section className="modal import-workspace" role="dialog" aria-modal="true" aria-labelledby="import-title">
    <div className="modalhead"><div>{mode !== '选择' && <button className="import-back" onClick={()=>setMode('选择')}><ArrowLeft/>返回选择方式</button>}<h2 id="import-title">新建询盘</h2><p>{mode === '选择' ? '选择一种方式，开始处理客户需求。' : '保存后将进入真实 AI 分析任务状态。'}</p></div><button onClick={closeModal} aria-label="关闭"><X/></button></div>
    {mode === '选择' ? <><div className="import-methods">{options.map(([value,Icon,title,description])=><button key={value} disabled={value==='邮箱'} onClick={()=>switchMode(value)}>
      <span><Icon/></span><b>{title}</b><small>{description}</small>{value==='邮箱'&&<i>PLANNED</i>}
    </button>)}</div>{fileSelectionError&&<div className="formerror" role="alert">{fileSelectionError}</div>}</> : mode === '文本' ? <div className="import-stage"><label>客户询盘正文<textarea value={text} onChange={event=>setText(event.target.value)} aria-label="询盘原文"/></label></div> : mode === '手动' ? <div className="manual-inquiry import-stage">
      <label>客户或公司<input value={manual.customer} onChange={event=>setManual({...manual,customer:event.target.value})} placeholder="例如 Nordlicht GmbH"/></label>
      <label>询盘主题<input value={manual.subject} onChange={event=>setManual({...manual,subject:event.target.value})} placeholder="例如 ANC 耳机 OEM 采购"/></label>
      <label>客户需求<textarea value={manual.details} onChange={event=>setManual({...manual,details:event.target.value})} placeholder="记录数量、市场、规格、认证、交期等原始信息"/></label>
    </div> : <div className="import-stage">
      <div className="drop" onDragOver={event=>event.preventDefault()} onDrop={event=>{event.preventDefault();addFiles(event.dataTransfer.files)}}>
        <FileArrowUp size={36}/><b>选择或拖放文件</b><span>支持 PDF、图片或 EML，可混合导入；每份不超过 25 MiB，每次最多 10 份。</span>
        <label className="secondary filepick">选择文件<input type="file" accept={Object.values(ACCEPT).join(',')} multiple onChange={event=>{addFiles(event.target.files);event.target.value=''}}/></label>
      </div>
      {fileSelectionError && <div className="formerror" role="alert">{fileSelectionError}</div>}
      {files.length > 0 && <div className="filequeue"><div className="queuehead"><b>待上传 · {files.length} 个文件</b><button className="textbutton" onClick={resetFiles}>清空</button></div>{files.map((file,index)=><div className="queuedfile" key={`${file.name}-${file.size}-${file.lastModified}`}><span><b>{file.name}</b><small>{formatBytes(file.size)}</small></span><button aria-label={`移除 ${file.name}`} onClick={()=>{setFiles(current=>current.filter((_,i)=>i!==index));setResults([])}}><X/></button></div>)}</div>}
      {results.length > 0 && <div className="fileresults"><div className="queuehead"><b>处理结果 · {results.filter(item=>item.parse_status==='SUCCESS').length} 成功 / {results.filter(item=>item.parse_status==='FAILED').length} 失败</b></div>{results.map(item=><FileResult item={item} key={item.file_id}/>)}</div>}
    </div>}
    {error && <div className="formerror"><Warning/>{error}</div>}
    {mode !== '选择' && <div className="modalactions"><button className="secondary" onClick={closeModal}>取消</button>
      {results.length > 0 ? <>
        <button className="secondary" onClick={resetFiles}>重新选择</button>
        {firstSuccess && <button className="primary" onClick={()=>done({id:firstSuccess.inquiry_id})}><CheckCircle/>查看成功询盘</button>}
      </> : <button className="primary" disabled={loading || (mode==='文本' ? text.trim().length < 10 : mode==='手动' ? !manual.subject.trim() || !manual.details.trim() : files.length === 0)} onClick={submit}>{loading?<CircleNotch className="spin"/>:mode==='文件'?<FileArrowUp/>:<FloppyDisk/>}{loading?'处理中':mode==='文件'?'上传并解析':'创建并开始分析'}</button>}
    </div>}
  </section></div>
}
