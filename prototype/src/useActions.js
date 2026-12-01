import {useCallback, useEffect, useRef, useState} from 'react'
import {actionApi} from './api/actions'

const EMPTY = {items: [], loading: false, error: ''}

export function useActions(inquiryId) {
  const [state, setState] = useState(EMPTY)
  const version = useRef(0)

  const reload = useCallback(async () => {
    if (!inquiryId) {
      setState(EMPTY)
      return
    }
    const token = ++version.current
    setState(previous => ({...previous, loading: true, error: ''}))
    try {
      const data = await actionApi.list(inquiryId)
      if (version.current !== token) return
      setState({items: data.items || [], loading: false, error: ''})
    } catch (error) {
      if (version.current === token) setState({items: [], loading: false, error: error.message})
    }
  }, [inquiryId])

  useEffect(() => {
    reload()
    return () => {
      if (inquiryId) version.current += 1
    }
  }, [inquiryId, reload])

  // 抛错给调用方处理：409 REVISION_CONFLICT 需要可恢复的提示。
  const transition = useCallback(
    async (action, status) => {
      await actionApi.update(action.id, action.revision, {status})
      await reload()
    },
    [reload],
  )

  const create = useCallback(
    async payload => {
      await actionApi.create(inquiryId, payload)
      await reload()
    },
    [inquiryId, reload],
  )

  return {...state, reload, transition, create}
}
