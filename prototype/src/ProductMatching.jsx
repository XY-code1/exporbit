import {useState} from 'react'
import {Check, CircleNotch, Package, PencilSimple, Plus, ShieldCheck, Warning, X} from '@phosphor-icons/react'

const DIMENSIONS = ['specifications', 'moq', 'oem_odm', 'delivery', 'certification']
const DIMENSION_LABELS = {specifications: '规格', moq: 'MOQ', oem_odm: 'OEM/ODM', delivery: '交付', certification: '认证'}
const STATUS_TONE = {MATCH: 'green', MISMATCH: '', UNKNOWN: 'amber'}
const EMPTY_PRODUCT = {sku: '', name: '', moq: '', oem_odm: false}

function Pill({children, t = 'gray'}) {
  return <span className={'pill ' + t}>{children}</span>
}

function Title({cn, en, sub, children}) {
  return <div className="title"><div><h2>{cn} <span>{en}</span></h2><p>{sub}</p></div>{children}</div>
}

function Block({title, extra}) {
  return <div className="block"><h3>{title}</h3>{extra}</div>
}

export function ProductMatching({state, toast}) {
  const {products, matches, loading, error, reload} = state
  const [busy, setBusy] = useState('')
  const [showAddProduct, setShowAddProduct] = useState(false)
  const [draft, setDraft] = useState(EMPTY_PRODUCT)

  const handleAdd = async product => {
    setBusy('add' + product.id)
    try {
      await state.addMatch({product_id: product.id})
      toast(`${product.sku} 已加入候选`)
    } catch (e) {
      toast(e.message)
      await reload()
    } finally {
      setBusy('')
    }
  }

  const handleDimension = async (match, dimension, status) => {
    const key = `${match.id}${dimension}`
    setBusy(key)
    try {
      await state.updateMatch(match.id, {dimension, status})
      toast('人工匹配结果已更新')
    } catch (e) {
      toast(e.message)
      await reload()
    } finally {
      setBusy('')
    }
  }

  const handlePrimary = async match => {
    try {
      await state.updateMatch(match.id, {is_primary: true})
      toast('已确认为主推产品')
    } catch (e) {
      toast(e.message)
      await reload()
    }
  }

  const handleConfirm = async match => {
    const confirmation = match.confirmation === 'CONFIRMED' ? 'PENDING' : 'CONFIRMED'
    try {
      await state.updateMatch(match.id, {confirmation})
      toast(confirmation === 'CONFIRMED' ? '产品已人工确认' : '已撤销确认')
    } catch (e) {
      toast(e.message)
      await reload()
    }
  }

  const handleRemove = async match => {
    try {
      await state.removeMatch(match.id)
      toast('候选已移除')
    } catch (e) {
      toast(e.message)
      await reload()
    }
  }

  const handleCreateProduct = async () => {
    if (!draft.sku.trim() || !draft.name.trim()) {
      toast('请填写 SKU 与产品名称')
      return
    }
    try {
      await state.createProduct({
        sku: draft.sku.trim(),
        name: draft.name.trim(),
        moq: draft.moq ? Number(draft.moq) : null,
        capabilities: {oem_odm: draft.oem_odm},
        is_demo: true,
      })
      setDraft(EMPTY_PRODUCT)
      setShowAddProduct(false)
      toast('产品档案已保存')
    } catch (e) {
      toast(e.message)
    }
  }

  const gridStyle = {gridTemplateColumns: `1fr repeat(${Math.max(matches.length, 2)}, 1.2fr)`}

  return <section className="screen">
    <Title cn="产品匹配" en="Business Context Matching" sub="逐项比较企业能力；所有判断均可人工修正">
      <button className="secondary" onClick={() => setShowAddProduct(value => !value)}><Plus/>添加产品</button>
    </Title>
    <div className="notice">
      <ShieldCheck/>
      <b>人工判断优先。</b> 未知信息不会自动判断为匹配；示例档案仅用于演示。
      {matches.some(match => match.product.is_demo) && <Pill>示例产品档案</Pill>}
    </div>
    {error && <div className="formerror" role="alert"><Warning/>{error}<button className="textbutton" onClick={reload}>重试</button></div>}
    {showAddProduct && <div className="addproduct">
      <input placeholder="SKU" value={draft.sku} onChange={e => setDraft({...draft, sku: e.target.value})}/>
      <input placeholder="产品名称" value={draft.name} onChange={e => setDraft({...draft, name: e.target.value})}/>
      <input placeholder="MOQ" type="number" min="0" value={draft.moq} onChange={e => setDraft({...draft, moq: e.target.value})}/>
      <label><input type="checkbox" checked={draft.oem_odm} onChange={e => setDraft({...draft, oem_odm: e.target.checked})}/>支持 OEM/ODM</label>
      <button className="primary" onClick={handleCreateProduct}>保存产品档案</button>
    </div>}
    {loading && matches.length === 0
      ? <div className="empty"><CircleNotch className="spin"/><h3>正在加载产品匹配</h3></div>
      : matches.length === 0
        ? <><div className="empty"><Package/><h3>尚未添加候选产品</h3><p>从下方企业产品档案中选择候选，或先添加产品档案。</p></div>
          <div className="productnotes">
            {products.map(product => <article key={product.id}>
              <h3>{product.sku} · {product.name} {product.is_demo && <Pill>示例</Pill>}</h3>
              <p>MOQ {product.moq ?? '—'} · {product.category || '未分类'}</p>
              <p>定制：{(product.capabilities?.customization || []).join('、') || (product.capabilities?.oem_odm ? '支持 OEM/ODM' : '—')}</p>
              <p>认证：{(product.capabilities?.certifications || []).join('、') || '—'}</p>
              <button className="primary" disabled={busy === 'add' + product.id} onClick={() => handleAdd(product)}><Plus/>添加为候选</button>
            </article>)}
          </div>
        </>
        : <>
          <div className="matchgrid">
            <div className="mr th" style={gridStyle}><b>匹配维度</b>{matches.map(match => <b key={match.id}>{match.product.sku}</b>)}</div>
            {DIMENSIONS.map(dimension => <div className="mr" style={gridStyle} key={dimension}>
              <b>{DIMENSION_LABELS[dimension]}</b>
              {matches.map(match => {
                const result = match.dimension_results?.[dimension] || {}
                return <div key={match.id}>
                  <select
                    className={(result.status || 'UNKNOWN').toLowerCase()}
                    value={result.status || 'UNKNOWN'}
                    disabled={Boolean(busy)}
                    aria-label={`${match.product.sku} ${DIMENSION_LABELS[dimension]} 匹配状态`}
                    onChange={e => handleDimension(match, dimension, e.target.value)}
                  >
                    <option>MATCH</option>
                    <option>MISMATCH</option>
                    <option>UNKNOWN</option>
                  </select>
                  <PencilSimple/>
                </div>
              })}
            </div>)}
          </div>
          <Block title="判断依据"/>
          <div className="rationale">
            {matches.map(match => <div className="rationale-item" key={match.id}>
              <b>{match.product.sku} · {match.product.name} {match.product.is_demo && <Pill>示例</Pill>}</b>
              {DIMENSIONS.map(dimension => {
                const result = match.dimension_results?.[dimension] || {}
                return <div key={dimension}>
                  <span>{DIMENSION_LABELS[dimension]}</span>
                  <Pill t={STATUS_TONE[result.status]}>{result.status || 'UNKNOWN'}</Pill>
                  <small>要求：{result.requirement || '—'} ｜ 企业：{result.capability || '—'}</small>
                  <small>{result.rationale || '—'}</small>
                </div>
              })}
            </div>)}
          </div>
          <div className="productnotes">
            {matches.map(match => <article key={match.id}>
              <h3>{match.product.sku} · {match.product.name} {match.is_primary && <Pill t="blue">主推</Pill>}</h3>
              <p>整体判断：<Pill t={STATUS_TONE[match.overall_status]}>{match.overall_status}</Pill> <Pill>{match.confirmation}</Pill> <small>revision {match.revision}</small></p>
              <p>MOQ {match.product.moq ?? '—'} · 交期 {match.product.capabilities?.delivery || '—'}</p>
              <div className="cardactions">
                <button className="secondary" disabled={match.is_primary} onClick={() => handlePrimary(match)}><Check/>确认为主推</button>
                <button className="secondary" onClick={() => handleConfirm(match)}>{match.confirmation === 'CONFIRMED' ? '撤销确认' : '确认产品'}</button>
                <button className="secondary" onClick={() => handleRemove(match)}><X/>移除</button>
              </div>
            </article>)}
          </div>
        </>}
  </section>
}
