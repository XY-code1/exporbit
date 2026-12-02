import {useRef, useState} from 'react'
import {
  CircleNotch, DownloadSimple, Package, PencilSimple, Plus, TrashSimple, Warning, X,
} from '@phosphor-icons/react'
import {useProducts} from './useProducts'

const EMPTY_DRAFT = {
  sku: '', name: '', category: '', moq: '', specifications: '',
  oem_odm: false, customization: '', certifications: '', delivery: '', is_demo: false,
}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function Title({cn, en, sub, children}) {
  return <div className="title"><div><h2>{cn} <span>{en}</span></h2><p>{sub}</p></div>{children}</div>
}

function toPayload(draft) {
  const specifications = {}
  draft.specifications.split(';').forEach(item => {
    const index = item.indexOf(':')
    if (!item.trim() || index < 0) return
    const key = item.slice(0, index).trim()
    const value = item.slice(index + 1).trim()
    if (key) specifications[key] = value
  })
  const list = value => value.split(';').map(item => item.trim()).filter(Boolean)
  return {
    sku: draft.sku.trim(),
    name: draft.name.trim(),
    category: draft.category.trim() || null,
    moq: draft.moq ? Number(draft.moq) : null,
    specifications,
    capabilities: {
      oem_odm: draft.oem_odm,
      customization: list(draft.customization),
      certifications: list(draft.certifications),
      delivery: draft.delivery.trim() || null,
    },
    is_demo: draft.is_demo,
  }
}

