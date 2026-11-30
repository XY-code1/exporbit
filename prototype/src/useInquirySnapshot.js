import {useCallback, useEffect, useRef, useState} from 'react'
import {inquiryApi} from './api/inquiries'

/**
 * 服务端 Snapshot 聚合（GET /inquiries/{id}/snapshot）。
 *
 * 不在前端拼装 Level 1：字段、缺失项、人工编辑标记与计数都来自服务端，
 * 避免同一结论出现两套算法。
 */
export function useInquirySnapshot(inquiryId) {
  const [snapshot, setSnapshot] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const version = useRef(0)

  const reload = useCallback(async () => {
    if (!inquiryId) {
      setSnapshot(null)
      return null
    }
    const current = ++version.current
    setLoading(true)
    setError('')
    try {
      const data = await inquiryApi.snapshot(inquiryId)
      // 丢弃过期响应：切换询盘时旧请求可能后到。
      if (version.current !== current) return null
      setSnapshot(data)
      return data
    } catch (e) {
      if (version.current === current) setError(e?.message || '读取业务概览失败')
      return null
    } finally {
      if (version.current === current) setLoading(false)
    }
  }, [inquiryId])

  useEffect(() => {
    reload()
    return () => {
      version.current += 1
    }
  }, [inquiryId, reload])

  return {snapshot, loading, error, reload}
}
