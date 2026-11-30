import {useCallback, useEffect, useRef, useState} from 'react'
import {productApi} from './api/products'

const EMPTY = {products: [], matches: [], loading: false, error: ''}

export function useProductMatches(inquiryId) {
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
    const [productResult, matchResult] = await Promise.allSettled([productApi.list(), productApi.listMatches(id)])
    if (versions.current[id] !== version) return
    const products = productResult.status === 'fulfilled' ? productResult.value.items || [] : []
    const matches = matchResult.status === 'fulfilled' ? matchResult.value.items || [] : []
    let error = ''
    if (productResult.status === 'rejected') error = '产品档案读取失败，请重试。'
    else if (matchResult.status === 'rejected') error = '匹配结果读取失败，请重试。'
    update(id, {products, matches, loading: false, error})
  }, [inquiryId, update])

  useEffect(() => {
    reload()
    return () => {
      if (inquiryId) versions.current[inquiryId] = (versions.current[inquiryId] || 0) + 1
    }
  }, [inquiryId, reload])

  const addMatch = useCallback(async payload => {
    if (!inquiryId) return null
    const result = await productApi.addMatch(inquiryId, payload)
    await reload()
    return result
  }, [inquiryId, reload])

  const updateMatch = useCallback(async (matchId, payload) => {
    if (!inquiryId) return null
    const current = (states[inquiryId]?.matches || []).find(item => item.id === matchId)
    if (!current) throw new Error('当前匹配记录不存在，请刷新后重试。')
    const result = await productApi.updateMatch(inquiryId, matchId, payload, current.revision)
    await reload()
    return result
  }, [inquiryId, states, reload])

  const removeMatch = useCallback(async matchId => {
    if (!inquiryId) return
    await productApi.deleteMatch(inquiryId, matchId)
    await reload()
  }, [inquiryId, reload])

  const createProduct = useCallback(async payload => {
    const result = await productApi.create(payload)
    await reload()
    return result
  }, [reload])

  return {...(states[inquiryId] || EMPTY), reload, addMatch, updateMatch, removeMatch, createProduct}
}
