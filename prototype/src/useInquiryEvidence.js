import {useCallback, useEffect, useRef, useState} from 'react'
import {evidenceApi} from './api/evidence'

const EMPTY = {evidence: [], insights: [], providers: [], loading: false, error: '', researching: false}

export function useInquiryEvidence(inquiryId) {
  const [states, setStates] = useState({})
  const versions = useRef({})
  const update = useCallback((id, patch) => {
    setStates(previous => ({...previous, [id]: {...EMPTY, ...previous[id], ...patch}}))
  }, [])

  const reload = useCallback(async () => {
    if (!inquiryId) return
    const id = inquiryId
    const version = (versions.current[id] || 0) + 1
    versions.current[id] = version
    update(id, {loading: true, error: ''})
    const [evidenceResult, insightResult, providerResult] = await Promise.allSettled([
      evidenceApi.list(id),
      evidenceApi.insights(id),
      evidenceApi.providers(),
    ])
    if (versions.current[id] !== version) return
    const evidence = evidenceResult.status === 'fulfilled' ? evidenceResult.value.items || [] : []
    const insights = insightResult.status === 'fulfilled' ? insightResult.value.items || [] : []
    const providers = providerResult.status === 'fulfilled' ? providerResult.value.items || [] : []
    let error = ''
    if (evidenceResult.status === 'rejected') error = '证据读取失败，请点击重试。'
    else if (insightResult.status === 'rejected') error = '洞察读取失败，证据仍可使用。'
    update(id, {evidence, insights, providers, loading: false, error})
  }, [inquiryId, update])

  useEffect(() => {
    reload()
    return () => {
      if (inquiryId) versions.current[inquiryId] = (versions.current[inquiryId] || 0) + 1
    }
  }, [inquiryId, reload])

  const research = useCallback(async questions => {
    if (!inquiryId) return []
    const id = inquiryId
    const version = (versions.current[id] || 0) + 1
    versions.current[id] = version
    update(id, {researching: true, error: ''})
    const outcomes = []
    for (const question of questions) {
      try {
        const outcome = await evidenceApi.captureProvider(id, {provider_code: 'zhihu_demo', query: question})
        outcomes.push({question, outcome})
      } catch (error) {
        outcomes.push({question, error: error.message})
      }
    }
    update(id, {researching: false})
    await reload()
    return outcomes
  }, [inquiryId, reload, update])

  const addManual = useCallback(async payload => {
    const result = await evidenceApi.captureManual(inquiryId, payload)
    await reload()
    return result
  }, [inquiryId, reload])

  const createInsight = useCallback(async payload => {
    const result = await evidenceApi.createInsight(inquiryId, payload)
    await reload()
    return result
  }, [inquiryId, reload])

  return {...(states[inquiryId] || EMPTY), reload, research, addManual, createInsight}
}
