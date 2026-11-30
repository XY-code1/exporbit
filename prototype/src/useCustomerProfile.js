import {useCallback, useEffect, useRef, useState} from 'react'
import {customerApi} from './api/customers'

/**
 * 客户背景与风险信号。
 *
 * 风险只有枚举状态与信号列表，没有分数：产品决策明确禁止在缺少依据时
 * 生成精确风险分数。
 */
export function useCustomerProfile(inquiryId) {
  const [profile, setProfile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [investigating, setInvestigating] = useState(false)
  const [error, setError] = useState('')
  const version = useRef(0)

  const reload = useCallback(async () => {
    if (!inquiryId) {
      setProfile(null)
      return null
    }
    const current = ++version.current
    setLoading(true)
    setError('')
    try {
      const data = await customerApi.profile(inquiryId)
      if (version.current !== current) return null
      setProfile(data)
      return data
    } catch (e) {
      if (version.current === current) setError(e?.message || '读取客户背景失败')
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

  const investigate = useCallback(async () => {
    if (!inquiryId) return null
    setInvestigating(true)
    setError('')
    try {
      const data = await customerApi.investigate(inquiryId)
      setProfile(data)
      return data
    } catch (e) {
      setError(e?.message || '客户调查失败')
      return null
    } finally {
      setInvestigating(false)
    }
  }, [inquiryId])

  return {profile, loading, investigating, error, reload, investigate}
}
