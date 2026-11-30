import {useCallback, useEffect, useRef, useState} from 'react'
import {communicationApi} from './api/communications'

const EMPTY = {communication: null, versions: [], loading: false, error: '', generating: false}

export function useCommunication(inquiryId) {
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
    try {
      const communication = await communicationApi.ensure(id)
      if (versions.current[id] !== version) return
      const versionList = await communicationApi.versions(communication.id)
      if (versions.current[id] !== version) return
      update(id, {communication, versions: versionList.items || [], loading: false})
    } catch (error) {
      if (versions.current[id] === version) update(id, {loading: false, error: error.message})
    }
  }, [inquiryId, update])

  useEffect(() => {
    reload()
    return () => {
      if (inquiryId) versions.current[inquiryId] = (versions.current[inquiryId] || 0) + 1
    }
  }, [inquiryId, reload])

  const current = states[inquiryId]?.communication

  const generate = useCallback(async (language, tone, evidenceIds = [], insightIds = []) => {
    if (!inquiryId || !current) throw new Error('商务回复目标尚未创建，请刷新后重试。')
    const id = inquiryId
    const version = (versions.current[id] || 0) + 1
    versions.current[id] = version
    update(id, {generating: true, error: ''})
    try {
      const draft = await communicationApi.generate(current.id, {
        language,
        tone,
        evidence_ids: evidenceIds,
        insight_ids: insightIds,
      })
      if (versions.current[id] === version) update(id, {generating: false})
      return draft
    } catch (error) {
      if (versions.current[id] === version) update(id, {generating: false, error: error.message})
      throw error
    }
  }, [inquiryId, current, update])

  const saveVersion = useCallback(async payload => {
    if (!inquiryId || !current) throw new Error('商务回复目标尚未创建，请刷新后重试。')
    const result = await communicationApi.saveVersion(current.id, payload)
    await reload()
    return result
  }, [inquiryId, current, reload])

  const restoreVersion = useCallback(async versionId => {
    if (!inquiryId || !current) throw new Error('商务回复目标尚未创建，请刷新后重试。')
    return communicationApi.restoreVersion(current.id, versionId)
  }, [inquiryId, current])

  const confirm = useCallback(async () => {
    if (!inquiryId || !current) throw new Error('商务回复目标尚未创建，请刷新后重试。')
    const result = await communicationApi.confirm(current.id, current.revision)
    await reload()
    return result
  }, [inquiryId, current, reload])

  const revoke = useCallback(async () => {
    if (!inquiryId || !current) throw new Error('商务回复目标尚未创建，请刷新后重试。')
    const result = await communicationApi.revoke(current.id, current.revision)
    await reload()
    return result
  }, [inquiryId, current, reload])

  return {
    ...(states[inquiryId] || EMPTY),
    reload,
    generate,
    saveVersion,
    restoreVersion,
    confirm,
    revoke,
  }
}
