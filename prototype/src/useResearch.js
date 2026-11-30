import {useCallback, useEffect, useRef, useState} from 'react'
import {researchApi} from './api/research'

const EMPTY = {questions: [], runs: [], candidates: [], loading: false, researching: false, error: ''}

/**
 * 研究状态。
 *
 * `research` 只产生 candidate；`decide` 才把 candidate 晨升为证据
 * （docs/PROVIDER_DESIGN.md §5）。前端不得把 candidate 当作证据展示。
 */
export function useResearch(inquiryId) {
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

    const [questions, runs, candidates] = await Promise.allSettled([
      researchApi.questions(id),
      researchApi.runs(id),
      researchApi.candidates(id, 'PENDING'),
    ])
    if (versions.current[id] !== version) return

    let error = ''
    if (questions.status === 'rejected') error = '业务问题读取失败。'
    else if (runs.status === 'rejected') error = '研究记录读取失败。'
    else if (candidates.status === 'rejected') error = '待确认候选读取失败。'

    update(id, {
      questions: questions.status === 'fulfilled' ? questions.value.items || [] : [],
      runs: runs.status === 'fulfilled' ? runs.value.items || [] : [],
      candidates: candidates.status === 'fulfilled' ? candidates.value.items || [] : [],
      loading: false,
      error,
    })
  }, [inquiryId, update])

  useEffect(() => {
    reload()
    return () => {
      if (inquiryId) versions.current[inquiryId] = (versions.current[inquiryId] || 0) + 1
    }
  }, [inquiryId, reload])

  const addQuestion = useCallback(async text => {
    const created = await researchApi.addQuestion(inquiryId, {text})
    await reload()
    return created
  }, [inquiryId, reload])

  const removeQuestion = useCallback(async questionId => {
    await researchApi.deleteQuestion(inquiryId, questionId)
    await reload()
  }, [inquiryId, reload])

  const research = useCallback(async payload => {
    if (!inquiryId) return null
    update(inquiryId, {researching: true, error: ''})
    try {
      const run = await researchApi.runResearch(inquiryId, payload)
      await reload()
      return run
    } catch (e) {
      update(inquiryId, {error: e?.message || '研究失败'})
      return null
    } finally {
      update(inquiryId, {researching: false})
    }
  }, [inquiryId, reload, update])

  const decide = useCallback(async (candidateId, state) => {
    const result = await researchApi.decide(inquiryId, candidateId, {state})
    await reload()
    return result
  }, [inquiryId, reload])

  return {...(states[inquiryId] || EMPTY), reload, addQuestion, removeQuestion, research, decide}
}