export function Products({toast}) {
  const {items, loading, error, reload, create, update, remove, importCsv} = useProducts()
  const [editing, setEditing] = useState(null) // null=收起；{id}=编辑；'new'=新建
  const [draft, setDraft] = useState(EMPTY_DRAFT)
  const [busy, setBusy] = useState('')
  const [csv, setCsv] = useState('')
  const [importResult, setImportResult] = useState(null)
  const fileRef = useRef(null)

  const startNew = () => {
    setEditing('new')
    setDraft(EMPTY_DRAFT)
  }

  const startEdit = product => {
    const capabilities = product.capabilities || {}
    setEditing(product.id)
    setDraft({
      sku: product.sku,
      name: product.name,
      category: product.category || '',
      moq: product.moq ?? '',
      specifications: Object.entries(product.specifications || {}).map(([k, v]) => `${k}:${v}`).join(';'),
      oem_odm: Boolean(capabilities.oem_odm),
      customization: (capabilities.customization || []).join(';'),
      certifications: (capabilities.certifications || []).join(';'),
      delivery: capabilities.delivery || '',
      is_demo: product.is_demo,
    })
  }

  const submit = async () => {
    if (!draft.sku.trim() || !draft.name.trim()) {
      toast('请填写 SKU 与产品名称')
      return
    }
    setBusy('save')
    try {
      const payload = toPayload(draft)
      if (editing === 'new') {
        await create(payload)
        toast('产品档案已保存')
      } else {
        await update(editing, payload)
        toast('产品档案已更新')
      }
      setEditing(null)
      setDraft(EMPTY_DRAFT)
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  const handleDelete = async product => {
    if (!window.confirm(`删除产品档案 ${product.sku}？`)) return
    setBusy('del' + product.id)
    try {
      await remove(product.id)
      toast('产品档案已删除')
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  const handleImport = async text => {
    const source = text ?? csv
    if (!source.trim()) {
      toast('请粘贴 CSV 或选择文件')
      return
    }
    setBusy('import')
    setImportResult(null)
    try {
      const result = await importCsv(source)
      setImportResult(result)
      toast(`导入完成：新增 ${result.created}，跳过 ${result.skipped.length}`)
    } catch (e) {
      toast(e.message)
    } finally {
      setBusy('')
    }
  }

  const pickFile = async event => {
    const file = event.target.files?.[0]
    if (!file) return
    const text = await file.text()
    setCsv(text)
    handleImport(text)
    event.target.value = ''
  }

  const form = <div className="productform">
    <label>SKU<b>*</b><input value={draft.sku} disabled={editing !== 'new'}
      onChange={e => setDraft({...draft, sku: e.target.value})} placeholder="TP-E300"/></label>
    <label>产品名称<b>*</b><input value={draft.name}
      onChange={e => setDraft({...draft, name: e.target.value})} placeholder="ANC 无线耳机"/></label>
    <label>类别<input value={draft.category}
      onChange={e => setDraft({...draft, category: e.target.value})} placeholder="消费电子 / 耳机"/></label>
    <label>MOQ<input type="number" min="0" value={draft.moq}
      onChange={e => setDraft({...draft, moq: e.target.value})} placeholder="500"/></label>
    <label className="span2">规格（键:值;…）<input value={draft.specifications}
      onChange={e => setDraft({...draft, specifications: e.target.value})} placeholder="驱动单元:10mm;续航:6 小时"/></label>
    <label className="span2">认证（用 ; 分隔）<input value={draft.certifications}
      onChange={e => setDraft({...draft, certifications: e.target.value})} placeholder="CE;RoHS"/></label>
    <label>交期<input value={draft.delivery}
      onChange={e => setDraft({...draft, delivery: e.target.value})} placeholder="30 天"/></label>
    <label className="check"><input type="checkbox" checked={draft.oem_odm}
      onChange={e => setDraft({...draft, oem_odm: e.target.checked})}/>支持 OEM/ODM</label>
    <label className="span2">定制能力（用 ; 分隔）<input value={draft.customization}
      onChange={e => setDraft({...draft, customization: e.target.value})} placeholder="Logo 丝印;包装定制"/></label>
    <label className="check"><input type="checkbox" checked={draft.is_demo}
      onChange={e => setDraft({...draft, is_demo: e.target.checked})}/>标记为演示数据</label>
    <div className="formactions">
      <button className="secondary" onClick={() => {setEditing(null); setDraft(EMPTY_DRAFT)}}><X/>取消</button>
      <button className="primary" disabled={busy === 'save'} onClick={submit}>
        {busy === 'save' ? <CircleNotch className="spin"/> : null}保存产品档案
      </button>
    </div>
  </div>

  return <section className="screen">
    <Title cn="产品资料" en="Product Profiles" sub="企业自己的型号、规格与供应能力——询盘匹配与回复都以此为依据">
      <button className="secondary" onClick={startNew}><Plus/>新建产品</button>
    </Title>

    <div className="notice">
      <Warning/>
      <b>为什么先建产品档案？</b> 没有它，AI 只能泛泛回复；有了它，匹配与报价沟通才有依据。
      演示数据已明确标记，不会冒充真实型号。
    </div>

    {error && <div className="formerror" role="alert"><Warning/>{error}<button className="textbutton" onClick={reload}>重试</button></div>}
    {editing && form}

    {loading && items.length === 0
      ? <div className="empty"><CircleNotch className="spin"/><h3>正在加载产品档案</h3></div>
      : items.length === 0
        ? <div className="empty"><Package/><h3>还没有产品档案</h3><p>新建一个，或从 CSV 批量导入。</p></div>
        : <div className="productlist">
            {items.map(product => <article key={product.id}>
              <div className="producthead">
                <b>{product.sku}</b>
                {product.is_demo && <Pill>演示数据</Pill>}
                <Pill t={product.status === 'ACTIVE' ? 'green' : 'gray'}>{product.status}</Pill>
              </div>
              <h3>{product.name}</h3>
              <p>{product.category || '未分类'} · MOQ {product.moq ?? '—'} · 交期 {(product.capabilities || {}).delivery || '—'}</p>
              <p>规格：{Object.entries(product.specifications || {}).map(([k, v]) => `${k} ${v}`).join('、') || '—'}</p>
              <p>认证：{((product.capabilities || {}).certifications || []).join('、') || '—'}</p>
              <div className="cardactions">
                <button className="secondary" onClick={() => startEdit(product)}><PencilSimple/>编辑</button>
                <button className="secondary" onClick={() => handleDelete(product)} disabled={busy === 'del' + product.id}>
                  <TrashSimple/>删除
                </button>
              </div>
            </article>)}
          </div>}

    <div className="csvimport">
      <div className="csvhead">
        <b><DownloadSimple/> 从 CSV 批量导入</b>
        <button className="secondary" onClick={() => fileRef.current?.click()}>选择 CSV 文件</button>
        <input ref={fileRef} type="file" accept=".csv,text/csv" style={{display: 'none'}} onChange={pickFile}/>
      </div>
      <p>表头：sku,name,category,moq,specifications,oem_odm,customization,certifications,delivery,is_demo（列表用 ; 分隔）</p>
      <textarea value={csv} onChange={e => setCsv(e.target.value)} placeholder="sku,name,moq,specifications,oem_odm,certifications,delivery,is_demo&#10;TP-E300,ANC 耳机,1000,降噪:ANC;续航:8 小时,true,CE;RoHS,45 天,false"/>
      <div className="formactions">
        <button className="primary" disabled={busy === 'import'} onClick={() => handleImport()}>
          {busy === 'import' ? <CircleNotch className="spin"/> : null}导入
        </button>
      </div>
      {importResult && <div className="importresult">
        <span>新增 {importResult.created} 条</span>
        {importResult.skipped.length > 0 && <span>跳过已存在：{importResult.skipped.join('、')}</span>}
        {importResult.errors.map(item => <span key={item.row} className="error">第 {item.row} 行：{item.reason}</span>)}
      </div>}
    </div>
  </section>
}
