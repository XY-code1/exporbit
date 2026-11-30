import {useEffect, useState} from 'react'
import {PencilSimple, Check, X, Warning, CircleNotch, ArrowClockwise} from '@phosphor-icons/react'
import {inquiryApi} from './api/inquiries'

/** 字段标签与后端 EDITABLE_FIELDS 一一对应。 */
export const FIELD_LABELS = {
  customer_need: '客户需求',
  quantity: '数量',
  target_market: '目标市场',
  customization_needs: '定制要求',
  delivery_timeline: '期望交期',
  price_terms: '价格条件',
}

const STATUS_OPTIONS = ['CONFIRMED', 'INFERRED', 'NEEDS_CONFIRMATION', 'INSUFFICIENT_DATA']

/**
 * 单字段人工编辑。
 *
 * 并发语义：命中 409 时不丢弃用户输入，而是提示冲突并提供"重新加载"，
 * 让用户看到服务端最新值后自行决定重试还是放弃。静默覆盖会丢数据。
 */
export function FieldEditor({inquiryId, name, field, revision, onSaved, onRefresh}) {
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(field?.value ?? '')
  const [status, setStatus] = useState(field?.status === 'INSUFFICIENT_DATA' ? 'CONFIRMED' : field?.status ?? 'CONFIRMED')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(null)

  useEffect(() => {
    if (!editing) {
      setValue(field?.value ?? '')
      setStatus(field?.status === 'INSUFFICIENT_DATA' ? 'CONFIRMED' : field?.status ?? 'CONFIRMED')
    }
  }, [field?.value, field?.status, editing])

  const start = () => {
    setError('')
    setConflict(null)
    setEditing(true)
  }

  const cancel = () => {
    setEditing(false)
    setError('')
    setConflict(null)
  }

  const save = async () => {
    setSaving(true)
    setError('')
    setConflict(null)
    try {
      await inquiryApi.update(inquiryId, revision, {
        extracted_fields: {[name]: {value: value || null, status}},
      })
      setEditing(false)
      onSaved?.()
    } catch (e) {
      if (e?.isRevisionConflict) {
        setConflict(e)
      } else {
        setError(e?.message || '保存失败')
      }
    } finally {
      setSaving(false)
    }
  }

  const reload = async () => {
    setConflict(null)
    setEditing(false)
    setError('')
    await onRefresh?.()
  }

  if (!editing) {
    return <button className="textbutton fieldedit" onClick={start} aria-label={`编辑${FIELD_LABELS[name] || name}`}>
      <PencilSimple/> {field?.origin === 'HUMAN' ? '人工' : '编辑'}
    </button>
  }

  return <div className="fieldeditor">
    <input
      value={value}
      onChange={event => setValue(event.target.value)}
      placeholder="留空表示未知"
      aria-label={`${FIELD_LABELS[name] || name}的值`}
    />
    <select value={status} onChange={event => setStatus(event.target.value)} aria-label="信息状态">
      {STATUS_OPTIONS.map(option => <option key={option} value={option}>{option}</option>)}
    </select>
    <button className="primary" disabled={saving} onClick={save}>
      {saving ? <CircleNotch className="spin"/> : <Check/>}保存
    </button>
    <button className="secondary" disabled={saving} onClick={cancel}><X/>取消</button>
    {error && <div className="formerror" role="alert"><Warning/>{error}</div>}
    {conflict && <div className="formerror" role="alert">
      <Warning/>
      <span>
        该询盘已被其他操作修改（服务端版本 {conflict.details?.current_revision ?? '未知'}，
        你基于版本 {revision}）。你的输入已保留，请重新加载后再提交。
      </span>
      <button className="textbutton" onClick={reload}><ArrowClockwise/>重新加载</button>
    </div>}
  </div>
}
